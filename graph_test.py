from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition, ToolRuntime
from langgraph.types import Command, interrupt
import operator
from typing import Annotated

load_dotenv()

FAKE_DATA = {
    "新宿": [
        {"name": "멘야A 본점", "chain": "멘야A", "rating": 4.5, "reviews": 300, "note": "줄이 김", "distance_m": 400},
        {"name": "멘야A 2호점", "chain": "멘야A", "rating": 4.4, "reviews": 20, "note": "정보 없음", "distance_m": 600},
        {"name": "소바B", "chain": "소바B", "rating": 4.3, "reviews": 700, "note": "바로 입장", "distance_m": 300},
        {"name": "라멘C", "chain": "라멘C", "rating": 2.7, "reviews": 180, "note": "정보 없음", "distance_m": 200},
    ],
    "新大久保": [
        {"name": "아부라D", "chain": "아부라D", "rating": 4.2, "reviews": 250, "note": "매운맛", "distance_m": 1300},
        {"name": "멘E", "chain": "멘E", "rating": 4.0, "reviews": 90, "note": "줄 없음", "distance_m": 1500},
    ],
}

class State(MessagesState):
    candidates: Annotated[list, operator.add]

@tool
def search_restaurants(area: str, food: str, runtime: ToolRuntime) -> Command:
    """일본 식당을 검색한다. area와 food는 일본어로 넣는다."""
    found = runtime.state["candidates"]
    seen_chains = {place["chain"] for place in found}
    new = []

    for place in FAKE_DATA.get(area, []):
        if place["rating"] < 3.5:
            continue
        if place["chain"] in seen_chains:
            continue
        seen_chains.add(place["chain"])
        new.append(place)

    total = found + new
    result = f"새 후보: {new}\n지금까지 모은 후보: 총 {len(total)}곳"
    if len(total) < 3:  # 합쳐서 3곳보다 적으면
        result += "\n아직 부족하다. 가까운 다른 지역을 검색해라."
    else:
        result += "\n충분하다. 더 검색하지 말고 ask_user로 취향을 물어라."

    return Command(update={
        "candidates": new,
        "messages": [ToolMessage(result, tool_call_id=runtime.tool_call_id)],
    })


@tool
def ask_user(question: str) -> str:
    """후보를 고르는 데 필요한 취향을 사용자에게 한 가지 물어본다."""
    return interrupt(question)


tools = [search_restaurants, ask_user]


def make_llm(model_name: str):
    llm = ChatGoogleGenerativeAI(model=model_name, timeout=30, max_retries=1)
    return llm.bind_tools(tools)


llm_with_tools = make_llm("gemini-3.1-flash-lite").with_fallbacks(
    [make_llm("gemini-3.5-flash-lite"), make_llm("gemini-3.8-flash")]
)

RULES = """너는 일본 맛집 추천 agent다.
[ 순서 ]
1. 사용자가 지역을 말하지 않았으면, 검색하기 전에 ask_user로 지역을 묻는다. 지역을 추측하지 않는다.
2. 그 지역을 검색한다.
3. 같은 체인점은 한 곳만 남기고, 별점 3.5 미만은 뺀다.
4. 남은 후보가 3곳 미만이면, 반드시 가까운 다른 지역을 재탐색한다. 최대 2번까지 한다. (예: 新宿이면 新大久保)
5. 후보들의 차이를 비교해 ask_user로 취향을 한 번 묻는다. 이미 말한 취향은 묻지 않는다.
6. 가장 맞는 1곳과 이유, 다른 후보 1곳을 추천한다.


[지킬 것]
- 사용자에게 묻는 말은 반드시 ask_user 도구로만 한다. 답변 글에는 질문을 쓰지 않는다.
- 검색 결과에 적힌 내용만 쓴다. 적힌 내용에서 추측한 말도 쓰지 않는다. (예: "바로 입장"을 "회전율이 좋다"로 바꾸지 않는다.)
- 줄이나 가격 정보가 없는 가게는 "정보 없음"이라고 쓴다."""


def agent(state: State):
    response = llm_with_tools.invoke([SystemMessage(RULES)] + state["messages"])
    return {"messages": [response]}


builder = StateGraph(State)
builder.add_node("agent", agent)
builder.add_node("tools", ToolNode(tools))
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")
graph = builder.compile(checkpointer=InMemorySaver())

config = {"configurable": {"thread_id": "test-1"}, "recursion_limit": 15}
question = input("무엇을 드시고 싶으세요? ")
result = graph.invoke({"messages": [HumanMessage(question)]}, config)

while "__interrupt__" in result:
    print("\nDotchi:", result["__interrupt__"][0].value)
    answer = input("나: ")
    result = graph.invoke(Command(resume=answer), config)

print("\nDotchi:", result["messages"][-1].text)

print("\n==== 실행 기록 ====")
for message in result["messages"]:
    message.pretty_print()