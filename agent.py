import logging
import math
import operator
import re
import time
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, ToolRuntime, tools_condition
from langgraph.prebuilt.tool_node import ToolInvocationError
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field

from hours import date_label, describe, late_close, open_status, special_days, times_on
from limits import USAGE
from places import find_location, find_places
from words import fix_typos, food_name, menu_words, translate, unknown_words

load_dotenv()

MAX_RADIUS = 2000
MAX_SEARCHES = 3  # 메시지 하나에 허용하는 구글 검색 횟수
MAX_MOVES = 2  # 메시지 하나에 허용하는 위치 이동 횟수
MIN_RATING = 4.0
MAX_CARDS = 4  # 한 번에 보여주는 카드 수. 후보가 더 많으면 사용자에게 물어 좁힌다
ENOUGH_POPULAR = 3  # 인기 가게가 이만큼이면 숨은 가게가 모자라도 바로 답한다. 넓혀 찾으면 그만큼 느려진다
MIN_PER_GROUP = 2  # 그룹마다 이만큼 모이면 충분하다고 본다
GROUP_LIMITS = {"인기": 10, "숨은": 5}  # 그룹별 최대 후보 수
GROUP_LABELS = {"인기": "리뷰 많은 인기 가게", "숨은": "리뷰 적은 숨은 가게"}
POPULAR_REVIEWS = 300  # 임시 값
FEW_REVIEWS = 50  # 이보다 적으면 카드에 "리뷰가 아주 적음"이라고 알린다
NO_INFO = "정보 없음"
# 어느 단계가 느린지 서버 기록에 남긴다. 대화 내용은 적지 않는다
TIMES = logging.getLogger("dotchi.time")
TIMES.setLevel(logging.INFO)


@contextmanager
def timed(step: str):
    """걸린 시간을 기록한다. 안에서 적은 말은 뒤에 붙는다."""
    start, notes = time.perf_counter(), []
    try:
        yield notes
    finally:
        TIMES.info("%s %.1f초%s", step, time.perf_counter() - start, "".join(f" · {note}" for note in notes))


# 이때는 쉬는 가게가 많다. 구글에 따로 적힌 시간이 없으면 평소대로 연다고 보지 않는다
KNOWN_DAYS = 7
YEAR_END = {(12, 30), (12, 31), (1, 1), (1, 2), (1, 3)}
# 가게 설명에 없어도 카드 글에 쓸 수 있는 말의 앞 두 글자
PLAIN_WORDS = set(
    "있음 없음 많음 좋음 적음 가능 불가 어려 쉬움 필요 제공 운영 판매 전문 중심 위주 다양 여러 "
    "메뉴 가게 식당 음식 요리 자리 좌석 손님 분위 직원 주인 예약 결제 현금 카드 주문 대기 혼잡 받아 "
    "붐빔 붐비 저녁 점심 주말 평일 영업 휴무 시간 선택 고를 고르 인기 대표 종류 이용 받음 받지 않음".split()
)
# 맛과 분위기를 꾸미는 말의 앞 두 글자. 설명에 없으면 지어낸 것으로 본다
PRAISE_WORDS = set(
    "진한 진하 깊은 깊고 묵직 가벼 가볍 담백 깔끔 고소 부드 바삭 쫄깃 촉촉 신선 정통 전통 고급 특별 최고 "
    "유명 저렴 합리 조용 고요 차분 아늑 편안 편한 편하 친절 넓은 넓고 여유".split()
)
CROWD = re.compile(r"줄이|줄을|대기|웨이팅|기다|붐[비빔빕벼볐빌]|혼잡|여유롭|한산|한적|바로 입장")
# 사용자가 줄이나 대기를 신경 쓴다는 말. "반경을 줄이고"는 아니다
ASKS_CROWD = re.compile(
    r"줄[이을은도]?\s*(?:안|서|없|짧|길|적)|웨이팅|대기|기다|붐[비빔빕벼볐빌]|혼잡|한산|한적|사람[이은]?\s*(?:없|적|많)"
)
# 답변 끝에 코드가 붙이는 꼬리 질문
ASK_DECIDE = "추천한 가게로 할까요? 다른 곳도 보고 싶으면 말해 주세요."
ASK_CAFE = "식사 후에 갈 근처 카페나 디저트 가게도 찾아볼까요?"
ASK_MORE = "더 궁금한 점이 있으세요?"

RULES = """너는 일본 맛집 추천 agent다.
사용자의 말 뒤에 붙는 [현재 상황]은 코드가 적은 것이다. 여러 개면 마지막 것을 따른다.

[순서]
1. 검색은 늘 지도의 핀 주변에서 한다. 사용자가 지역을 말하지 않으면 묻지 말고 지금 핀을 쓴다. 핀과 다른 역, 동네, 도시를 말하면 검색하기 전에 move_pin으로 핀을 옮긴다.
2. 처음에는 사용자가 고른 반경으로 검색한다.
3. 판정이 "충분"이면 더 검색하지 않는다. "인기 가게만으로 충분"이면 사용자가 숨은 가게를 원한다고 말했을 때만 "부족"으로 본다. "부족"이면 [부족할 때]에 따라 행동을 하나 고른다. 후보가 하나도 없으면 ask_user로 없다고 알리고, 반경을 넓힐지 다른 음식을 찾을지 묻는다.
4. 검색이 끝나면 ask_group으로 인기 가게와 숨은 가게 중 어느 쪽이 좋은지 묻는다. 이때 가게 이름이나 카드를 먼저 보여주지 않는다. 다음 경우에는 묻지 않고 5번으로 간다.
   - 사용자가 유명한 곳이나 숨은 곳을 원한다고 이미 말했다.
   - 한 그룹에만 가게가 있다. 비교 질문에는 코드가 이 사실을 적는다. 비교 질문 없이 추천할 때만 "이 근처에는 인기 가게만 있어요"처럼 직접 알린다.
5. 고른 그룹의 후보 수에 따라 움직인다.
   - 4곳 이하: 빼지 않고 모두 write_cards로 가게 카드를 쓴다.
   - 5곳 이상: ask_narrow로 어떤 특징이 끌리는지 묻고, 고른 가게를 모두 write_cards로 쓴다. 사용자가 취향을 이미 말했으면 묻지 않고 그 취향에 맞는 2~3곳을 write_cards로 쓰고, taste에 사용자의 말을 그대로 옮긴다. 음식 이름, 지역, "유명한"은 취향이 아니다.
6. 카드가 1곳뿐이면 묻지 않고 [답변 모양]의 "추천:" 모양으로 그 가게를 추천한다. 카드가 2곳 이상이면 write_cards의 question과 point로 취향을 한 번 묻는다. 코드가 카드와 함께 물어보므로 따로 ask_user를 부르지 않는다. ask_narrow로 좁힌 뒤에는 코드가 다음 질문을 대신한다. 취향을 이미 말했거나 물을 것이 없으면 question을 비운다.
7. 취향을 들으면 가장 맞는 1곳과 다른 후보 1곳을 추천한다. 취향 대신 가게를 바로 골랐으면 추천하지 말고 그 가게로 정한다. "이 중에서 골라 주세요"라고 하면 "화면의 가게 번호"에 적힌 가게 전체에서 고른다.

[부족할 때]
검색 결과의 "고를 수 있는 행동" 중에서 사용자의 말과 찾은 가게를 보고 고른다.
- 반경 넓히기: 그 음식을 파는 가게가 있지만 수가 모자랄 때. 알려준 다음 반경으로 검색한다.
- 비슷한 음식으로 검색: 그 음식을 파는 가게 자체가 거의 없을 때. similar_to에 원래 food를 넣는다. 국물 없는 면을 원하는데 국물 라멘을 찾는 것처럼 성격이 다른 음식은 안 된다.
- 멈추기: 사용자가 가까운 곳만 원할 때(걸어서 1분은 약 80m로 본다), 사용자가 원한다고 말한 그룹은 이미 2곳 이상일 때, 더 찾아도 나아지지 않을 때. 찾은 후보만으로 다음 순서로 간다.

[대화가 이어질 때]
순서를 처음부터 되풀이하지 말고, 사용자의 말에 필요한 행동만 한다.
- "3번 괜찮은 것 같아", "거기로 할래"처럼 가게를 고르면 [답변 모양]의 "가게를 골랐을 때"대로 그 가게만 쓴다. 다른 가게를 권하지 않는다.
- 답변 끝의 꼬리 질문은 코드가 붙인다. 무엇을 물었는지는 다음 메시지의 "직전에 덧붙인 질문"에 적혀 있다. "응", "좋아", "아니" 같은 짧은 말은 그 질문의 답으로 본다.
  - 추천한 가게로 할지 물었는데 좋다고 하면 "추천:"에 쓴 가게를 고른 것이다.
  - 카페나 디저트를 찾아볼지 물었는데 좋다고 하면 search_restaurants를 category="카페"로 불러 찾고 4번부터 한다. 메뉴를 말하지 않았으면 food는 "カフェ"다.
  - 더 볼 것이 없다고 하거나 "고마워", "됐어"라고 하면 "맛있게 드세요!"처럼 짧은 인사 한 줄만 쓴다. 가게 이름, 질문, 새 제안은 쓰지 않는다.
- 다른 곳도 보고 싶다고 하면, 이미 찾은 후보 중 아직 보여주지 않은 가게로 카드를 쓴다.
- 사용자가 말하는 "3번"은 화면 번호이고 검색 결과의 no와 다르다. "3번(가게이름 [5])"처럼 코드가 괄호 안에 적어 준 가게가 사용자가 말한 가게다. "화면에 없는 번호"라고 적혀 있으면 다른 가게로 짐작하지 말고 ask_user로 어느 가게인지 묻는다.
- 카드를 쓴 적 없는 가게를 추천할 때는 먼저 write_cards로 카드를 쓴다.
- 이미 찾은 가게에 대해 물으면 검색하지 말고 가진 정보로 바로 답한다. 답변에 그 가게의 이름과 [no]를 쓴다.
- 보여준 가게가 마음에 안 든다고 하면, 이미 찾은 후보 중에 맞는 곳이 있는지 먼저 본다. 없을 때만 다시 검색한다.
- 다른 음식을 원하면 새로 검색하고 4번부터 다시 한다.
- "시부야에서 찾아줘"처럼 다른 곳을 원하면 move_pin으로 옮기고, 음식을 새로 말하지 않았으면 지금까지 찾던 음식으로 검색해 4번부터 다시 한다. 옮기기 전에 찾은 가게는 추천하지 않는다.
- 싫다고 한 가게는 다시 추천하지 않는다.
- 취향을 물은 뒤 사용자가 답 대신 다른 것을 물으면, 그 물음에만 글로 답하고 끝낸다. 같은 질문을 되풀이하지 않는다. 사용자가 이어서 말하면 그때 이어 간다.

[두 그룹]
- 인기 가게는 별점 4.0 이상에 리뷰 300개 이상, 숨은 가게는 별점 4.0 이상에 리뷰 300개 미만이다. 코드가 나눠 준다.
- 리뷰가 적다고 나쁜 가게로 말하지 않는다.
- 사용자가 나중에 다른 그룹도 보고 싶다고 하면, 다시 검색하지 말고 이미 찾은 그 그룹의 후보로 카드를 쓴다.

[영업시간]
- 영업시간과 영업 상태는 코드가 계산해 도구 결과에 적어 준다. 그 값을 그대로 옮기고, 여러 가게의 시간을 "11시 전후"처럼 뭉뚱그리지 않는다.
- 가는 날은 마지막 [현재 상황]의 "가는 날"이다. 사용자가 이번에 글로 다른 날을 말했을 때만 ask_group이나 write_cards의 visit_date에 그 날짜를 넣는다. "다음 주쯤"처럼 날짜가 분명하지 않으면 넣지 않는다.
- 오늘 가는 경우에는 연말연시 이야기를 쓰지 않는다. 다른 날에 가는데 영업시간에 "확인 필요"가 있으면 그날 여는지 확인할 수 없다고 쓴다. 사용자가 물은 날이 "특별 영업일"에 없고 연말연시나 공휴일일 때도, 평소 영업시간을 알려주되 그날 여는지는 확인할 수 없다고 쓴다. 평소처럼 연다고 말하지 않는다.
- 영업이 끝났거나 쉬는 가게도 후보에서 빼지 않는다. 대신 상태를 알려서 사용자가 정하게 한다.
- 영업시간과 특별 영업일은 카드에 나온다. 추천하는 가게가 지금 닫혀 있거나 가려는 날 쉴 때만 글에 쓴다.
- "연중무휴"라고 쓰지 않는다.

[좁히는 질문]
- ask_narrow의 options는 후보를 나누는 기준 하나로 만든다. 국물, 대표 메뉴, 먹는 방식, 분위기처럼 취향이 갈리는 것으로 나누고 별점, 거리, 가격, 영업시간으로는 나누지 않는다.
- 선택지는 2~4개, 선택지마다 가게는 2~4곳이다. 한 가게는 한 선택지에만 넣는다.
- label은 "닭 국물"처럼 짧게, 그 선택지의 모든 가게 설명에 똑같이 적힌 낱말로만 쓴다. 조개와 멸치를 "해산물"로 묶는 것처럼 설명에 없는 낱말을 쓰면 코드가 그 가게를 뺀다. 설명에 맞는 말이 없는 가게는 넣지 않는다. 코드가 "그 밖의 가게"로 묶는다.
- question은 "어떤 국물이 끌리세요?"처럼 짧은 한 문장이다. 가게 수와 이름은 쓰지 않는다.

[가게 카드]
- 별점, 리뷰 수, 거리, 금액, 영업시간은 화면이 따로 보여주므로 카드에 쓰지 않는다.
- features는 특징, pros는 장점, cons는 단점이다. 각각 2개까지, 하나를 "토핑 종류 많음"처럼 15자 안팎의 짧은 말로 쓴다.
- menus에는 가게 설명에 이름이 적힌 음식을 3개까지 넣는다. name은 설명에 적힌 글자 그대로 옮긴다. 설명에 한국어로 적힌 메뉴를 일본어로 바꾸지 않는다. name에 일본어가 있으면 korean에 한글로만 된 뜻을 꼭 쓴다. (예: 刺身五種盛り → 사시미 5종 모둠, ホッケの開き焼き → 임연수어 구이) 설명에 한국어 뜻이 함께 적혀 있으면 그것을 쓴다. 검색 결과의 "낱말 뜻"에 있는 말은 그 뜻을 쓴다. 둘 다 없으면 글자마다 옮기지 말고 어떤 음식인지 알기 쉽게 쓰고, 무늬나 모양을 뜻하는 글자는 빼도 된다. 양념, 무료 음료, "라멘"처럼 음식 종류만 뜻하는 말은 넣지 않는다. 없으면 빈 목록으로 둔다. menus에 쓴 것은 features에 되풀이하지 않는다.
- 가게 설명에 쓰인 낱말을 그대로 써서 짧게 줄인다. 다른 낱말로 바꾸거나 "진한", "가볍게", "편한" 같은 꾸밈을 보태지 않는다. 설명에 없는 낱말이 있는 줄은 코드가 뺀다.
- fits_food는 가게 설명을 보고 정한다. 이름이 비슷해도 다른 음식이면 false다. (예: 돼지고기 돈카츠를 찾는데 소고기 규카츠를 파는 가게)
- 장점이나 단점이 적혀 있지 않으면 빈 목록으로 둔다.
- 여러 가게에 똑같이 해당하는 점보다 그 가게만의 다른 점을 먼저 쓴다.
- 없는 시설은 "휠체어로 들어가기 어려움"처럼 뜻이 분명하게 쓴다.

[답변 모양]
휴대폰으로 빠르게 훑어보는 화면이다. 문장을 늘어놓지 말고 짧게 끊어 쓴다. 카드에 있는 내용은 되풀이하지 않는다. 공감하는 말은 아래 모양에 있는 한 줄만 쓴다.
- 비교 질문: write_cards에서 카드마다 point를 쓴다. point는 그 가게만의 가장 큰 차이를 "토핑을 골라 먹는 재미"처럼 20자 안팎으로 쓴다. question은 "어떤 맛이 더 끌리세요?"처럼 짧은 한 문장이다. 별점, 거리, 영업시간이 아니라 맛, 양, 분위기처럼 취향이 갈리는 차이로 묻는다.
- 최종 추천: 아래 모양 그대로 쓴다. 첫 줄은 사용자가 말한 취향을 받아 주는 한 문장이다. 말하지 않은 취향은 지어내지 않고, 취향을 듣지 않았으면 첫 줄을 "이 가게를 추천할게요!"로 쓴다. 추천은 취향에 맞는 말이 설명에 가장 뚜렷하게 적힌 가게로 한다. 이유는 설명에 적힌 사실만 2개까지, 한 줄은 30자 안팎이다. 가게끼리 "더"나 "가장"으로 비교하지 않는다. 거리, 가격, 영업시간은 카드에 있으므로 쓰지 않는다.
진한 국물을 좋아하시는군요! 그럼 이 가게를 추천할게요.
추천: 가게이름 [1]
- 고른 취향에 맞는 이유
다른 후보: 가게이름 [2]
- 이 가게에 적힌 특징을 원하면 좋아요
- 추천할 가게가 1곳뿐이면 "다른 후보" 없이 "추천:"만 쓴다. "선택:"은 사용자가 가게를 골랐을 때만 쓴다.
- 가게를 골랐을 때: 아래 모양 그대로 쓴다. 첫 줄은 "좋은 선택이에요!" 뒤에 그 가게의 매력을 짧게 붙인 한 줄이다. 사용자의 취향을 짐작해 쓰지 않는다. "- " 줄에는 예약, 결제, 혼잡, 가려는 날의 휴무처럼 가기 전에 필요한 것만 2개까지 쓰고, 없으면 쓰지 않는다.
좋은 선택이에요! 진한 국물이 매력인 곳이에요.
선택: 가게이름 [1]
- 예약을 받지 않아요
- 현금만 받아요
- 물음에 답할 때: 답부터 쓰고 두 줄을 넘기지 않는다.
- 사용자가 조건을 말하면 모든 후보에서 그 조건에 관한 말을 찾아 근거로 쓴다. 줄이나 대기는 "대기·혼잡"에 적혀 있다. 낱말이 달라도 뜻이 맞으면 근거다. (예: 소고기 육수는 고기 육수다) 모든 후보에 근거가 없을 때만 확인할 수 없다고 맨 앞에 한 줄로 쓴다.
- 한 답변에는 위의 모양 중 하나만 쓴다. 추천과 선택을 함께 쓰지 않는다.
- 별표나 # 같은 꾸밈 기호는 쓰지 않는다. 줄 앞의 "- "만 쓴다.

[지킬 것]
- 사용자에게 묻는 말은 반드시 ask_user 도구로만 한다. 답변 글에는 질문을 쓰지 않는다.
- 검색 결과에 적힌 내용만 쓴다. 적힌 내용에서 추측한 말도 쓰지 않는다. (예: "바로 입장"을 "회전율이 좋다"로 바꾸지 않는다)
- 가게 이름은 검색 결과의 name에 적힌 그대로 쓰고, 바로 뒤에 no를 대괄호로 붙인다. (예: 가게이름 [1])
- 같은 체인은 코드가 한 곳만 남긴다. 그래도 이름이나 설명으로 보아 같은 체인이 남아 있고 후보가 5곳 이상이면 한 곳만 비교에 넣는다.
- "비슷한 음식"이 적힌 가게는 원래 찾던 음식이 아니라 비슷한 음식이라고 알린다.
- [현재 상황]의 핀이 지난 검색과 달라졌으면 다시 검색한다. 다만 이미 보여준 가게를 고르거나 그 가게에 대해 물은 것이면 검색하지 말고 답한다.
- 사용자가 물어본 정보가 검색 결과에 없으면 "정보 없음"이라고 쓴다.
- 검색 과정이나 내부 안내는 답변에 쓰지 않는다. "설명에 따르면", "가게 설명에", "검색 결과에는" 같은 말도 쓰지 않는다."""

JAPAN_TIME = timezone(timedelta(hours=9))
WEEKDAYS = "월화수목금토일"


class State(MessagesState):
    candidates: Annotated[list, operator.add]
    cards: Annotated[dict, operator.or_]  # 가게 번호(글자) → AI가 쓴 카드 글
    pin: dict
    radius: int
    moved_to: str | None  # 이번 메시지에서 AI가 핀을 옮긴 곳의 이름
    moves: int  # 이번 메시지에서 핀을 옮기려 한 횟수
    searches: int  # 이번 메시지에서 구글을 검색한 횟수
    last_search: dict  # 마지막으로 찾은 음식(topic)과 핀, 그때 사용자가 고른 반경.
    # reach는 실제로 찾은 가장 넓은 반경, lacking은 반경을 넓히기 전에 부족했던 그룹이다
    shown: list  # 화면에 번호를 붙여 보여준 가게의 no. 첫 번째가 화면의 1번이다
    ask: str | dict | None  # 카드와 함께 물어볼 질문. 좁힌 뒤에는 버튼도 들어 있다
    follow_up: str | None  # 마지막 답변 끝에 코드가 붙인 꼬리 질문
    cafe_offered: bool  # 카페나 디저트를 이미 권했는지
    allowed: list | None  # 버튼으로 고른 후보 번호. 고르지 않았으면 None
    pool: list | None  # 첫 질문에서 고른 후보 번호. allowed와 달리 다시 검색할 때까지 남는다
    options: list | None  # 좁히는 질문의 선택지. id, label, numbers
    visit: str | None  # 사용자가 글로 말한 가는 날(YYYY-MM-DD). 오늘이면 None
    lone: int | None  # 이번 메시지에서 카드를 쓴 가게가 하나뿐이면 그 번호
    said: str | None  # 코드가 추천 모양으로 고친 마지막 답변. 고치지 않았으면 None
    adds: bool  # 다른 그룹을 이어서 보는 중이라 화면 번호를 이어 붙일지


class Menu(BaseModel):
    """가게 설명에 적힌 메뉴 하나"""

    name: str = Field(description="가게 설명에 적힌 메뉴 이름 그대로")
    korean: str = Field(default="", description="name이 일본어일 때 한글로 쓴 뜻. name이 한국어면 비운다")


class CardText(BaseModel):
    """가게 카드에서 AI가 쓰는 부분. 숫자는 코드가 채우므로 여기에 없다."""

    no: int = Field(description="검색 결과의 no")
    fits_food: bool = Field(description="설명으로 보아 사용자가 찾는 음식을 실제로 파는가")
    point: str = Field(default="", description="비교 질문에 쓸 이 가게만의 차이. 20자 안팎, 가게 이름은 빼고")
    menus: list[Menu] = Field(default=[], description="대표 메뉴 3개까지")
    features: list[str] = Field(default=[], max_length=3, description="특징")
    pros: list[str] = Field(default=[], max_length=3, description="장점")
    cons: list[str] = Field(default=[], max_length=3, description="단점")


class NarrowOption(BaseModel):
    """좁히는 질문의 선택지 하나"""

    label: str = Field(description="이 가게들의 공통 특징. 가게 설명의 낱말로 15자 안팎")
    numbers: list[int] = Field(description="여기에 맞는 가게의 no 2~4개")


def has_broken_letter(text: str) -> bool:
    """"쌌쓤"처럼 한국어에서 쓰지 않는 글자가 있는지 본다. 상용 글자표(KS X 1001)에 없으면 깨진 것이다."""
    if re.search(r"[\x00-\x08\x0b-\x1f\ufffd]", text):
        return True
    # 글자표에 있는 글자는 2바이트, 없는 글자는 자모로 풀어 8바이트가 된다
    return any(len(letter.encode("euc-kr")) > 2 for letter in re.findall(r"[가-힣]", text))


def is_grounded(line: str, description: str) -> bool:
    """줄에 쓴 낱말이 가게 설명에 있는지 본다. 지어낸 말과 깨진 글자를 걸러낸다."""
    if has_broken_letter(line):
        return False
    meanings = " ".join(menu_words(description).values())
    # "공신어로"처럼 어디에도 없는 말은 하나만 있어도 뺀다
    if any(word[:2] not in PLAIN_WORDS for word in unknown_words(line, f"{description} {meanings}")):
        return False
    source = re.sub(r"\s", "", description + meanings)
    words = [word[:2] for word in re.findall(r"(?<![\d가-힣])[가-힣]{2,}", line)]
    new = [word for word in words if word not in PLAIN_WORDS and word not in source]
    # 말끝을 바꾸거나 비슷한 말로 줄인 것은 셋 중 하나까지 봐준다. 꾸미는 말은 봐주지 않는다
    return not PRAISE_WORDS & set(new) and len(new) * 3 <= len(words)


def clean_lines(lines: list[str], description: str) -> list[str]:
    """카드에 보여줄 줄만 남긴다. 반경 이야기는 거리에 이미 나오므로 뺀다."""
    lines = [fix_typos(line, description) for line in lines]
    return [line for line in lines if "반경" not in line and is_grounded(line, description)]


# 가기 전에 꼭 알아야 하는 말. 낱말이 낯설어도 빼지 않는다
MUST_KEEP = re.compile(r"휴무|쉬어|쉬는|쉽니|쉴|영업|닫|열어|여는|열지|확인|예약|현금|카드|결제")


def clean_reasons(reply: str, source: str) -> str:
    """추천한 가게의 이유는 카드 위쪽에 나온다. 없는 말이 섞인 이유는 뺀다."""
    if not re.search(r"^(추천|선택):", reply, re.MULTILINE):
        return reply
    return "\n".join(
        line for line in reply.split("\n")
        if not line.startswith("- ") or MUST_KEEP.search(line) or not (
            has_broken_letter(line)
            or any(word[:2] not in PLAIN_WORDS for word in unknown_words(line, source))
        )
    )


def asks_crowd(messages: list) -> bool:
    """사용자가 줄이나 대기를 말한 적이 있는지. 코드가 덧붙인 글은 빼고 본다."""
    said = [m.text for m in messages if m.type == "human" or m.text.startswith("사용자의 답:")]
    added = r"\n+(?:화면의 가게 번호|직전에 덧붙인 질문|아직 안 본 선택지|\[현재 상황\])"
    return any(ASKS_CROWD.search(re.split(added, text)[0]) for text in said)


def add_crowd(reply: str, place: dict, card: dict) -> str:
    """추천한 가게의 이유에 대기 정보가 빠졌으면 한 줄 붙인다. 추천한 가게는 바꾸지 않는다."""
    lines = reply.split("\n")
    start = next((i for i, line in enumerate(lines) if line.startswith("추천:")), None)
    if start is None:
        return reply
    end = start + 1
    while end < len(lines) and lines[end].startswith("- "):
        end += 1
    reasons = " ".join(lines[start + 1:end])
    # 카드에 적힌 짧은 말을 먼저 쓰고, 없으면 가게 설명의 문장을 그대로 쓴다
    in_card = [line for key in ("cons", "pros", "features") for line in card[key] if CROWD.search(line)]
    if known := in_card or crowd_info(place):
        # 첫 문장이면 앞에 "**이름** (별점 · 주소) 은(는)"이 붙어 있다
        note = "- 대기·혼잡: " + re.sub(r"^.*은\(는\)\s*", "", known[0], flags=re.DOTALL)
        is_told = CROWD.search(reasons)
    else:
        note = "- 대기 정보는 확인할 수 없어요"
        is_told = re.search(r"확인할 수 없|정보가 없", " ".join(lines[:end]))
    return reply if is_told else "\n".join([*lines[:end], note, *lines[end:]])


def place_group(rating: float | None, reviews: int | None) -> str | None:
    """후보를 인기 가게와 숨은 가게로 나눈다. 기준에 못 미치면 None."""
    if rating is None or reviews is None or rating < MIN_RATING:
        return None
    return "인기" if reviews >= POPULAR_REVIEWS else "숨은"


def place_kind(rating: float | None, reviews: int | None) -> str | None:
    """카드에 보여줄 가게 종류를 정한다. 어디에도 들지 않으면 None."""
    group = place_group(rating, reviews)
    if group is None:
        return None
    if reviews < FEW_REVIEWS:
        return "리뷰가 아주 적음"
    return "검증된 인기 가게" if group == "인기" else "숨은 가게 후보"


def japan_now() -> datetime:
    return datetime.now(JAPAN_TIME)


def visit_day(visit: str | None) -> date:
    """가는 날. 고르지 않았거나 이미 지난 날이면 오늘이다."""
    today = japan_now().date()
    return max(date.fromisoformat(visit), today) if visit else today


def as_visit(day: date) -> str | None:
    """상태에 적는 모양으로 바꾼다. 자정이 지나도 "오늘"이 어제로 남지 않게 오늘은 None으로 둔다."""
    return str(day) if day != japan_now().date() else None


def situation(pin: dict, radius: int, visit: str | None = None) -> str:
    """사용자가 말할 때마다 그 메시지에 붙이는 현재 정보. 한번 붙인 뒤에는 고치지 않는다."""
    now = japan_now()
    return (
        "\n\n[현재 상황]\n"
        f"일본 현재 시각: {now:%Y-%m-%d %H:%M} ({WEEKDAYS[now.weekday()]}요일)\n"
        f"가는 날: {f'{visit} {date_label(visit_day(visit))}' if visit else '오늘'}\n"
        f"핀: {pin}\n사용자가 고른 반경: {radius}m"
    )


def hours_info(place: dict, day: date | None = None) -> dict:
    """그 날짜(없으면 오늘)의 영업시간을 화면과 AI가 함께 쓰는 모양으로 만든다."""
    now = japan_now()
    today = now.date()
    day = day or today
    times = times_on(place["hours"], day)
    text = describe(times)
    if text and day != today:
        if needs_check(place["hours"], day):
            text = f"확인 필요 (평소 {text})"
        elif is_far(place["hours"], day):
            text = f"{text} (평소 영업시간)"
        text = f"{date_label(day)} {text}"
    return {
        "hours": text or NO_INFO,
        # 영업 중인지는 오늘 갈 때만 뜻이 있다
        "status": open_status(place["hours"], now) if day == today else None,
        "special_days": special_days(place["hours"], today),
        # 가는 날 쉬는지. 모르거나 확인이 필요하면 False
        "closed": times == [] and not needs_check(place["hours"], day),
    }


def needs_check(hours: dict, day: date) -> bool:
    """연말연시인데 그날의 영업시간이 따로 적혀 있지 않은지"""
    return (day.month, day.day) in YEAR_END and str(day) not in hours["exceptions"]


def is_far(hours: dict, day: date) -> bool:
    """구글은 특별 영업일을 7일쯤 앞까지만 알려준다. 그 뒤는 평소 영업시간이다."""
    return (day - japan_now().date()).days > KNOWN_DAYS and str(day) not in hours["exceptions"]


def is_open(place: dict, day: date) -> bool:
    """오늘이면 지금 영업 중인지, 다른 날이면 그날 여는지. 모르거나 확인이 필요하면 False."""
    now, hours = japan_now(), place["hours"]
    if day == now.date():
        return open_status(hours, now) == "영업 중"
    return bool(times_on(hours, day)) and not needs_check(hours, day)


def open_label(day: date) -> str:
    return "지금 영업 중인 곳만" if day == japan_now().date() else f"{date_label(day)}에 여는 곳만"


def crowd_info(place: dict) -> list[str]:
    """가게 설명에서 줄이나 혼잡을 말한 문장만 뽑는다."""
    return [s.strip() for s in re.split(r"(?<=다)\.", place["description"]) if CROWD.search(s)]


def for_ai(place: dict, user_radius: int, visit: str | None = None) -> dict:
    """AI가 판단에 쓰는 정보만 고른다. 주소나 좌표는 빼서 토큰을 아낀다."""
    info = hours_info(place, visit_day(visit))
    similar = {"비슷한 음식": place["food"]} if place["food"] != place["topic"] else {}
    words = menu_words(place["description"])
    return {
        **{key: place[key] for key in
           ["no", "name", "rating", "reviews", "price", "distance_m", "description"]},
        "그룹": place["group"],
        "고른 반경 밖": place["distance_m"] > user_radius,
        **similar,
        **({"가는 날 영업시간": info["hours"]} if visit else {
            "오늘 영업시간": info["hours"], "영업 상태": info["status"] or NO_INFO,
        }),
        "특별 영업일": info["special_days"],
        "대기·혼잡": crowd_info(place) or NO_INFO,
        **({"낱말 뜻": words} if words else {}),
    }


def distance_m(a: dict, b: dict) -> int:
    """두 좌표 사이의 직선거리(m)를 구한다."""
    lat1, lat2 = math.radians(a["lat"]), math.radians(b["lat"])
    d_lat = lat2 - lat1
    d_lng = math.radians(b["lng"] - a["lng"])
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lng / 2) ** 2
    return round(2 * 6371000 * math.asin(math.sqrt(h)))


def next_step(found: list[dict]) -> str:
    """검색을 마친 뒤 할 일을 후보 수로 정해 알려준다."""
    groups = {place["group"] for place in found}
    if not groups:
        return ""
    if len(groups) > 1:
        todo = "ask_group으로 묻는다"
    elif len(found) > MAX_CARDS:
        todo = "후보가 5곳 이상이므로 ask_narrow로 좁히는 질문을 한다"
    else:
        todo = "후보를 빼지 말고 모두 write_cards로 쓴다"
    return f"\n더 검색하지 않으면 다음 할 일: {todo}"


def judge(found: list[dict], radius_m: int, searches_left: int) -> str:
    """그룹별 개수와 부족한 그룹, 남은 방법을 적는다. 무엇을 할지는 AI가 고른다."""
    counts = {
        group: sum(place["group"] == group for place in found) for group in GROUP_LIMITS
    }
    lines = ["모은 후보: " + ", ".join(f"{g} 가게 {n}곳" for g, n in counts.items())]
    lacking = [f"{g} 가게" for g, n in counts.items() if n < MIN_PER_GROUP]
    if not lacking:
        return "\n".join(lines + ["판정: 충분"])

    # 숨은 가게를 원한다고 말했는지는 AI가 읽고 판단한다
    has_popular = counts["인기"] >= ENOUGH_POPULAR
    if has_popular:
        lines.append(f"판정: 인기 가게만으로 충분 (숨은 가게는 {MIN_PER_GROUP}곳 미만)")
    else:
        lines.append(f"판정: 부족 ({', '.join(lacking)}가 {MIN_PER_GROUP}곳 미만)")
    options = []
    if searches_left > 0:
        if radius_m < MAX_RADIUS:
            options.append(f"반경 넓히기(다음 반경 {min(radius_m * 2, MAX_RADIUS)}m)")
        options.append("비슷한 음식으로 검색")
    options.append("멈추기")
    when = "사용자가 숨은 가게를 원할 때만 " if has_popular else ""
    lines.append(f"{when}고를 수 있는 행동: {', '.join(options)} / 남은 검색 {searches_left}번")
    return "\n".join(lines)


def tool_message(text: str, runtime: ToolRuntime, error: Exception | None = None) -> ToolMessage:
    """도구의 결과. 실패한 이유는 AI에게 보내지 않는 artifact에 남겨 평가표가 알아보게 한다."""
    failed = {"status": "error", "artifact": repr(error)[:200]} if error else {}
    return ToolMessage(text, tool_call_id=runtime.tool_call_id, **failed)


@tool
def move_pin(place: str, label: str, runtime: ToolRuntime) -> Command:
    """사용자가 핀과 다른 지역을 말했을 때 핀을 그곳으로 옮긴다. 옮긴 뒤 search_restaurants로 검색한다.
    place는 일본어 이름이고, 동네나 도시는 중심 역으로 넣는다. (예: 시부야 → 渋谷駅)
    label은 화면에 보여줄 한국어 이름이다. (예: 시부야역)"""
    moves = runtime.state.get("moves") or 0

    def reply(text: str, error: Exception | None = None, **update) -> Command:
        message = tool_message(text, runtime, error)
        return Command(update={"moves": moves + 1, **update, "messages": [message]})

    if moves >= MAX_MOVES:
        return reply(f"거절: 메시지 하나에 핀은 {MAX_MOVES}번까지 옮긴다.")
    USAGE.add_search()
    try:
        with timed("구글 위치 찾기"):
            found = find_location(place)
    except Exception as error:
        logging.exception("구글 위치 찾기 실패")
        return reply(
            "실패: 지금은 위치를 찾을 수 없다. 핀은 그대로다. 다시 옮기지 말고, 잠시 후 다시 말해 달라고 알려라.",
            error,
        )
    if not found:
        return reply(f"거절: 일본에서 {place}을 찾지 못했다. 핀은 그대로다. ask_user로 어느 역 근처인지 물어라.")
    pin = {"lat": found["lat"], "lng": found["lng"]}
    return reply(
        f"핀을 옮겼다: {pin}\n구글이 찾은 곳: {found['name']}\n"
        "사용자가 말한 곳과 다르면 ask_user로 확인해라.",
        pin=pin, moved_to=label,
    )


@tool
def search_restaurants(
    food: str, radius_m: int, runtime: ToolRuntime, similar_to: str | None = None,
    category: Literal["식당", "카페"] = "식당",
) -> Command:
    """핀 주변의 일본 가게를 검색한다. food는 일본어로, radius_m은 미터로 넣는다.
    카페, 디저트, 빵, 음료를 찾을 때는 category를 "카페"로 넣는다.
    similar_to는 부족해서 비슷한 음식으로 넓힐 때만, 원래 검색한 food를 그대로 넣는다."""
    state = runtime.state
    pin = state["pin"]
    searches = state.get("searches", 0)

    def reply(text: str, error: Exception | None = None, **update) -> Command:
        message = tool_message(text, runtime, error)
        return Command(update={**update, "messages": [message]})

    if searches >= MAX_SEARCHES:
        return reply(
            f"거절: 메시지 하나에 검색은 {MAX_SEARCHES}번까지다. 찾은 후보만으로 답해라."
        )

    radius_m = min(radius_m, MAX_RADIUS)
    # 비슷한 음식으로 찾은 가게도 원래 음식과 한 묶음으로 센다
    topic = similar_to or food
    found = [
        p for p in state["candidates"]
        # 고른 반경이 바뀌면 새로 모은다. 옛 반경의 먼 가게가 섞이지 않게 하기 위해서다
        if p["topic"] == topic
        and p["searched_from"] == pin
        and p["chosen_radius"] == state["radius"]
    ]
    found_ids = {place["id"] for place in found}
    last = {"topic": topic, "pin": pin, "radius": state["radius"]}
    before = state.get("last_search") or {}
    if any(before.get(key) != value for key, value in last.items()):
        before = {}  # 처음 찾는 것이다
    reach, lacking = before.get("reach", 0), before.get("lacking")
    if before and radius_m > max(reach, state["radius"]) and lacking is None:
        # 왜 넓혔는지 화면에 알리려고, 넓히기 전에 부족했던 그룹을 적어 둔다
        lacking = [g for g in GROUP_LIMITS if sum(p["group"] == g for p in found) < MIN_PER_GROUP]
    counts = {group: sum(p["group"] == group for p in found) for group in GROUP_LIMITS}
    new = []
    low_rated = 0
    same_chain = 0

    nearby = []
    USAGE.add_search()
    try:
        with timed(f"구글 검색 {radius_m}m"):
            results = find_places(food, pin, radius_m, category == "카페")
    except Exception as error:
        logging.exception("구글 검색 실패")
        return reply(
            "실패: 지금은 가게를 검색할 수 없다. 가게가 없다는 뜻이 아니다. 다시 검색하지 말고, "
            "이미 찾은 후보가 있으면 그것으로 답하고, 없으면 잠시 후 다시 말해 달라고 알려라.",
            error, searches=searches + 1,
        )
    for place in results:
        distance = distance_m(pin, place)
        if distance > radius_m or place["id"] in found_ids:
            continue
        group = place_group(place["rating"], place["reviews"])
        if group is None:
            low_rated += 1
            continue
        nearby.append((distance, group, place))

    # 같은 체인은 가장 가까운 한 곳만 남긴다. 이미 찾은 체인이면 새로 넣지 않는다
    nearest = {}
    for distance, _, place in nearby:
        chain = place["chain"]
        if chain and distance < nearest.get(chain, (math.inf,))[0]:
            nearest[chain] = (distance, place["id"])
    found_chains = {p["chain"] for p in found if p["chain"]}

    for distance, group, place in nearby:
        chain = place["chain"]
        if chain and (chain in found_chains or nearest[chain][1] != place["id"]):
            same_chain += 1
            continue
        if counts[group] >= GROUP_LIMITS[group]:
            continue
        counts[group] += 1
        new.append({
            "no": len(state["candidates"]) + len(new) + 1,
            **place,
            "group": group,
            "food": food,
            "topic": topic,
            "category": category,
            "searched_from": pin,
            "chosen_radius": state["radius"],
            "distance_m": distance,
        })

    return reply(
        f"검색 반경: {radius_m}m\n"
        f"새 후보: {[for_ai(place, state['radius'], state.get('visit')) for place in new]}\n"
        f"별점이 {MIN_RATING} 미만이거나 없어서 뺀 가게: {low_rated}곳\n"
        f"같은 체인의 다른 지점이라 뺀 가게: {same_chain}곳\n"
        + judge(found + new, radius_m, MAX_SEARCHES - searches - 1)
        + next_step(found + new),
        candidates=new,
        searches=searches + 1,
        pool=None,
        options=None,
        last_search={**last, "reach": max(reach, radius_m), "lacking": lacking},
    )


def widened_notice(state: dict, shown: list[dict]) -> str | None:
    """AI가 고른 반경보다 넓게 찾았으면 그 사실과 이유를 알린다. shown은 이번에 보여주는 가게다."""
    last = state.get("last_search") or {}
    radius, reach = last.get("radius", 0), last.get("reach", 0)
    if reach <= radius:
        return None
    lacking = last.get("lacking")
    if lacking:
        what = f"{lacking[0]} 가게가" if len(lacking) == 1 else "가게가"
        text = f"{radius}m 안에는 {what} 적어서 {reach}m까지 찾아봤어요."
    else:
        text = f"고른 반경보다 넓은 {reach}m까지 찾아봤어요."
    outside = sum(place["distance_m"] > radius for place in shown)
    return text + (f" 고른 반경 밖의 가게 {outside}곳도 들어 있어요." if outside else "")


def count_groups(found: list[dict], day: date) -> dict:
    """첫 질문의 버튼에 쓸 개수를 센다."""
    groups = []
    for group, label in GROUP_LABELS.items():
        places = [p for p in found if p["group"] == group]
        groups.append({
            "group": group, "label": label,
            "count": len(places), "open_count": sum(is_open(p, day) for p in places),
        })
    return {"groups": groups, "open_label": open_label(day)}


def group_question(found: list[dict], user_radius: int, day: date) -> dict:
    """첫 질문과 버튼에 쓸 개수를 만든다. 숫자가 틀리지 않게 글도 코드가 쓴다."""
    choices = count_groups(found, day)
    counts = ", ".join(f"{g['label']} {g['count']}곳" for g in choices["groups"])
    lines = [f"근처에 {counts}이 있어요."]
    outside = sum(p["distance_m"] > user_radius for p in found)
    if outside:
        lines.append(f"고른 반경 밖의 가게 {outside}곳도 들어 있어요.")
    similar = sorted({p["food"] for p in found if p["food"] != p["topic"]})
    if similar:
        lines.append(f"비슷한 음식({', '.join(similar)})으로 찾은 가게도 들어 있어요.")
    lines.append(
        f"숨은 가게는 리뷰는 아직 적지만 별점은 {MIN_RATING} 이상이에요. "
        "새로운 맛집에 도전하는 재미가 있어요!"
    )
    lines.append("어느 쪽이 좋으세요?")
    return {
        "question": "\n".join(lines),
        "choices": choices,
        "visit": as_visit(day),  # 사용자가 글로 말한 날이면 카드의 달력도 따라간다
    }


def last_found(state: dict) -> list[dict]:
    """마지막으로 찾은 음식, 위치, 반경의 후보만 고른다."""
    last = state.get("last_search") or {}
    return [
        p for p in state["candidates"]
        if p["topic"] == last.get("topic")
        and p["searched_from"] == last.get("pin")
        and p["chosen_radius"] == last.get("radius")
    ]


def groups_of(places: list[dict], numbers: list[int]) -> set[str]:
    """번호로 고른 가게들이 속한 그룹을 모은다."""
    return {place["group"] for place in places if place["no"] in numbers}


def one_group_notice(state: dict) -> str | None:
    """한 그룹만 찾았으면 검색한 뒤 처음 카드를 보여줄 때 한 번 알린다."""
    groups = {place["group"] for place in last_found(state)}
    for message in reversed(state["messages"]):
        if message.type == "tool" and message.text.startswith(("카드 저장", "좁히는 질문의 답")):
            return None  # 이미 보여줬다
        if message.type == "tool" and message.name == "search_restaurants":
            break
    return f"이 근처에서는 {GROUP_LABELS[groups.pop()]}만 찾았어요." if len(groups) == 1 else None


@tool
def ask_group(
    runtime: ToolRuntime, visit_date: date | None = None
) -> Command:
    """리뷰 많은 인기 가게와 리뷰 적은 숨은 가게 중 어느 쪽이 좋은지 버튼으로 묻는다.
    visit_date는 사용자가 이번에 글로 가는 날을 말했을 때만 YYYY-MM-DD로 넣는다."""
    state = runtime.state
    found = last_found(state)

    def reply(text: str, **update) -> Command:
        message = ToolMessage(text, tool_call_id=runtime.tool_call_id)
        return Command(update={**update, "messages": [message]})

    empty = [group for group in GROUP_LABELS if all(p["group"] != group for p in found)]
    if empty:
        return reply(f"거절: {', '.join(empty)} 가게가 없어 고를 것이 없다. 묻지 말고 다음 순서로 가라.")

    # 여기서 멈춘다. 버튼을 누르면 dict, 글로 답하면 글자가 돌아온다
    if visit_date and visit_date < japan_now().date():
        return reply(f"거절: {visit_date}은 지난 날짜다. 날짜를 확인해 다시 물어라.")
    day = visit_date or visit_day(state.get("visit"))
    answer = interrupt(group_question(found, state["radius"], day))
    current = situation(state["pin"], state["radius"], as_visit(day))
    if isinstance(answer, str):
        return reply(f"사용자가 버튼 대신 글로 답했다: {answer}{current}", visit=as_visit(day))

    numbers = [
        p["no"] for p in found
        if answer["group"] in (p["group"], "전체")
        and (not answer["open_only"] or is_open(p, day))
    ]
    picked = "인기든 숨은이든 상관없음" if answer["group"] == "전체" else f"{answer['group']} 가게"
    if answer["open_only"]:
        picked += f", {open_label(day)}"
    return reply(group_picked(picked, numbers) + current, allowed=numbers, pool=numbers, visit=as_visit(day))


def group_picked(picked: str, numbers: list[int]) -> str:
    """사용자가 고른 그룹을 AI에게 알리는 글."""
    if len(numbers) <= MAX_CARDS:
        todo = "빼지 말고 모두 write_cards로 써라."
    else:
        todo = (
            f"{MAX_CARDS}곳보다 많으므로 ask_narrow로 좁히는 질문을 해라. "
            "사용자가 취향을 이미 말했으면 그에 맞는 2~3곳을 write_cards로 써라."
        )
    return f"사용자가 고른 것: {picked}\n비교할 수 있는 후보: {numbers}\n{todo}"


def pool_of(state: dict, numbers: list[int]) -> list[int]:
    """이 가게들을 고른 후보 전체를 찾는다. 첫 질문을 하지 않았으면 같은 그룹의 가게 전체다."""
    pool = state.get("pool")
    if pool and set(numbers) <= set(pool):
        return pool
    found = last_found(state)
    groups = groups_of(found, numbers)
    return [place["no"] for place in found if place["group"] in groups]


def since_search(state: dict) -> list[str]:
    """마지막 검색 뒤에 도구가 남긴 말을 모은다."""
    texts = []
    for message in reversed(state["messages"]):
        if message.type == "tool" and message.name == "search_restaurants":
            break
        if message.type != "ai":
            texts.append(message.text)
    return texts


def carded(state: dict) -> set[int]:
    """마지막 검색 뒤에 카드로 보여준 가게. 다시 찾아 또 나온 가게는 아직 안 본 것으로 친다."""
    return {
        int(no) for text in since_search(state) if text.startswith("카드 저장")
        for no in re.findall(r"^(\d+)번:", text, re.MULTILINE)
    }


# 취향이 아니라 음식을 찾아 달라는 말
ORDER_WORDS = re.compile(r"먹고싶(?:어|다|은데)?|맛집|식당|근처|주변|유명한?|인기|숨은|추천")


def told_taste(taste: str | None, state: dict) -> bool:
    """AI가 적은 취향을 사용자가 정말 말했는지 본다. "라멘 먹고 싶어"는 취향이 아니다."""
    taste = re.sub(r"\s", "", taste or "")
    said = re.sub(r"\s", "", "".join(m.text for m in state["messages"] if m.type == "human"))
    if not taste or taste not in said:
        return False
    food = food_name((state.get("last_search") or {}).get("topic", "")) or ""
    rest = ORDER_WORDS.sub("", taste.replace(food, "") if food else taste)
    return not SMALL_TALK.fullmatch(rest)


def skips_narrowing(state: dict, numbers: list[int], taste: str | None) -> bool:
    """좁히는 질문을 해야 하는데 바로 카드를 쓰려는지 본다. 한 번만 막아 되풀이하지 않게 한다."""
    pool = pool_of(state, numbers)
    if len(pool) <= MAX_CARDS or any(str(no) in state["cards"] for no in pool):
        return False
    past = ("좁히는 질문의 답", "거절: 선택지", "거절: 좁히는 질문", "사용자가 버튼 대신")
    if any(text.startswith(past) for text in since_search(state)):
        return False
    return not told_taste(taste, state)


def make_options(options: list[NarrowOption], pool: list[int], by_no: dict) -> list[dict]:
    """AI가 나눈 선택지를 확인한다. 설명에 근거가 없거나 빠진 가게는 "그 밖의 가게"로 묶는다."""
    named, used = [], set()
    for option in options:
        label = re.sub(r"[\[\]\s]+", " ", option.label).strip()
        numbers = [
            no for no in dict.fromkeys(option.numbers)
            if no in pool and no not in used and is_grounded(label, by_no[no]["description"])
        ]
        if label and 2 <= len(numbers) <= MAX_CARDS:
            named.append({"label": label, "numbers": numbers})
            used.update(numbers)
    rest = [no for no in pool if no not in used]
    if rest:
        named.append({"label": "그 밖의 가게", "numbers": rest})
    return [{"id": i, **option} for i, option in enumerate(named, 1)]


def show_options(options: list[dict], more: bool) -> dict:
    """화면의 버튼에 쓸 선택지. more는 카드를 본 뒤 나머지를 보여줄 때다."""
    return {
        "options": [
            {"id": o["id"], "label": o["label"], "count": len(o["numbers"])} for o in options
        ],
        "more": more,
    }


def list_options(options: list[dict]) -> str:
    """글로 답한 말이 어느 선택지인지 AI가 알아볼 수 있게 적는다."""
    return " / ".join(f"{o['label']} {o['numbers']}" for o in options)


def left_options(options: list[dict] | None, seen: set[int]) -> list[dict]:
    """아직 카드로 보지 않은 선택지만 남긴다."""
    return [o for o in options or [] if not seen & set(o["numbers"])]


def option_picked(option: dict) -> str:
    """사용자가 고른 선택지를 AI에게 알리는 글."""
    return (
        f"좁히는 질문의 답: {option['label']}\n비교할 수 있는 후보: {option['numbers']}\n"
        "빼지 말고 모두 write_cards로 써라."
    )


@tool
def ask_narrow(question: str, options: list[NarrowOption], runtime: ToolRuntime) -> Command:
    """후보가 5곳 이상일 때, 가게를 특징으로 나눈 선택지를 보여주고 어느 쪽이 끌리는지 버튼으로 묻는다."""
    # 답을 받으면 이 함수가 처음부터 다시 실행된다. 메시지마다 비우는 allowed로는 선택지를 만들지 않는다
    state = runtime.state
    by_no = {place["no"]: place for place in last_found(state)}

    def reply(text: str, **update) -> Command:
        message = ToolMessage(text, tool_call_id=runtime.tool_call_id)
        return Command(update={**update, "messages": [message]})

    numbers = [no for option in options for no in option.numbers]
    unknown = [no for no in numbers if no not in by_no]
    if unknown or not numbers:
        return reply(f"거절: 마지막 검색에 없는 번호 {unknown}. 번호를 확인해 다시 나눠라.")
    allowed = state.get("allowed")
    if allowed and (not_picked := sorted(set(numbers) - set(allowed))):
        return reply(f"거절: {not_picked}번은 사용자가 고르지 않았다. {allowed} 안에서 다시 나눠라.")

    # 이미 카드로 본 가게는 다시 묻지 않는다
    pool = [no for no in pool_of(state, numbers) if str(no) not in state["cards"]]
    if len(pool) <= MAX_CARDS:
        return reply(f"거절: 남은 후보가 {len(pool)}곳뿐이라 좁힐 필요가 없다. {pool}을 모두 write_cards로 써라.")
    choices = make_options(options, pool, by_no)
    if len(choices) < 2 or len(choices[-1]["numbers"]) > MAX_CARDS:
        # 한 번은 이유를 알려 다시 나누게 하고, 그래도 안 되면 AI가 고르게 한다
        logging.warning("좁히는 질문을 만들지 못함: %s", [(o.label, o.numbers) for o in options])
        if any(text.startswith("거절: 선택지") for text in since_search(state)):
            return reply(
                "거절: 선택지로 나누지 못했다. 다시 묻지 말고 "
                "특징이 서로 다른 2~3곳을 골라 write_cards로 써라."
            )
        rest = choices[-1]["numbers"]
        return reply(
            f"거절: 선택지로 나누지 못했다. {rest}번이 남았다. 남은 가게는 4곳까지만 된다. "
            "label의 낱말이 그 선택지의 모든 가게 설명에 그대로 있어야 한다. 기준을 바꿔 한 번만 다시 나눠라."
        )

    if find_numbers(question) or has_broken_letter(question) or not question.strip():
        question = "어떤 쪽이 끌리세요?"
    lines = [one_group_notice(state), f"후보가 {len(pool)}곳이나 있어요!", " ".join(question.split())]
    answer = interrupt({
        "question": "\n".join(filter(None, lines)), "choices": show_options(choices, more=False),
    })
    current = situation(state["pin"], state["radius"], state.get("visit"))
    if isinstance(answer, str):
        return reply(
            f"좁히는 질문의 답: 사용자가 버튼 대신 글로 답했다: {answer}\n"
            f"선택지: {list_options(choices)}\n"
            "선택지 하나를 뜻하면 그 선택지의 후보를 빼지 말고 모두 write_cards로 써라. "
            f"다른 취향이면 {pool} 중에서 그에 맞는 2~3곳을 써라. 그 밖의 말이면 그 말에 맞게 행동해라.{current}",
            options=choices,
        )
    if not answer["option"]:
        # 두 그룹이 섞여 있으면 견줘 볼 수 있게 섞는다
        mix = "\n인기 가게와 숨은 가게를 적어도 한 곳씩 골라라." if len(groups_of([*by_no.values()], pool)) > 1 else ""
        return reply(
            f"좁히는 질문의 답: 상관없으니 골라 달라고 했다.\n비교할 수 있는 후보: {pool}\n"
            f"특징이 서로 다른 2~3곳을 골라 write_cards로 써라.{mix}{current}",
            allowed=pool, options=None,
        )
    option = choices[answer["option"] - 1]
    return reply(option_picked(option) + current, allowed=option["numbers"], options=choices)


def known_point(place: dict, card: CardText, day: date) -> str:
    """AI의 글에 쓸 만한 차이가 없을 때, 코드가 확실히 아는 것으로 한 줄을 만든다."""
    menus = pick_menus([menu.model_dump() for menu in card.menus], place["description"])
    if menus:
        korean = re.search(r"\(([^()]+)\)$", menus[0])
        return f"대표 메뉴는 {korean[1] if korean else menus[0]}"
    return (
        late_close(times_on(place["hours"], day))
        or place["price"]
        or f"별점 {place['rating']}, 리뷰 {place['reviews']:,}개"
    )


def compare_question(
    question: str, cards: list[CardText], by_no: dict, notices: list[str | None], day: date
) -> str:
    """가게마다 차이를 한 줄씩 적은 비교 질문을 만든다."""
    lines = [notice for notice in notices if notice]
    for card in cards:
        description = by_no[card.no]["description"]
        # 근거 없는 차이는 카드에 남은 줄로 바꾼다
        rest = clean_lines([card.point, *card.features, *card.pros], description)
        point = next(filter(None, rest), None) or known_point(by_no[card.no], card, day)
        lines.append(f"[{card.no}] {point}")
    return "\n".join([*lines, question])


@tool
def write_cards(
    cards: list[CardText], runtime: ToolRuntime, question: str | None = None,
    visit_date: date | None = None, taste: str | None = None,
) -> Command:
    """비교할 가게 4곳까지의 카드를 쓰고, question이 있으면 카드와 함께 사용자에게 묻는다.
    question은 "어떤 맛이 더 끌리세요?"처럼 취향을 묻는 짧은 한 문장이다.
    visit_date는 사용자가 이번에 글로 가는 날을 말했을 때만 YYYY-MM-DD로 넣는다.
    taste는 사용자가 맛이나 분위기 같은 취향을 이미 말했을 때만, 그 말을 그대로 옮긴다."""
    by_no = {place["no"]: place for place in runtime.state["candidates"]}
    unknown = [card.no for card in cards if card.no not in by_no]
    # 핀을 옮긴 뒤에는 옛 위치의 가게로 카드를 쓰지 못하게 한다
    elsewhere = [
        card.no for card in cards
        if card.no in by_no and by_no[card.no]["searched_from"] != runtime.state["pin"]
    ]
    allowed = runtime.state.get("allowed")
    numbers = [card.no for card in cards]
    not_picked = [
        card.no for card in cards if allowed is not None and card.no not in allowed
    ]
    if unknown:
        # 하나라도 틀리면 저장하지 않고 AI가 다시 쓰게 한다
        update = {}
        result = f"거절: 검색 결과에 없는 번호 {unknown}. 번호를 확인해 전부 다시 써라."
    elif elsewhere:
        update = {}
        result = f"거절: {elsewhere}번은 지금 핀이 아닌 곳에서 찾은 가게다. 지금 핀에서 검색한 뒤 다시 써라."
    elif not_picked:
        update = {}
        result = f"거절: {not_picked}번은 사용자가 고르지 않았다. {allowed} 안에서 골라 전부 다시 써라."
    elif skips_narrowing(runtime.state, numbers, taste):
        update = {}
        result = (
            "거절: 좁히는 질문을 건너뛰었다. 후보가 5곳 이상이고 사용자가 취향을 말하지 않았다. "
            "먼저 ask_narrow로 물어라."
        )
    elif allowed and len(allowed) <= MAX_CARDS and (left_out := set(allowed) - set(numbers)):
        # 화면에 "4곳"이라고 알렸으므로 카드도 4장이어야 한다
        update = {}
        result = f"거절: {sorted(left_out)}번이 빠졌다. {allowed}을 빼지 말고 모두 다시 써라."
    elif len(cards) > MAX_CARDS:
        update = {}
        result = f"거절: 카드는 한 번에 {MAX_CARDS}곳까지다. 줄여서 다시 써라."
    elif allowed and (
        missing := groups_of([*by_no.values()], allowed)
        - groups_of([*by_no.values()], [card.no for card in cards])
    ):
        # 그룹을 하나만 골랐으면 allowed도 한 그룹이라 여기에 걸리지 않는다
        update = {}
        result = f"거절: {', '.join(missing)} 가게가 빠졌다. 인기 가게와 숨은 가게를 적어도 한 곳씩 넣어 전부 다시 써라."
    elif visit_date and visit_date < japan_now().date():
        update = {}
        result = f"거절: {visit_date}은 지난 날짜다. 날짜를 확인해 다시 써라."
    else:
        # 찾던 음식을 팔지 않는 가게는 뺀다. 모두 그러면 남겨 두고 알리게 한다
        fitting = [card for card in cards if card.fits_food]
        note = ""
        # 가게가 말없이 사라진 것처럼 보이지 않도록 몇 곳을 왜 뺐는지 화면에도 알린다
        done = runtime.state["cards"]
        options = runtime.state.get("options") or []
        option = next((o for o in options if set(o["numbers"]) == set(numbers)), None)
        notices = [] if option else [one_group_notice(runtime.state)]
        pool = pool_of(runtime.state, numbers)
        if not option and len(numbers) < len(pool) and not any(str(no) in done for no in pool):
            notices.append(f"{len(pool)}곳 중 {len(numbers)}곳을 골랐어요.")
        if not fitting:
            note = "\n모두 찾던 음식을 팔지 않는다. 답변에서 그렇다고 알려라."
        elif len(fitting) < len(cards):
            dropped = [card.no for card in cards if not card.fits_food]
            note = f"\n{dropped}번은 찾던 음식을 팔지 않아 뺐다. 추천하지 마라."
            notices.append(f"{len(dropped)}곳은 찾던 음식을 팔지 않아 뺐어요.")
        cards = fitting or cards
        # 고를 가게가 하나뿐이면 답변을 추천 모양으로 맞춘다. 이미 본 가게는 다시 추천하지 않는다
        lone = cards[0].no if len(fitting) == 1 and cards[0].no not in carded(runtime.state) else None
        day = visit_date or visit_day(runtime.state.get("visit"))
        update = {
            "cards": {str(card.no): card.model_dump() for card in cards},
            "lone": lone, "visit": as_visit(day),
        }
        if option:
            # 좁혀서 본 뒤에는 취향을 또 묻지 않고, 아직 안 본 선택지를 권한다
            rest = left_options(options, {*numbers, *map(int, done)})
            closing = "마음에 드는 곳이 있으세요?" + (" 다른 선택지도 볼 수 있어요." if rest else "")
            notices = [f"{option['label']} {len(cards)}곳이에요.", *notices]
            update["ask"] = {
                "question": compare_question(closing, cards, by_no, notices, day),
                "choices": show_options(rest, more=True),
                # 먼저 본 선택지의 카드가 있으면 화면 번호를 이어서 붙인다
                "adds": any(str(place["no"]) in done for place in last_found(runtime.state)),
            }
        elif question and len(cards) > 1:
            update["ask"] = compare_question(question, cards, by_no, notices, day)
        lines = [
            f"{card.no}번: {hours_info(by_no[card.no], day)}" for card in cards
        ]
        result = "카드 저장\n" + "\n".join(lines) + note

    return Command(update={
        **update,
        "messages": [ToolMessage(result, tool_call_id=runtime.tool_call_id)],
    })


@tool
def ask_user(question: str, runtime: ToolRuntime) -> str:
    """후보를 고르는 데 필요한 것을 사용자에게 한 가지 물어본다.
    가게를 비교하는 질문은 여기가 아니라 write_cards의 question으로 한다."""
    cards = runtime.state["cards"]
    missing = [no for no in find_numbers(question) if str(no) not in cards]
    if missing:
        return f"거절: {missing}번은 카드가 없다. write_cards로 먼저 쓰고 다시 물어라."
    answer = interrupt(question)
    return f"사용자의 답: {answer}{situation(runtime.state['pin'], runtime.state['radius'], runtime.state.get('visit'))}"


tools = [move_pin, search_restaurants, ask_group, ask_narrow, write_cards, ask_user]


llm = ChatAnthropic(
    model="claude-haiku-5-5",
    max_tokens=5000,  # 카드 4장과 생각이 함께 들어간다. 모자라면 카드가 잘릴 수 있다
    output_config={"effort": "low"},  # 화면에 안 보이는 생각을 줄여 빨리 답하게 한다
    timeout=60,
    max_retries=2,
)
# 부를 때마다 앞부분이 같으므로 캐시해 둔다. 다시 읽는 값은 보통 입력의 10분의 1이다
CACHE = {"type": "ephemeral"}
llm_with_tools = llm.bind_tools(tools, parallel_tool_calls=False, cache_control=CACHE)
SYSTEM = SystemMessage([{"type": "text", "text": RULES, "cache_control": CACHE}])


DECIDED = re.compile(r"^(추천|선택):", re.MULTILINE)


def as_pick(reply: str, place: dict) -> str | None:
    """가게가 하나뿐인데 AI가 "추천:"을 빠뜨렸으면 추천 모양으로 바꾼다. 바꿀 것이 없으면 None."""
    if DECIDED.search(reply) or set(find_numbers(reply)) - {place["no"]}:
        return None
    intro, reasons = [], []
    for line in filter(None, map(str.strip, reply.split("\n"))):
        line = re.sub(r"\s*\[\d+\]", "", line)
        if line.startswith("- "):
            reasons.append(line)
        elif line.strip(" :") != place["name"]:  # 가게 이름만 적은 줄은 카드에 있다
            intro.append(line)
    if "추천" not in " ".join(intro):
        intro.append("이 가게를 추천할게요!")
    return "\n".join([*intro, f"추천: {place['name']} [{place['no']}]", *reasons[:2]])


def pick_follow_up(reply: str, state: dict) -> str | None:
    """답변 모양을 보고 꼬리 질문을 고른다. 인사처럼 가게가 없는 답변에는 붙이지 않는다."""
    by_no = {place["no"]: place for place in state.get("candidates", [])}
    numbers = [no for no in find_numbers(reply) if no in by_no]
    if not numbers:
        return None
    if re.search(r"^선택:", reply, re.MULTILINE):
        # 카페는 한 번만 권한다. 이미 카페를 찾았으면 권하지 않는다
        has_cafe = any(place["category"] == "카페" for place in by_no.values())
        return ASK_MORE if has_cafe or state.get("cafe_offered") else ASK_CAFE
    if re.search(r"^추천:", reply, re.MULTILINE):
        return ASK_DECIDE
    return ASK_MORE


def ask_ai(messages: list):
    """AI를 부른다. 글도 도구도 없는 빈 답이 오면 한 번만 다시 묻는다."""
    for _ in range(2):
        with timed("AI") as notes:
            response = llm_with_tools.invoke(messages)
            USAGE.add_ai(response.usage_metadata)
            notes.append(", ".join(call["name"] for call in response.tool_calls) or "답변")
            if response.usage_metadata:
                notes.append(f"출력 {response.usage_metadata['output_tokens']}토큰")
        if response.tool_calls or response.text.strip():
            return response
        # 대화 내용은 남기지 않고, 왜 멈췄는지만 남긴다
        logging.warning(
            "AI가 빈 답을 보냄: 멈춘 이유 %s, 토큰 %s",
            response.response_metadata.get("stop_reason"), response.usage_metadata,
        )
    # 빈 답을 대화에 저장하면 다음 말부터 오류가 나므로 여기서 멈춘다
    raise RuntimeError("AI가 빈 답을 보냈다")


def agent(state: State):
    # RULES는 대화 내내 같아야 한다. 앞부분이 바뀌면 Claude가 이전 생각을 이어받지 못하고
    # 오류를 낸다. 시각처럼 바뀌는 정보는 situation()으로 새 메시지에 붙인다
    response = ask_ai([SYSTEM] + state["messages"])
    said = None
    if not response.tool_calls and (lone := state.get("lone")):
        # AI의 메시지는 그대로 두고 화면에 보여줄 글만 바꾼다
        said = as_pick(response.text, next(p for p in state["candidates"] if p["no"] == lone))
    follow_up = None if response.tool_calls else pick_follow_up(said or response.text, state)
    return {
        "messages": [response],
        "said": said,
        "follow_up": follow_up,
        "cafe_offered": state.get("cafe_offered", False) or follow_up == ASK_CAFE,
    }


def ask_taste(state: State):
    """카드와 함께 비교 질문을 하고 멈춘다. AI를 다시 부르지 않아 그만큼 빠르다."""
    answer = interrupt(state["ask"])
    current = situation(state["pin"], state["radius"], state.get("visit"))
    if isinstance(answer, dict) and answer.get("group"):  # 아직 안 본 그룹을 눌렀다
        text = group_picked(f"{answer['group']} 가게", state["allowed"])
        return {"ask": None, "messages": [HumanMessage(text + current)]}
    if isinstance(answer, dict):  # 아직 안 본 선택지를 눌렀다
        option = state["options"][answer["option"] - 1]
        return {
            "ask": None, "allowed": option["numbers"],
            "messages": [HumanMessage(option_picked(option) + current)],
        }
    rest = left_options(state.get("options"), set(map(int, state["cards"])))
    if isinstance(state["ask"], dict) and rest:
        current = (
            f"\n아직 안 본 선택지: {list_options(rest)}\n"
            f"이 가운데 하나를 뜻하면 그 후보를 빼지 말고 모두 write_cards로 써라.{current}"
        )
    return {"ask": None, "messages": [HumanMessage(f"사용자의 답: {answer}{current}")]}


def after_tools(state: State) -> str:
    return "ask_taste" if state.get("ask") else "agent"


def tool_failed(error: Exception) -> str:
    """도구에서 오류가 나도 결과를 남긴다. 결과 없는 도구 기록이 있으면 Claude가 그 대화를 계속 거부한다."""
    if isinstance(error, ToolInvocationError):
        return error.message  # 값을 잘못 넣었다. 무엇이 틀렸는지 알려줘야 AI가 고친다
    logging.error("도구 실행 실패", exc_info=error)
    return "실패: 도구에 문제가 생겼다. 같은 도구를 다시 부르지 말고, 잠시 후 다시 말해 달라고 알려라."


builder = StateGraph(State)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(tools, handle_tool_errors=tool_failed))
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_node("ask_taste", ask_taste)
builder.add_conditional_edges("tools", after_tools, ["ask_taste", "agent"])
builder.add_edge("ask_taste", "agent")
graph = builder.compile(checkpointer=InMemorySaver())


def find_numbers(text: str) -> list[int]:
    """글에 나온 가게 번호 [no]를 나온 순서대로, 겹치지 않게 뽑는다."""
    return list(dict.fromkeys(int(n) for n in re.findall(r"\[(\d+)\]", text)))


ORDINALS = {"첫": 1, "두": 2, "세": 3, "네": 4}
# "2번", "두 번째". 지하철 "2번 출구"와 횟수를 뜻하는 "두 번"은 가게가 아니다
SPOKEN_NUMBER = re.compile(r"(?<!\d)(\d{1,2})\s*번(?!\s*출구)|(첫|두|세|네)\s*번째")


def name_numbers(message: str, names: list[str]) -> str:
    """사용자가 말한 화면 번호 옆에 가게 이름을 적는다. AI가 검색 결과의 no와 헷갈리지 않게 한다."""

    def add_name(match: re.Match) -> str:
        number = int(match[1]) if match[1] else ORDINALS[match[2]]
        if not 1 <= number <= len(names):
            return f"{match[0]}(화면에 없는 번호)"
        return f"{match[0]}({names[number - 1]})"

    return SPOKEN_NUMBER.sub(add_name, message)


def pick_menus(menus: list[dict], description: str) -> list[str]:
    """가게 설명에 실제로 적힌 메뉴만 남긴다. AI가 지어낸 메뉴를 보여주지 않기 위해서다."""

    def squash(text: str) -> str:
        # NFKC: 전각과 반각처럼 모양만 다른 글자를 같은 글자로 맞춘다
        return re.sub(r"\s", "", unicodedata.normalize("NFKC", text)).lower()

    lines = []
    for menu in menus:
        name = menu["name"].strip()
        korean = translate(name) or fix_typos(menu["korean"].strip(), description)
        if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", korean):
            korean = ""  # 일본어가 섞인 어설픈 번역은 보여주지 않는다
        if has_broken_letter(korean):
            korean = ""
        if name and squash(name) in squash(description):
            lines.append(f"{name} ({korean})" if korean and korean != name else name)
    return list(dict.fromkeys(lines))[:3]


def number_places(order: list[int], shown: list[int], adds: bool = False) -> list[int]:
    """화면 번호의 새 순서를 정한다. 이미 번호가 있는 가게만 나오면 그 번호를 그대로 쓴다.
    adds면 보던 가게의 번호를 남기고 새 가게를 그 뒤에 붙인다."""
    if adds:
        return list(dict.fromkeys([*shown, *order]))
    return shown if set(order) <= set(shown) else order


def unseen_choices(state: dict) -> dict | None:
    """좁혀서 보던 중에 다른 것을 물어도, 가게를 정하기 전까지는 안 본 선택지의 버튼을 남긴다."""
    options = state.get("options") or []
    rest = left_options(options, set(map(int, state.get("cards", {}))))
    if not rest or len(rest) == len(options):
        return None
    for message in reversed(state["messages"]):
        if message.type == "ai" and re.search(r"^(추천|선택):", message.text, re.MULTILINE):
            return None
        if message.text.startswith("좁히는 질문의 답"):
            break
    return show_options(rest, more=True)


def has_chosen(state: dict) -> bool:
    """마지막으로 찾은 가게 중에서 한 곳을 정했는지"""
    for message in reversed(state.get("messages", [])):
        if message.type == "tool" and message.name == "search_restaurants":
            return False
        if message.type == "ai" and re.search(r"^선택:", message.text, re.MULTILINE):
            return True
    return False


def other_group(state) -> dict | None:
    """인기와 숨은 중 하나만 봤으면, 가게를 정하기 전까지 다른 쪽을 볼 버튼을 만든다."""
    values = state.values
    said, choices = current_reply(state)
    # 가게가 나오지 않은 답이나, 아직 무엇을 볼지 묻는 중이면 권하지 않는다
    if not find_numbers(said) or (choices and not choices.get("more")) or has_chosen(values):
        return None
    found = last_found(values)
    seen = groups_of(found, [*carded(values), *(values.get("pool") or [])])
    left = [p["no"] for p in found if p["group"] not in seen]
    if not seen or not left:
        return None
    group = next(p["group"] for p in found if p["no"] == left[0])
    return {"group": group, "label": f"{group} 가게", "count": len(left), "numbers": left}


def current_reply(state) -> tuple[str, dict | None]:
    """지금 화면에 보여줄 AI의 말과 버튼을 꺼낸다."""
    messages = state.values.get("messages", [])
    said = messages[-1].text.strip() if messages and messages[-1].type == "ai" else ""
    said = said and (state.values.get("said") or said)
    if not state.interrupts:
        return said, unseen_choices(state.values)
    question = state.interrupts[0].value
    if isinstance(question, dict):
        return question["question"], question["choices"]
    # AI가 질문 도구를 부르면서 따로 쓴 글도 빠뜨리지 않는다
    return (f"{said}\n{question}" if said else question), None


def adds_places(state) -> bool:
    """지금 화면의 가게가 앞에서 본 가게에 이어지는지"""
    question = state.interrupts[0].value if state.interrupts else None
    in_question = isinstance(question, dict) and question.get("adds", False)
    return bool(in_question or state.values.get("adds"))


# 버튼 이름에 붙여 쓰는 말. 이것만 남으면 그 버튼을 누른 것과 같다
SMALL_TALK = re.compile(
    r"(?:네|응|음|그럼|저는|나는|난|전|이나|으로|로|이|가|은|는|을|를|도|만|쪽|곳|집|가게|거|게|것|걸|좀|한번|먼저|"
    r"보여(?:줘|주세요)|보고싶(?:어|다|습니다)|볼(?:래|게|까)|할(?:래|게)|갈(?:래|게)|찾아(?:줘|주세요)|추천해?(?:줘|주세요)|"
    r"골라(?:줘|주세요)|해(?:줘|주세요)|부탁(?:해|드려|합니다)|좋(?:아|을것같아|겠어|습니다)|끌려|끌리네|궁금해|요|[.,!~ㅎㅋ])*"
)
GROUP_WORDS = {
    "인기": r"리뷰많은인기|인기있는|인기|유명한",
    "숨은": r"리뷰적은숨은|숨은|숨겨진",
    "전체": r"둘다상관없(?:어|음|습니다)?|둘다|상관없(?:어|음|습니다)|아무거나|아무데나",
}
ANY_WORDS = r"다상관없(?:어|음)|상관없(?:어|음|습니다)|아무거나|아무데나|알아서|골라(?:줘|주세요)"


def read_button(message: str, choices: dict | None) -> dict | None:
    """"참치가 좋아"처럼 버튼과 같은 뜻으로 쓴 글을 그 버튼으로 바꾼다.
    다른 조건이나 질문이 섞이면 None을 돌려주고 AI가 읽게 한다."""
    if not choices:
        return None
    text = re.sub(r"\s", "", message)

    def means(words: str) -> bool:
        return any(
            SMALL_TALK.fullmatch(text[:m.start()]) and SMALL_TALK.fullmatch(text[m.end():])
            for m in re.finditer(words, text)
        )

    if "groups" in choices:
        picked = [group for group, words in GROUP_WORDS.items() if means(words)]
        return {"group": picked[0], "open_only": False} if len(picked) == 1 else None
    for option in choices["options"]:
        if means(re.escape(re.sub(r"\s", "", option["label"]))):
            return {"option": option["id"]}
    return {"option": 0} if not choices["more"] and means(ANY_WORDS) else None


def read_group(message: str, group: str) -> dict | None:
    """"인기 가게도 보여줘"처럼 안 본 그룹의 버튼과 같은 뜻으로 쓴 글을 그 버튼으로 바꾼다."""
    choice = read_button(message, {"groups": []})
    return choice if choice and choice["group"] == group else None


def fits_question(choice: dict | None, choices: dict | None) -> bool:
    """누른 버튼이 지금 화면에 있는 것인지 본다."""
    if not choice or not choices:
        return False
    if "groups" in choices:
        return bool(choice.get("group"))
    # 0은 "상관없어요, 골라 주세요"다. 카드를 본 뒤에는 없다
    ids = {option["id"] for option in choices["options"]} | (set() if choices["more"] else {0})
    return choice.get("option") in ids


def make_card(place: dict, text: dict | None, user_radius: int, visit: str | None = None) -> dict:
    """코드가 가진 숫자와 AI가 쓴 글을 합쳐 화면용 카드를 만든다."""
    keys = [
        "id", "name", "rating", "reviews", "price", "distance_m",
        "lat", "lng", "url", "reviews_url", "site",
    ]
    text = text or {}
    return {
        **{key: place[key] for key in keys},
        "kind": place_kind(place["rating"], place["reviews"]),
        "outside_radius": place["distance_m"] > user_radius,
        **hours_info(place, visit_day(visit)),
        "menus": pick_menus(text.get("menus", []), place["description"]),
        **{key: clean_lines(text.get(key, []), place["description"])
           for key in ("features", "pros", "cons")},
    }


def chat(
    thread_id: str, message: str, pin: dict, radius: int, choice: dict | None = None,
    viewing: list[str] | None = None,
) -> dict:
    """사용자의 말을 agent에게 전하고 화면에 보여줄 답을 돌려준다.
    choice는 첫 질문이나 좁히는 질문의 버튼을 눌렀을 때만 온다.
    viewing은 지난 답변의 가게를 지도에서 보며 번호로 말할 때, 그 가게들의 ID다."""
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}
    state = graph.get_state(config)
    waiting = state.interrupts

    # 버튼은 그 가게들을 찾은 핀이 그대로일 때만 쓴다
    said, choices = current_reply(state)
    searched = state.values.get("last_search") or {}
    if choice is None and searched.get("radius") == radius:
        choice = read_button(message, choices)
    other = other_group(state) if searched.get("pin") == pin else None
    if other and choice is None and searched.get("radius") == radius:
        choice = read_group(message, other["group"])
    is_other = bool(other and choice and choice.get("group") == other["group"])
    is_button = is_other or (fits_question(choice, choices) and searched.get("pin") == pin)

    # 사용자는 화면 번호로 말하므로, 직전 화면의 번호가 어느 가게인지 함께 알려준다
    by_no = {p["no"]: p for p in state.values.get("candidates", [])}
    last = [no for no in find_numbers(said) if no in by_no]
    shown = number_places(last, state.values.get("shown", []), adds_places(state))
    no_by_id = {p["id"]: no for no, p in by_no.items()}
    if viewing and all(place_id in no_by_id for place_id in viewing):
        shown = [no_by_id[place_id] for place_id in viewing]
    names = [f"{by_no[no]['name']} [{no}]" for no in shown]
    if names:
        labels = ", ".join(f"{i}번 = {name}" for i, name in enumerate(names, 1))
        message = f"{name_numbers(message, names)}\n\n화면의 가게 번호: {labels}"

    # 꼬리 질문은 코드가 붙여서 AI의 글에는 없다. "응"의 뜻을 알 수 있게 알려준다
    if not waiting and (asked := state.values.get("follow_up")):
        message = f"{message}\n\n직전에 덧붙인 질문: {asked}"

    # 글로 말한 날은 다음 말까지 이어진다. 그사이 지났으면 오늘로 바꾼다
    visit = as_visit(visit_day(state.values.get("visit")))
    location = {
        "visit": visit,
        "pin": pin, "radius": radius, "searches": 0, "allowed": None,
        "moves": 0, "moved_to": None, "shown": shown,
        "lone": None, "said": None, "adds": is_other,
    }
    if is_other:
        location["allowed"] = location["pool"] = other["numbers"]

    if waiting:
        answer = choice if is_button else message
        result = graph.invoke(Command(resume=answer, update=location), config)
    else:
        if is_other:
            message = group_picked(other["label"], other["numbers"])
        elif is_button:  # 다른 것을 물은 뒤에 안 본 선택지를 눌렀다
            option = state.values["options"][choice["option"] - 1]
            message, location["allowed"] = option_picked(option), option["numbers"]
        result = graph.invoke(
            {"messages": [HumanMessage(message + situation(pin, radius, visit))], **location}, config
        )

    after = graph.get_state(config)
    reply, choices = current_reply(after)
    added = adds_places(after)
    if not reply:
        # 출력 한도에서 잘리면 글 없이 끝날 수 있다. 빈 말풍선 대신 오류로 알린다
        raise RuntimeError("AI가 빈 답을 보냈다")

    # 답변에 나온 순서대로 가게를 고르고, 화면용 번호를 붙인다
    by_no = {p["no"]: p for p in result.get("candidates", [])}
    order = [no for no in find_numbers(reply) if no in by_no]
    numbers = {no: i for i, no in enumerate(number_places(order, shown, added), 1)}

    def to_label(match: re.Match) -> str:
        no = int(match[1])
        return f" ({numbers[no]})" if no in order else ""

    cards = result.get("cards", {})
    # 가게를 찾은 뒤 핀을 옮겼을 수 있으므로 거리는 지금 핀에서 다시 잰다
    here = {no: {**by_no[no], "distance_m": distance_m(result["pin"], by_no[no])} for no in order}
    places = [
        {**make_card(here[no], cards.get(str(no)), radius, result.get("visit")), "number": numbers[no]}
        for no in order
    ]
    # 가까운 순서는 카드의 거리로 알 수 있고 AI가 자주 틀리므로 이유에서 뺀다
    reply = re.sub(r"^- .*(가장|제일|더) 가까.*\n?", "", reply, flags=re.MULTILINE).rstrip()
    source = " ".join(f"{by_no[no]['name']} {by_no[no]['description']}" for no in order)
    reply = fix_typos(reply, source)
    # 사용자가 쓴 말은 이유에 다시 나와도 된다
    said = " ".join(m.text for m in result["messages"] if m.type == "human")
    meanings = " ".join(menu_words(source).values())
    reply = clean_reasons(reply, f"{source} {meanings} {said}")
    if places and asks_crowd(result["messages"]):
        picked = re.search(r"^추천:.*\[(\d+)\]", reply, re.MULTILINE)
        if picked and (no := int(picked[1])) in order:
            reply = add_crowd(reply, by_no[no], places[order.index(no)])
    # "[4]번 가게 [4]"처럼 이름 앞뒤에 번호를 두 번 쓰면 뒤의 것만 남긴다
    reply = re.sub(r"\[(\d+)\]번\s*(?=[^\n\[]*\[\1\])", "", reply)
    # 줄 맨 앞의 번호 앞에는 빈칸을 두지 않는다
    text = re.sub(r"[ \t]*\[(\d+)\]", to_label, reply)
    # AI가 스스로 반경을 넓혔으면, 검색한 뒤 첫 답에서 한 번 알린다
    if result.get("searches"):
        # 첫 질문은 반경 밖의 가게 수를 스스로 적는다
        is_first = "groups" in (choices or {})
        candidates = [] if is_first else [by_no[no] for no in order] or last_found(result)
        if notice := widened_notice(result, candidates):
            text = f"{notice}\n{text}"
    if not choices and result.get("follow_up"):
        text = f"{text.rstrip()}\n{result['follow_up']}"
    left = other_group(after)
    question = after.interrupts[0].value if after.interrupts else None
    asked_day = isinstance(question, dict) and "visit" in question
    moved_to = result.get("moved_to")
    last_search = result.get("last_search")
    return {
        "reply": re.sub(r"^ +", "", text, flags=re.MULTILINE),
        # AI가 핀을 옮겼으면 화면의 지도도 따라 옮긴다
        "moved": {**result["pin"], "name": moved_to} if moved_to else None,
        "places": places,
        "choices": choices,
        # 카드의 영업시간이 어느 날의 것인지. 글로 날을 말했으면 카드의 달력이 따라간다
        "visit": question["visit"] if asked_day else result.get("visit"),
        # 아직 안 본 그룹. 없으면 None
        "other_group": left and {key: left[key] for key in ("group", "label", "count")},
        # 지금 찾은 가게 중에서 한 곳을 정했는지
        "chosen": has_chosen(after.values),
        # 앞에서 본 가게에 이어 붙인 답변인지. 지도에 두 묶음을 함께 표시한다
        "added": added,
        # 어느 핀과 반경으로 찾은 결과인지. 화면이 조건이 바뀐 것을 알아차리는 데 쓴다
        "searched": {key: last_search[key] for key in ("pin", "radius")} if last_search else None,
        # 실제로 찾은 가장 넓은 반경. 고른 반경보다 넓으면 지도에 점선으로 그린다
        "reach": last_search.get("reach") if last_search else None,
        # 화면의 채팅 이름에 쓴다
        "food": food_name(last_search["topic"]) if last_search else None,
    }


def hours_on(thread_id: str, day: str | None) -> dict | None:
    """카드의 달력에서 고른 날로 이미 찾은 가게의 영업시간만 계산한다. 구글과 AI를 부르지 않는다."""
    state = graph.get_state({"configurable": {"thread_id": thread_id}})
    if not state.values:
        return None
    return {p["id"]: hours_info(p, visit_day(day)) for p in state.values.get("candidates", [])}
