"""구글과 Claude를 부르지 않고 시험하기 위한 가짜 응답."""
import json
import re
import uuid
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage

from places import parse_places

SAMPLE = Path(__file__).parent.parent / "samples" / "search_response.json"

CARDS = [
    {
        "no": 1,
        "features": ["진한 간장 양념의 아부라소바 전문점"],
        "pros": ["토핑 종류가 많음"],
        "cons": ["저녁에는 줄이 김"],
    },
    {
        "no": 2,
        "features": ["카운터 8석의 작은 가게", "담백한 국물"],
        "pros": ["바로 입장할 수 있음"],
        "cons": ["현금만 받음"],
    },
    {"no": 3, "features": ["매운맛 단계를 고를 수 있음"]},
]


def fake_places(*args) -> list[dict]:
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
    """화면 확인용 가짜 AI. 검색 → 그룹 질문 → 카드 → 취향 질문 → 추천 순서로 움직인다."""

    QUESTIONS = {
        1: "가짜 아부라소바 본점 [1]은 토핑이 다양해요.",
        2: "가짜 골목 소바 [2]는 바로 들어갈 수 있어요.",
        3: "가짜 새내기 멘 [3]은 맵기를 고를 수 있어요.",
    }

    def invoke(self, messages):
        last = messages[-1]
        if isinstance(last, HumanMessage):
            return call("search_restaurants", food="油そば", radius_m=500)
        if "새 후보" in last.text:
            return call("ask_group")

        # 사용자가 버튼으로 고른 후보 번호. 글로 답했으면 세 곳 모두 쓴다
        numbers = [1, 2, 3]
        for message in messages:
            if picked := re.search(r"비교할 수 있는 후보: \[(.*)\]", message.text):
                numbers = [int(n) for n in re.findall(r"\d+", picked[1])]

        if last.text.startswith("사용자가"):
            return call("write_cards", cards=[c for c in CARDS if c["no"] in numbers])
        if "카드 저장" in last.text and len(numbers) > 1:
            lines = [self.QUESTIONS[no] for no in numbers]
            return call("ask_user", question="\n".join(lines + ["어느 쪽이 좋으세요?"]))
        return AIMessage("\n".join(["추천해요.", *(self.QUESTIONS[no] for no in numbers[:2])]))
