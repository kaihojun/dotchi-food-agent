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
        "fits_food": True,
        "point": "토핑을 골라 먹는 재미",
        "features": ["진한 간장 양념의 아부라소바 전문점"],
        "pros": ["토핑 종류가 많음"],
        "cons": ["저녁에는 줄이 김"],
    },
    {
        "no": 2,
        "fits_food": True,
        "point": "담백한 국물",
        "features": ["카운터 8석의 작은 가게", "담백한 국물"],
        "pros": ["바로 입장할 수 있음"],
        "cons": ["현금만 받음"],
    },
    {"no": 3, "fits_food": True, "point": "매운맛 단계", "features": ["매운맛 단계를 고를 수 있음"]},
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
        1: ("가짜 아부라소바 본점", "토핑을 골라 먹는 재미"),
        2: ("가짜 골목 소바", "기다리지 않는 작은 가게"),
        3: ("가짜 새내기 멘", "맵기를 고르는 매운맛"),
    }

    def store(self, messages, no: int) -> int:
        """다시 찾으면 같은 가게에도 4번부터 새 번호가 붙는다. 이름을 보고 원래 번호를 찾는다."""
        text = "\n".join(m.text for m in messages if m.type == "tool")
        block = re.search(rf"'no': {no},(.*?)(?='no': \d|$)", text, re.DOTALL)
        for base, (name, _) in self.QUESTIONS.items():
            if block and name in block[1]:
                return base
        return (no - 1) % len(self.QUESTIONS) + 1

    def invoke(self, messages):
        last = messages[-1]
        if isinstance(last, HumanMessage) and "시부야" in last.text:
            return call("move_pin", place="渋谷駅", label="시부야역")
        # 화면에서 고른 반경을 그대로 쓴다
        chosen = re.findall(r"사용자가 고른 반경: (\d+)m", last.text)
        radius = int(chosen[-1]) if chosen else 500
        if "다시 찾아" in last.text:
            return call("search_restaurants", food="油そば", radius_m=radius)
        # "1번으로 할게요"처럼 화면의 가게를 고른 경우
        if isinstance(last, HumanMessage) and (picked := re.search(r"번\((.+?) \[(\d+)\]\)으로 할게요", last.text)):
            return AIMessage(f"좋은 선택이에요!\n선택: {picked[1]} [{picked[2]}]\n- 현금만 받아요")
        answered = last.text.startswith("사용자의 답")
        if (isinstance(last, HumanMessage) and not answered) or last.text.startswith("핀을 옮겼다"):
            return call("search_restaurants", food="油そば", radius_m=radius)
        if "새 후보" in last.text:
            one_group = "인기 가게 0곳" in last.text or "숨은 가게 0곳" in last.text
            return AIMessage("이 근처에는 한쪽 가게뿐이에요.") if one_group else call("ask_group")

        # 사용자가 버튼으로 고른 후보 번호. 글로 답했으면 세 곳 모두 쓴다
        numbers = [1, 2, 3]
        for message in messages:
            if picked := re.search(r"비교할 수 있는 후보: \[(.*)\]", message.text):
                numbers = [int(n) for n in re.findall(r"\d+", picked[1])]

        if last.text.startswith("사용자가"):
            cards = [{**CARDS[self.store(messages, no) - 1], "no": no} for no in numbers]
            return call("write_cards", cards=cards, question="어느 쪽이 더 끌리세요?")
        lines = ["말씀하신 취향에 맞춰 이 가게를 추천할게요."]
        for title, no in zip(["추천", "다른 후보"], numbers):
            name, point = self.QUESTIONS[self.store(messages, no)]
            lines += [f"{title}: {name} [{no}]", f"- {point}"]
        return AIMessage("\n".join(lines))
