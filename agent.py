import math
import operator
from typing import Annotated

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, ToolRuntime, tools_condition
from langgraph.types import Command, interrupt

load_dotenv()

MAX_RADIUS = 2000

# 연습용 가짜 가게 (신주쿠역 주변의 아부라소바 가게라고 가정)
FAKE_PLACES = [
    {"name": "멘야A 본점", "chain": "멘야A", "rating": 4.5, "reviews": 300, "note": "줄이 김", "lat": 35.6932, "lng": 139.7006},
    {"name": "멘야A 2호점", "chain": "멘야A", "rating": 4.4, "reviews": 20, "note": "정보 없음", "lat": 35.6896, "lng": 139.6940},
    {"name": "소바B", "chain": "소바B", "rating": 4.3, "reviews": 700, "note": "바로 입장", "lat": 35.6896, "lng": 139.7039},
    {"name": "라멘C", "chain": "라멘C", "rating": 2.7, "reviews": 180, "note": "정보 없음", "lat": 35.6878, "lng": 139.7006},
    {"name": "아부라D", "chain": "아부라D", "rating": 4.2, "reviews": 250, "note": "매운맛", "lat": 35.6977, "lng": 139.7006},
    {"name": "멘E", "chain": "멘E", "rating": 4.0, "reviews": 90, "note": "줄 없음", "lat": 35.6975, "lng": 139.7030},
]

RULES = """너는 일본 맛집 추천 agent다.

[순서]
1. 사용자는 지도에 핀을 찍어 위치를 정했다. 지역은 묻지 않는다.
2. 처음에는 사용자가 고른 반경으로 검색한다.
3. 결과가 부족하다고 하면, 알려준 반경으로 넓혀 다시 검색한다.
4. 후보들의 차이를 비교해 ask_user로 취향을 한 번 묻는다. 각 선택의 장점과 단점을 함께 말한다. 이미 말한 취향은 묻지 않는다. (예: 줄은 길지만 별점 4.5인 곳, 별점 4.3이고 바로 입장하는 곳)
5. 가장 맞는 1곳과 이유, 다른 후보 1곳을 거리와 함께 추천한다.

[지킬 것]
- 사용자에게 묻는 말은 반드시 ask_user 도구로만 한다. 답변 글에는 질문을 쓰지 않는다.
- 검색 결과에 적힌 내용만 쓴다. 적힌 내용에서 추측한 말도 쓰지 않는다. (예: "바로 입장"을 "회전율이 좋다"로 바꾸지 않는다)
- 가게 이름은 검색 결과에 적힌 그대로 쓴다.
- 사용자가 고른 반경 밖의 가게를 추천할 때는 반경 밖이라고 알린다.
- 핀 위치가 지난 검색과 달라졌으면 다시 검색한다.
- 줄이나 가격 정보가 없는 가게는 "정보 없음"이라고 쓴다.
- 별표나 # 같은 꾸밈 기호 없이 짧은 글로 답한다."""


class State(MessagesState):
    candidates: Annotated[list, operator.add]
    pin: dict
    radius: int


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
    seen_chains = {place["chain"] for place in found}
    new = []

    for place in FAKE_PLACES:
        distance = distance_m(pin, place)
        if distance > radius_m:
            continue
        if place["rating"] < 3.5:
            continue
        if place["chain"] in seen_chains:
            continue
        seen_chains.add(place["chain"])
        new.append({**place, "food": food, "searched_from": pin, "distance_m": distance})

    total = found + new
    result = f"핀 {pin}에서 {radius_m}m 안의 새 후보: {new}\n지금까지 모은 후보: 총 {len(total)}곳"
    if len(total) >= 3:
        result += "\n충분하다. 더 검색하지 말고 ask_user로 취향을 물어라."
    elif radius_m < MAX_RADIUS:
        result += f"\n아직 부족하다. radius_m을 {min(radius_m * 2, MAX_RADIUS)}으로 넓혀 다시 검색해라."
    else:
        result += "\n더 넓힐 수 없다. 찾은 후보만으로 답하고, 없으면 없다고 말해라."

    return Command(update={
        "candidates": new,
        "messages": [ToolMessage(result, tool_call_id=runtime.tool_call_id)],
    })


@tool
def ask_user(question: str) -> str:
    """후보를 고르는 데 필요한 것을 사용자에게 한 가지 물어본다."""
    return interrupt(question)


tools = [search_restaurants, ask_user]


def make_llm(model_name: str):
    llm = ChatGoogleGenerativeAI(model=model_name, timeout=30, max_retries=1)
    return llm.bind_tools(tools)


llm_with_tools = make_llm("gemini-3.1-flash-lite").with_fallbacks(
    [make_llm("gemini-3.5-flash-lite"), make_llm("gemini-3.8-flash")]
)


def agent(state: State):
    location = f"\n\n[현재 위치]\n핀: {state['pin']}, 사용자가 고른 반경: {state['radius']}m"
    response = llm_with_tools.invoke(
        [SystemMessage(RULES + location)] + state["messages"]
    )
    return {"messages": [response]}


builder = StateGraph(State)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(tools))
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")
graph = builder.compile(checkpointer=InMemorySaver())


def chat(thread_id: str, message: str, pin: dict, radius: int) -> dict:
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 15}
    location = {"pin": pin, "radius": radius}
    waiting = graph.get_state(config).interrupts

    if waiting:
        result = graph.invoke(Command(resume=message, update=location), config)
    else:
        result = graph.invoke(
            {"messages": [HumanMessage(message)], **location}, config
        )

    if "__interrupt__" in result:
        return {"reply": result["__interrupt__"][0].value, "places": []}

    reply = result["messages"][-1].text
    places = {
        p["name"]: p for p in result["candidates"]
        if p["searched_from"] == pin and p["name"] in reply
    }
    return {"reply": reply, "places": list(places.values())}
