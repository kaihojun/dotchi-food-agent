import math
import operator
import re
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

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
MIN_CANDIDATES = 2
POPULAR_REVIEWS = 300  # 임시 값
FEW_REVIEWS = 10  # 임시 값
NO_INFO = "정보 없음"

RULES = """너는 일본 맛집 추천 agent다.

[순서]
1. 사용자는 지도에 핀을 찍어 위치를 정했다. 지역은 묻지 않는다.
2. 처음에는 사용자가 고른 반경으로 검색한다.
3. 검색 결과의 상태가 "부족"이고 다음 반경이 있으면, 그 반경으로 다시 검색한다. 최대 반경까지 검색했으면 찾은 후보만으로 답하고, 없으면 없다고 말한다.
4. 비교할 후보 2~3곳을 골라 write_cards로 가게 카드를 쓴다. 후보가 1곳뿐이면 1곳만 쓴다.
5. 후보가 2곳 이상이면 카드를 쓴 가게들의 차이로 ask_user를 불러 취향을 한 번 묻는다. 이미 말한 취향은 묻지 않는다.
6. 답을 들으면 가장 맞는 1곳과 이유, 다른 후보 1곳을 거리와 함께 추천한다.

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

[답변 모양]
- 비교 질문: 카드가 함께 보이므로 카드 내용을 되풀이하지 않는다. ask_user의 question 안에 카드를 쓴 가게의 이름과 [no]를 모두 넣고, 가장 큰 차이를 세 줄 이내로 묻는다.
- 최종 추천: 전체 다섯 줄 이내로 쓴다.
- 별표나 # 같은 꾸밈 기호는 쓰지 않는다.

[지킬 것]
- 사용자에게 묻는 말은 반드시 ask_user 도구로만 한다. 답변 글에는 질문을 쓰지 않는다.
- 검색 결과에 적힌 내용만 쓴다. 적힌 내용에서 추측한 말도 쓰지 않는다. (예: "바로 입장"을 "회전율이 좋다"로 바꾸지 않는다)
- 가게 이름은 검색 결과의 name에 적힌 그대로 쓰고, 바로 뒤에 no를 대괄호로 붙인다. (예: 가게이름 [1])
- 이름이나 설명으로 보아 같은 체인이면 한 곳만 비교에 넣는다.
- 사용자가 고른 반경 밖의 가게를 추천할 때는 반경 밖이라고 알린다.
- 핀 위치가 지난 검색과 달라졌으면 다시 검색한다.
- 사용자가 물어본 정보가 검색 결과에 없으면 "정보 없음"이라고 쓴다.
- 검색 과정이나 내부 안내는 답변에 쓰지 않는다."""

JAPAN_TIME = timezone(timedelta(hours=9))
WEEKDAYS = "월화수목금토일"


class State(MessagesState):
    candidates: Annotated[list, operator.add]
    cards: Annotated[dict, operator.or_]  # 가게 번호(글자) → AI가 쓴 카드 글
    pin: dict
    radius: int


class CardText(BaseModel):
    """가게 카드에서 AI가 쓰는 부분. 숫자는 코드가 채우므로 여기에 없다."""

    no: int = Field(description="검색 결과의 no")
    features: list[str] = Field(default=[], max_length=3, description="특징")
    pros: list[str] = Field(default=[], max_length=3, description="장점")
    cons: list[str] = Field(default=[], max_length=3, description="단점")


def place_kind(rating: float | None, reviews: int | None) -> str | None:
    """별점과 리뷰 수로 가게 종류를 정한다. 어디에도 들지 않으면 None."""
    if rating is None or reviews is None:
        return None
    if reviews < FEW_REVIEWS:
        return "리뷰가 아주 적음"
    if rating < 4.0:
        return None
    return "검증된 인기 가게" if reviews >= POPULAR_REVIEWS else "숨은 가게 후보"


def japan_now() -> datetime:
    return datetime.now(JAPAN_TIME)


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


def for_ai(place: dict) -> dict:
    """AI가 판단에 쓰는 정보만 고른다. 주소나 좌표는 빼서 토큰을 아낀다."""
    info = hours_info(place)
    return {
        **{key: place[key] for key in
           ["no", "name", "rating", "reviews", "price", "distance_m", "description"]},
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


@tool
def search_restaurants(food: str, radius_m: int, runtime: ToolRuntime) -> Command:
    """핀 주변의 일본 식당을 검색한다. food는 일본어로, radius_m은 미터로 넣는다."""
    pin = runtime.state["pin"]
    radius_m = min(radius_m, MAX_RADIUS)
    found = [
        p for p in runtime.state["candidates"]
        if p["food"] == food and p["searched_from"] == pin
    ]
    found_ids = {place["id"] for place in found}
    new = []

    for place in find_places(food, pin, radius_m):
        distance = distance_m(pin, place)
        if distance > radius_m:
            continue
        if place["rating"] is not None and place["rating"] < 3.5:
            continue
        if place["id"] in found_ids:
            continue
        new.append({
            "no": len(runtime.state["candidates"]) + len(new) + 1,
            **place,
            "food": food,
            "searched_from": pin,
            "distance_m": distance,
        })

    total = found + new
    if len(total) >= MIN_CANDIDATES:
        status = "충분"
    elif radius_m < MAX_RADIUS:
        status = f"부족, 다음 반경: {min(radius_m * 2, MAX_RADIUS)}m"
    else:
        status = "부족, 최대 반경까지 검색함"
    result = (
        f"검색 반경: {radius_m}m\n새 후보: {[for_ai(place) for place in new]}\n"
        f"지금까지 모은 후보: 총 {len(total)}곳\n상태: {status}"
    )

    return Command(update={
        "candidates": new,
        "messages": [ToolMessage(result, tool_call_id=runtime.tool_call_id)],
    })


@tool
def write_cards(
    cards: list[CardText], runtime: ToolRuntime, visit_date: date | None = None
) -> Command:
    """비교할 가게 2~3곳의 카드를 쓴다. ask_user로 가게를 비교하기 전에 부른다.
    visit_date는 오늘이 아닌 날에 갈 때만 YYYY-MM-DD로 넣는다."""
    by_no = {place["no"]: place for place in runtime.state["candidates"]}
    unknown = [card.no for card in cards if card.no not in by_no]
    if unknown:
        # 하나라도 틀리면 저장하지 않고 AI가 다시 쓰게 한다
        update = {}
        result = f"거절: 검색 결과에 없는 번호 {unknown}. 번호를 확인해 전부 다시 써라."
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
    return interrupt(question)


tools = [search_restaurants, write_cards, ask_user]


llm = ChatAnthropic(
    model="claude-haiku-5-5",
    max_tokens=2000,
    timeout=30,
    max_retries=2,
)
llm_with_tools = llm.bind_tools(tools, parallel_tool_calls=False)


def agent(state: State):
    now = japan_now()
    current = f"""

[현재 상황]
일본 현재 시각: {now:%Y-%m-%d %H:%M} ({WEEKDAYS[now.weekday()]}요일)
핀: {state['pin']}
사용자가 고른 반경: {state['radius']}m"""
    response = llm_with_tools.invoke(
        [SystemMessage(RULES + current)] + state["messages"]
    )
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


def make_card(place: dict, text: dict | None) -> dict:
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
        **hours_info(place, date.fromisoformat(day) if day else None),
        "features": text.get("features", []),
        "pros": text.get("pros", []),
        "cons": text.get("cons", []),
    }


def chat(thread_id: str, message: str, pin: dict, radius: int) -> dict:
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}
    location = {"pin": pin, "radius": radius}
    waiting = graph.get_state(config).interrupts

    if waiting:
        result = graph.invoke(Command(resume=message, update=location), config)
    else:
        result = graph.invoke(
            {"messages": [HumanMessage(message)], **location}, config
        )

    if "__interrupt__" in result:
        reply = result["__interrupt__"][0].value
    else:
        reply = result["messages"][-1].text

    # 답변에 나온 순서대로 가게를 고르고, 화면용 번호 1, 2, 3을 붙인다
    by_no = {p["no"]: p for p in result.get("candidates", [])}
    order = [no for no in find_numbers(reply) if no in by_no]

    def to_label(match: re.Match) -> str:
        no = int(match[1])
        return f" ({order.index(no) + 1})" if no in order else ""

    cards = result.get("cards", {})
    places = [make_card(by_no[no], cards.get(str(no))) for no in order]
    return {"reply": re.sub(r"\s*\[(\d+)\]", to_label, reply), "places": places}
