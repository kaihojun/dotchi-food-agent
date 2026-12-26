from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage

load_dotenv()

FAKE_DATA = {
    "新宿": "멘야A 본점 4.5(300) / 멘야A 2호점 4.4(20) / 소바B 4.3(700) / 라멘C 2.7(180)",
    "新大久保": "아부라D 4.2(250), 매운맛 / 멘E 4.0(90), 줄 없음",
}

@tool
def search_restaurants(area: str, food: str) -> str:
    """일본 식당을 검색한다. area와 food는 일본어로 넣는다."""
    return FAKE_DATA.get(area, "결과 없음")


print("1. 라이브러리 불러오기 완료")
def make_llm(model_name: str):
    llm = ChatGoogleGenerativeAI(
        model=model_name,
        timeout=30,
        max_retries=1,
    )
    return llm.bind_tools([search_restaurants])


llm_with_tools = make_llm("gemini-3.1-flash-lite").with_fallbacks(
    [
        make_llm("gemini-3.5-flash-lite"),
        make_llm("gemini-3.8-flash"),
    ]
)

RULES = """너는 일본 맛집 추천 agent다.
- 같은 체인은 한 곳만 남긴다.
- 별점 3.5 미만은 뺀다.
- 남은 후보가 3곳보다 적으면 新大久保 같은 가까운 지역을 다시 검색한다.
- "유명", "인기" 같은 평가는 검색 결과에 있을 때만 쓴다.
- 검색 결과에 없는 내용은 지어내지 않는다."""

messages = [
    SystemMessage(RULES),
    HumanMessage("신주쿠에서 아부라소바 맛집 3곳 추천해줘"),
]

for step in range(5):
    response = llm_with_tools.invoke(messages)
    messages.append(response)

    if not response.tool_calls:
        print("최종 답변:", response.text)
        break

    for call in response.tool_calls:
        print(f"[{step + 1}번째] 검색:", call["args"])
        messages.append(search_restaurants.invoke(call))