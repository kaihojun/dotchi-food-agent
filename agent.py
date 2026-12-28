import math
import operator
import re
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, ToolRuntime, tools_condition
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field

from hours import date_label, describe, open_status, special_days, times_on
from places import find_places

load_dotenv()

MAX_RADIUS = 2000
MAX_SEARCHES = 3  # 메시지 하나에 허용하는 구글 검색 횟수
MIN_RATING = 4.0
MIN_PER_GROUP = 2  # 그룹마다 이만큼 모이면 충분하다고 본다
GROUP_LIMITS = {"인기": 10, "숨은": 5}  # 그룹별 최대 후보 수
GROUP_LABELS = {"인기": "리뷰 많은 인기 가게", "숨은": "리뷰 적은 숨은 가게"}
POPULAR_REVIEWS = 300  # 임시 값
FEW_REVIEWS = 10  # 임시 값
NO_INFO = "정보 없음"

RULES = """너는 일본 맛집 추천 agent다.
사용자의 말 뒤에 붙는 [현재 상황]은 코드가 적은 것이다. 여러 개면 마지막 것을 따른다.

[순서]
1. 사용자는 지도에 핀을 찍어 위치를 정했다. 지역은 묻지 않는다.
2. 처음에는 사용자가 고른 반경으로 검색한다.
3. 판정이 "충분"이면 더 검색하지 않는다. "부족"이면 [부족할 때]에 따라 행동을 하나 고른다. 후보가 하나도 없으면 ask_user로 없다고 알리고, 반경을 넓힐지 다른 음식을 찾을지 묻는다.
4. 검색이 끝나면 ask_group으로 인기 가게와 숨은 가게 중 어느 쪽이 좋은지 묻는다. 이때 가게 이름이나 카드를 먼저 보여주지 않는다. 다음 경우에는 묻지 않고 5번으로 간다.
   - 사용자가 유명한 곳이나 숨은 곳을 원한다고 이미 말했다.
   - 한 그룹에만 가게가 있다. 이때는 다음에 쓰는 글에서 "이 근처에는 인기 가게만 있어요"처럼 알린다.
5. 고른 그룹에서 특징이 서로 다른 2~3곳을 골라 write_cards로 가게 카드를 쓴다. 후보가 1곳뿐이면 1곳만 쓴다.
6. 카드가 2곳 이상이면 카드를 쓴 가게들의 차이로 ask_user를 불러 취향을 한 번 묻는다. 이미 말한 취향은 묻지 않는다.
7. 답을 들으면 가장 맞는 1곳과 이유, 다른 후보 1곳을 거리와 함께 추천한다.

[부족할 때]
검색 결과의 "고를 수 있는 행동" 중에서 사용자의 말과 찾은 가게를 보고 고른다.
- 반경 넓히기: 그 음식을 파는 가게가 있지만 수가 모자랄 때. 알려준 다음 반경으로 검색한다.
- 비슷한 음식으로 검색: 그 음식을 파는 가게 자체가 거의 없을 때. similar_to에 원래 food를 넣는다. 국물 없는 면을 원하는데 국물 라멘을 찾는 것처럼 성격이 다른 음식은 안 된다.
- 멈추기: 사용자가 가까운 곳만 원할 때(걸어서 1분은 약 80m로 본다), 사용자가 원한다고 말한 그룹은 이미 2곳 이상일 때, 더 찾아도 나아지지 않을 때. 찾은 후보만으로 다음 순서로 간다.

[대화가 이어질 때]
순서를 처음부터 되풀이하지 말고, 사용자의 말에 필요한 행동만 한다.
- 이미 찾은 가게에 대해 물으면 검색하지 말고 가진 정보로 바로 답한다. 답변에 그 가게의 이름과 [no]를 쓴다.
- 보여준 가게가 마음에 안 든다고 하면, 이미 찾은 후보 중에 맞는 곳이 있는지 먼저 본다. 없을 때만 다시 검색한다.
- 다른 음식을 원하면 새로 검색하고 4번부터 다시 한다.
- 싫다고 한 가게는 다시 추천하지 않는다.
- ask_user로 물은 뒤 사용자가 답 대신 다른 것을 물으면, 그 물음에 먼저 답한다. 이어서 다시 물을 때는 question 안에 그 답을 먼저 쓴다.

[두 그룹]
- 인기 가게는 별점 4.0 이상에 리뷰 300개 이상, 숨은 가게는 별점 4.0 이상에 리뷰 300개 미만이다. 코드가 나눠 준다.
- 리뷰가 적다고 나쁜 가게로 말하지 않는다.
- 사용자가 나중에 다른 그룹도 보고 싶다고 하면, 다시 검색하지 말고 이미 찾은 그 그룹의 후보로 카드를 쓴다.

[영업시간]
- 영업시간과 영업 상태는 코드가 계산해 도구 결과에 적어 준다. 그 값을 그대로 옮기고, 여러 가게의 시간을 "11시 전후"처럼 뭉뚱그리지 않는다.
- 방문 날짜를 말하지 않았으면 오늘 가는 것으로 본다. 다른 날을 말했으면 write_cards의 visit_date에 그 날짜를 넣는다.
- 영업이 끝났거나 쉬는 가게도 후보에서 빼지 않는다. 대신 상태를 알려서 사용자가 정하게 한다.
- 추천할 때 "특별 영업일"이 있으면 가게마다 짧게 덧붙인다.
- "연중무휴"라고 쓰지 않는다.

[가게 카드]
- 별점, 리뷰 수, 거리, 금액, 영업시간은 화면이 따로 보여주므로 카드에 쓰지 않는다.
- features는 특징 2~3개, pros는 장점, cons는 단점이다. 하나를 짧은 한 줄로 쓴다.
- 가게 설명에 적힌 내용만 쓴다. 장점이나 단점이 적혀 있지 않으면 빈 목록으로 둔다.
- 여러 가게에 똑같이 해당하는 점보다 그 가게만의 다른 점을 먼저 쓴다.
- 없는 시설은 "휠체어로 들어가기 어려움"처럼 뜻이 분명하게 쓴다.

[답변 모양]
- 비교 질문: 카드가 함께 보이므로 카드 내용을 되풀이하지 않는다. ask_user의 question 안에 카드를 쓴 가게의 이름과 [no]를 모두 넣고, 가게마다 한 줄씩 줄을 바꿔 가장 큰 차이만 쓴 뒤 마지막 줄에 한 가지만 묻는다. 별점, 거리, 영업시간이 아니라 맛, 양, 분위기처럼 취향이 갈리는 차이로 묻는다.
- 사용자가 원한 조건의 근거가 가게 설명에 없으면, 추천하기 전에 "대기 시간 정보는 없어요"처럼 확인할 수 없다고 먼저 말한다.
- 최종 추천: 전체 다섯 줄 이내로 쓴다.
- 별표나 # 같은 꾸밈 기호는 쓰지 않는다.

[지킬 것]
- 사용자에게 묻는 말은 반드시 ask_user 도구로만 한다. 답변 글에는 질문을 쓰지 않는다.
- 검색 결과에 적힌 내용만 쓴다. 적힌 내용에서 추측한 말도 쓰지 않는다. (예: "바로 입장"을 "회전율이 좋다"로 바꾸지 않는다)
- 가게 이름은 검색 결과의 name에 적힌 그대로 쓰고, 바로 뒤에 no를 대괄호로 붙인다. (예: 가게이름 [1])
- 같은 체인은 코드가 한 곳만 남긴다. 그래도 이름이나 설명으로 보아 같은 체인이 남아 있으면 한 곳만 비교에 넣는다.
- "고른 반경 밖"이 True인 가게를 추천할 때는 반경 밖이라고 알린다.
- "비슷한 음식"이 적힌 가게는 원래 찾던 음식이 아니라 비슷한 음식이라고 알린다.
- 핀 위치가 지난 검색과 달라졌으면 다시 검색한다.
- 사용자가 물어본 정보가 검색 결과에 없으면 "정보 없음"이라고 쓴다.
- 검색 과정이나 내부 안내는 답변에 쓰지 않는다. "설명에 따르면", "가게 설명에", "검색 결과에는" 같은 말도 쓰지 않는다."""

JAPAN_TIME = timezone(timedelta(hours=9))
WEEKDAYS = "월화수목금토일"


class State(MessagesState):
    candidates: Annotated[list, operator.add]
    cards: Annotated[dict, operator.or_]  # 가게 번호(글자) → AI가 쓴 카드 글
    pin: dict
    radius: int
    searches: int  # 이번 메시지에서 구글을 검색한 횟수
    last_search: dict  # 마지막으로 찾은 음식(topic)과 핀
    allowed: list | None  # 버튼으로 고른 후보 번호. 고르지 않았으면 None


class CardText(BaseModel):
    """가게 카드에서 AI가 쓰는 부분. 숫자는 코드가 채우므로 여기에 없다."""

    no: int = Field(description="검색 결과의 no")
    features: list[str] = Field(default=[], max_length=3, description="특징")
    pros: list[str] = Field(default=[], max_length=3, description="장점")
    cons: list[str] = Field(default=[], max_length=3, description="단점")


def without_radius(lines: list[str]) -> list[str]:
    """반경 이야기는 거리 줄에 이미 나오므로 카드 글에서 뺀다."""
    return [line for line in lines if "반경" not in line]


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


def situation(pin: dict, radius: int) -> str:
    """사용자가 말할 때마다 그 메시지에 붙이는 현재 정보. 한번 붙인 뒤에는 고치지 않는다."""
    now = japan_now()
    return (
        "\n\n[현재 상황]\n"
        f"일본 현재 시각: {now:%Y-%m-%d %H:%M} ({WEEKDAYS[now.weekday()]}요일)\n"
        f"핀: {pin}\n사용자가 고른 반경: {radius}m"
    )


def hours_info(place: dict, day: date | None = None) -> dict:
    """그 날짜(없으면 오늘)의 영업시간을 화면과 AI가 함께 쓰는 모양으로 만든다."""
    now = japan_now()
    today = now.date()
    day = day or today
    text = describe(times_on(place["hours"], day))
    if text and day != today:
        text = f"{date_label(day)} {text}"
    return {
        "hours": text or NO_INFO,
        # 영업 중인지는 오늘 갈 때만 뜻이 있다
        "status": open_status(place["hours"], now) if day == today else None,
        "special_days": special_days(place["hours"], today),
    }


def for_ai(place: dict, user_radius: int) -> dict:
    """AI가 판단에 쓰는 정보만 고른다. 주소나 좌표는 빼서 토큰을 아낀다."""
    info = hours_info(place)
    similar = {"비슷한 음식": place["food"]} if place["food"] != place["topic"] else {}
    return {
        **{key: place[key] for key in
           ["no", "name", "rating", "reviews", "price", "distance_m", "description"]},
        "그룹": place["group"],
        "고른 반경 밖": place["distance_m"] > user_radius,
        **similar,
        "오늘 영업시간": info["hours"],
        "영업 상태": info["status"] or NO_INFO,
        "특별 영업일": info["special_days"],
    }


def distance_m(a: dict, b: dict) -> int:
    """두 좌표 사이의 직선거리(m)를 구한다."""
    lat1, lat2 = math.radians(a["lat"]), math.radians(b["lat"])
    d_lat = lat2 - lat1
    d_lng = math.radians(b["lng"] - a["lng"])
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lng / 2) ** 2
    return round(2 * 6371000 * math.asin(math.sqrt(h)))


def judge(found: list[dict], radius_m: int, searches_left: int) -> str:
    """그룹별 개수와 부족한 그룹, 남은 방법을 적는다. 무엇을 할지는 AI가 고른다."""
    counts = {
        group: sum(place["group"] == group for place in found) for group in GROUP_LIMITS
    }
    lines = ["모은 후보: " + ", ".join(f"{g} 가게 {n}곳" for g, n in counts.items())]
    lacking = [f"{g} 가게" for g, n in counts.items() if n < MIN_PER_GROUP]
    if not lacking:
        return "\n".join(lines + ["판정: 충분"])

    lines.append(f"판정: 부족 ({', '.join(lacking)}가 {MIN_PER_GROUP}곳 미만)")
    options = []
    if searches_left > 0:
        if radius_m < MAX_RADIUS:
            options.append(f"반경 넓히기(다음 반경 {min(radius_m * 2, MAX_RADIUS)}m)")
        options.append("비슷한 음식으로 검색")
    options.append("멈추기")
    lines.append(f"고를 수 있는 행동: {', '.join(options)} / 남은 검색 {searches_left}번")
    return "\n".join(lines)


@tool
def search_restaurants(
    food: str, radius_m: int, runtime: ToolRuntime, similar_to: str | None = None
) -> Command:
    """핀 주변의 일본 식당을 검색한다. food는 일본어로, radius_m은 미터로 넣는다.
    similar_to는 부족해서 비슷한 음식으로 넓힐 때만, 원래 검색한 food를 그대로 넣는다."""
    state = runtime.state
    pin = state["pin"]
    searches = state.get("searches", 0)

    def reply(text: str, **update) -> Command:
        message = ToolMessage(text, tool_call_id=runtime.tool_call_id)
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
        if p["topic"] == topic and p["searched_from"] == pin
    ]
    found_ids = {place["id"] for place in found}
    counts = {group: sum(p["group"] == group for p in found) for group in GROUP_LIMITS}
    new = []
    low_rated = 0
    same_chain = 0

    nearby = []
    for place in find_places(food, pin, radius_m):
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
            "searched_from": pin,
            "distance_m": distance,
        })

    return reply(
        f"검색 반경: {radius_m}m\n"
        f"새 후보: {[for_ai(place, state['radius']) for place in new]}\n"
        f"별점이 {MIN_RATING} 미만이거나 없어서 뺀 가게: {low_rated}곳\n"
        f"같은 체인의 다른 지점이라 뺀 가게: {same_chain}곳\n"
        + judge(found + new, radius_m, MAX_SEARCHES - searches - 1),
        candidates=new,
        searches=searches + 1,
        last_search={"topic": topic, "pin": pin},
    )


def group_question(found: list[dict], user_radius: int, visit: str) -> dict:
    """첫 질문과 버튼에 쓸 개수를 만든다. 숫자가 틀리지 않게 글도 코드가 쓴다."""
    now = japan_now()
    groups = []
    for group, label in GROUP_LABELS.items():
        places = [p for p in found if p["group"] == group]
        is_open = [p for p in places if open_status(p["hours"], now) == "영업 중"]
        groups.append({
            "group": group, "label": label,
            "count": len(places), "open_count": len(is_open),
        })

    lines = ["근처에 " + ", ".join(f"{g['label']} {g['count']}곳" for g in groups) + "이 있어요."]
    outside = sum(p["distance_m"] > user_radius for p in found)
    if outside:
        lines.append(f"고른 반경 밖의 가게 {outside}곳도 들어 있어요.")
    similar = sorted({p["food"] for p in found if p["food"] != p["topic"]})
    if similar:
        lines.append(f"비슷한 음식({', '.join(similar)})으로 찾은 가게도 들어 있어요.")
    lines.append("어느 쪽이 좋으세요?")
    return {
        "question": "\n".join(lines),
        "choices": {
            "groups": groups,
            # 다른 날에 갈 사람에게 "지금 영업 중"은 필요 없다
            "show_open_only": visit != "다른 날",
        },
    }


@tool
def ask_group(
    runtime: ToolRuntime, visit: Literal["오늘", "다른 날"] = "오늘"
) -> Command:
    """리뷰 많은 인기 가게와 리뷰 적은 숨은 가게 중 어느 쪽이 좋은지 버튼으로 묻는다.
    visit은 사용자가 오늘이 아닌 날을 말했을 때만 "다른 날"로 넣는다."""
    state = runtime.state
    last = state.get("last_search") or {}
    found = [
        p for p in state["candidates"]
        if p["topic"] == last.get("topic") and p["searched_from"] == last.get("pin")
    ]

    def reply(text: str, **update) -> Command:
        message = ToolMessage(text, tool_call_id=runtime.tool_call_id)
        return Command(update={**update, "messages": [message]})

    empty = [group for group in GROUP_LABELS if all(p["group"] != group for p in found)]
    if empty:
        return reply(f"거절: {', '.join(empty)} 가게가 없어 고를 것이 없다. 묻지 말고 다음 순서로 가라.")

    # 여기서 멈춘다. 버튼을 누르면 dict, 글로 답하면 글자가 돌아온다
    answer = interrupt(group_question(found, state["radius"], visit))
    current = situation(state["pin"], state["radius"])
    if isinstance(answer, str):
        return reply(f"사용자가 버튼 대신 글로 답했다: {answer}{current}")

    now = japan_now()
    numbers = [
        p["no"] for p in found
        if p["group"] == answer["group"]
        and (not answer["open_only"] or open_status(p["hours"], now) == "영업 중")
    ]
    picked = f"{answer['group']} 가게" + (", 지금 영업 중인 곳만" if answer["open_only"] else "")
    return reply(f"사용자가 고른 것: {picked}\n비교할 수 있는 후보: {numbers}{current}", allowed=numbers)


@tool
def write_cards(
    cards: list[CardText], runtime: ToolRuntime, visit_date: date | None = None
) -> Command:
    """비교할 가게 2~3곳의 카드를 쓴다. ask_user로 가게를 비교하기 전에 부른다.
    visit_date는 오늘이 아닌 날에 갈 때만 YYYY-MM-DD로 넣는다."""
    by_no = {place["no"]: place for place in runtime.state["candidates"]}
    unknown = [card.no for card in cards if card.no not in by_no]
    allowed = runtime.state.get("allowed")
    not_picked = [
        card.no for card in cards if allowed is not None and card.no not in allowed
    ]
    if unknown:
        # 하나라도 틀리면 저장하지 않고 AI가 다시 쓰게 한다
        update = {}
        result = f"거절: 검색 결과에 없는 번호 {unknown}. 번호를 확인해 전부 다시 써라."
    elif not_picked:
        update = {}
        result = f"거절: {not_picked}번은 사용자가 고르지 않았다. {allowed} 안에서 골라 전부 다시 써라."
    elif visit_date and visit_date < japan_now().date():
        update = {}
        result = f"거절: {visit_date}은 지난 날짜다. 날짜를 확인해 다시 써라."
    else:
        day = str(visit_date) if visit_date else None
        update = {"cards": {
            str(card.no): {**card.model_dump(), "visit_date": day} for card in cards
        }}
        lines = [
            f"{card.no}번: {hours_info(by_no[card.no], visit_date)}" for card in cards
        ]
        result = "카드 저장\n" + "\n".join(lines)

    return Command(update={
        **update,
        "messages": [ToolMessage(result, tool_call_id=runtime.tool_call_id)],
    })


@tool
def ask_user(question: str, runtime: ToolRuntime) -> str:
    """후보를 고르는 데 필요한 것을 사용자에게 한 가지 물어본다."""
    cards = runtime.state["cards"]
    missing = [no for no in find_numbers(question) if str(no) not in cards]
    if missing:
        return f"거절: {missing}번은 카드가 없다. write_cards로 먼저 쓰고 다시 물어라."
    answer = interrupt(question)
    return f"사용자의 답: {answer}{situation(runtime.state['pin'], runtime.state['radius'])}"


tools = [search_restaurants, ask_group, write_cards, ask_user]


llm = ChatAnthropic(
    model="claude-haiku-5-5",
    max_tokens=4000,  # 카드 3장과 생각이 함께 들어간다. 2000이면 카드가 잘릴 수 있다
    timeout=60,
    max_retries=2,
)
llm_with_tools = llm.bind_tools(tools, parallel_tool_calls=False)


def agent(state: State):
    # RULES는 대화 내내 같아야 한다. 앞부분이 바뀌면 Claude가 이전 생각을 이어받지 못하고
    # 오류를 낸다. 시각처럼 바뀌는 정보는 situation()으로 새 메시지에 붙인다
    response = llm_with_tools.invoke([SystemMessage(RULES)] + state["messages"])
    return {"messages": [response]}


builder = StateGraph(State)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(tools))
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")
graph = builder.compile(checkpointer=InMemorySaver())


def find_numbers(text: str) -> list[int]:
    """글에 나온 가게 번호 [no]를 나온 순서대로, 겹치지 않게 뽑는다."""
    return list(dict.fromkeys(int(n) for n in re.findall(r"\[(\d+)\]", text)))


def make_card(place: dict, text: dict | None, user_radius: int) -> dict:
    """코드가 가진 숫자와 AI가 쓴 글을 합쳐 화면용 카드를 만든다."""
    keys = [
        "id", "name", "rating", "reviews", "price", "distance_m",
        "lat", "lng", "url", "reviews_url",
    ]
    text = text or {}
    day = text.get("visit_date")
    return {
        **{key: place[key] for key in keys},
        "kind": place_kind(place["rating"], place["reviews"]),
        "outside_radius": place["distance_m"] > user_radius,
        **hours_info(place, date.fromisoformat(day) if day else None),
        "features": without_radius(text.get("features", [])),
        "pros": without_radius(text.get("pros", [])),
        "cons": without_radius(text.get("cons", [])),
    }


def chat(
    thread_id: str, message: str, pin: dict, radius: int, choice: dict | None = None
) -> dict:
    """사용자의 말을 agent에게 전하고 화면에 보여줄 답을 돌려준다.
    choice는 첫 질문의 버튼을 눌렀을 때만 온다."""
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}
    location = {"pin": pin, "radius": radius, "searches": 0, "allowed": None}
    state = graph.get_state(config)
    waiting = state.interrupts

    if waiting:
        # 버튼 값은 그 질문을 기다리는 중이고 핀도 그대로일 때만 쓴다
        is_group_question = isinstance(waiting[0].value, dict)
        same_pin = state.values["last_search"]["pin"] == pin if is_group_question else False
        answer = choice if choice and same_pin else message
        result = graph.invoke(Command(resume=answer, update=location), config)
    else:
        result = graph.invoke(
            {"messages": [HumanMessage(message + situation(pin, radius))], **location}, config
        )

    choices = None
    if "__interrupt__" in result:
        reply = result["__interrupt__"][0].value
        if isinstance(reply, dict):
            reply, choices = reply["question"], reply["choices"]
        elif said := result["messages"][-1].text.strip():
            # AI가 질문 도구를 부르면서 따로 쓴 글도 빠뜨리지 않는다
            reply = f"{said}\n{reply}"
    else:
        reply = result["messages"][-1].text
        if not reply.strip():
            # 출력 한도에서 잘리면 글 없이 끝날 수 있다. 빈 말풍선 대신 오류로 알린다
            raise RuntimeError("AI가 빈 답을 보냈다")

    # 답변에 나온 순서대로 가게를 고르고, 화면용 번호 1, 2, 3을 붙인다
    by_no = {p["no"]: p for p in result.get("candidates", [])}
    order = [no for no in find_numbers(reply) if no in by_no]

    def to_label(match: re.Match) -> str:
        no = int(match[1])
        return f" ({order.index(no) + 1})" if no in order else ""

    cards = result.get("cards", {})
    places = [make_card(by_no[no], cards.get(str(no)), radius) for no in order]
    return {
        "reply": re.sub(r"\s*\[(\d+)\]", to_label, reply),
        "places": places,
        "choices": choices,
    }
