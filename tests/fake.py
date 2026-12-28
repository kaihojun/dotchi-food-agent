"""구글과 Claude를 부르지 않고 시험하기 위한 가짜 응답."""
import json
import uuid
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage

from places import parse_places

SAMPLE = Path(__file__).parent.parent / "samples" / "search_response.json"

CARDS = [
    {
        "no": 1,
        "hours": "오전 11시~오후 10시",
        "features": ["진한 간장 양념의 아부라소바 전문점"],
        "pros": ["토핑 종류가 많음"],
        "cons": ["저녁에는 줄이 김"],
    },
    {
        "no": 2,
        "hours": "오전 11시 30분~오후 9시",
        "features": ["카운터 8석의 작은 가게", "담백한 국물"],
        "pros": ["바로 입장할 수 있음"],
        "cons": ["현금만 받음"],
    },
    {"no": 3, "features": ["매운맛 단계를 고를 수 있음"]},
]


def fake_places(food: str, pin: dict, radius_m: int) -> list[dict]:
    return parse_places(json.loads(SAMPLE.read_text(encoding="utf-8")))


def call(name: str, **args) -> AIMessage:
    """AI가 도구를 부르는 메시지를 만든다."""
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": str(uuid.uuid4())}])


class ScriptedLLM:
    """정해 둔 메시지를 순서대로 내놓는 가짜 AI. 받은 메시지는 기록한다."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.received = []

    def invoke(self, messages):
        self.received.append(messages)
        return self.responses.pop(0)


class DemoLLM:
    """화면 확인용 가짜 AI. 검색 → 카드 → 질문 → 추천 순서로 움직인다."""

    def invoke(self, messages):
        last = messages[-1]
        if isinstance(last, HumanMessage):
            return call("search_restaurants", food="油そば", radius_m=500)
        if last.name == "search_restaurants" or "새 후보" in last.text:
            return call("write_cards", cards=CARDS)
        if "카드 저장" in last.text:
            return call(
                "ask_user",
                question="가짜 아부라소바 본점 [1]은 토핑이 다양하고, 가짜 골목 소바 [2]는 "
                "바로 들어갈 수 있고, 가짜 새내기 멘 [3]은 맵기를 고를 수 있어요.\n"
                "어느 쪽이 좋으세요?",
            )
        return AIMessage(
            "가짜 골목 소바 [2]를 추천해요. 바로 입장할 수 있어요.\n"
            "다른 후보는 가짜 아부라소바 본점 [1]이에요."
        )
