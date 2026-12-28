"""구글과 Claude를 부르지 않고 시험하기 위한 가짜 응답."""
import json
import re
import uuid
from datetime import date
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage

from places import parse_places

SAMPLE = Path(__file__).parent.parent / "samples" / "search_response.json"

CARDS = [
    {
        "no": 1,
        "fits_food": True,
        "point": "토핑을 골라 먹는 재미",
        "menus": [
            {"name": "特製油そば", "korean": "특제 아부라소바"},
            {"name": "チャーシュー丼"},
            {"name": "味玉"},
        ],
        "features": ["진한 간장 양념의 아부라소바 전문점"],
        "pros": ["토핑 종류가 많음"],
        "cons": ["저녁에는 줄이 김"],
    },
    {
        "no": 2,
        "fits_food": True,
        "point": "담백한 국물",
        "menus": [{"name": "塩そば"}, {"name": "鶏油そば", "korean": "닭기름 소바"}],
        "features": ["카운터 8석의 작은 가게", "담백한 국물"],
        "pros": ["바로 입장할 수 있음"],
        "cons": ["현금만 받음"],
    },
    {"no": 3, "fits_food": True, "point": "매운맛 단계", "features": ["매운맛 단계를 고를 수 있음"]},
]


def fake_places(*args) -> list[dict]:
    return parse_places(json.loads(SAMPLE.read_text(encoding="utf-8")))


# 좁히는 질문을 시험할 가게. 이름, 별점, 리뷰 수, 설명
SUSHI = [
    ("가짜 스시 하나", 4.5, 1500, "숙성한 참치가 유명한 스시집입니다."),
    ("가짜 스시 후타", 4.3, 900, "참치 뱃살을 두껍게 써는 스시집입니다."),
    ("가짜 스시 미츠", 4.2, 700, "회전 레일에서 골라 먹는 스시집입니다."),
    ("가짜 스시 요츠", 4.1, 600, "아이와 가기 좋은 회전 스시집입니다."),
    ("가짜 스시 이츠", 4.4, 400, "서서 먹는 스시집입니다."),
    ("가짜 스시 무츠", 4.6, 120, "참치와 성게를 내는 스시집입니다."),
    ("가짜 스시 나나", 4.7, 80, "주인 혼자 운영하는 스시집입니다."),
]


def many_places(*args) -> list[dict]:
    """인기 5곳, 숨은 2곳"""
    base = fake_places()[0]
    return [
        {
            **base, "id": f"fake-sushi-{i}", "name": name, "rating": rating, "reviews": reviews,
            "description": text, "chain": None, "site": None,
            "lat": 35.6896 + 0.0009 * (i - 4), "lng": 139.7006 + 0.0012 * (i % 3 - 1),
        }
        for i, (name, rating, reviews, text) in enumerate(SUSHI, 1)
    ]


def far_places(*args) -> list[dict]:
    """가까운 인기 가게 3곳과 반경 500m 밖의 인기 가게 2곳. 숨은 가게가 없어 반경을 넓히게 된다"""
    places = many_places()[:5]
    for place in places[3:]:
        place["lat"] += 0.0065
    return places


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

    def said_day(self, messages) -> dict:
        """마지막에 "1월 2일"이라고 말했으면 그날로 묻는다."""
        human = [m.text.split("[현재 상황]")[0] for m in messages if isinstance(m, HumanMessage)]
        found = re.search(r"(\d+)월 (\d+)일", human[-1])
        if not found:
            return {}
        month, day = int(found[1]), int(found[2])
        today = date.today()
        year = today.year + ((month, day) < (today.month, today.day))
        return {"visit_date": str(date(year, month, day))}

    def sushi(self, messages) -> dict:
        """검색 결과의 no로 초밥 가게의 이름과 설명을 찾는다."""
        text = "\n".join(m.text for m in messages if m.type == "tool")
        words = {name: words for name, _, _, words in SUSHI}
        found = re.findall(r"'no': (\d+), 'name': '([^']+)'", text)
        return {int(no): (name, words[name]) for no, name in found if name in words}

    def invoke_sushi(self, messages):
        """초밥은 가게가 많아서 좁히는 질문을 거친다."""
        last, stores = messages[-1], self.sushi(messages)
        picked = re.search(r"비교할 수 있는 후보: \[(.*)\]", last.text)
        numbers = [int(n) for n in re.findall(r"\d+", picked[1])] if picked else []
        if "예약" in last.text:
            no = min(stores)
            return AIMessage(f"{stores[no][0]} [{no}]의 예약 정보는 없어요.")
        if last.text.startswith("좁히는 질문의 답: 사용자가"):
            pool = re.search(r"취향이면 \[(.*?)\]", last.text)[1]
            chosen = [int(n) for n in pool.split(", ")][:3]
            cards = [{"no": n, "fits_food": True, "features": []} for n in chosen]
            return call("write_cards", cards=cards, question="어느 쪽이 더 끌리세요?")
        if not picked:
            numbers = list(stores)
        if "ask_narrow로" in last.text or last.text.startswith("사용자가 버튼 대신"):
            options = [
                {"label": label, "numbers": [n for n in numbers if word in stores[n][1]]}
                for label, word in [("참치", "참치"), ("회전 스시", "회전")]
            ]
            return call("ask_narrow", question="어떤 스시가 끌리세요?", options=options)
        if picked:
            numbers = [*numbers[:2], numbers[-1]] if "골라 달라고" in last.text else numbers
            cards = [
                {"no": n, "fits_food": True, "point": stores[n][1].split(" 스시집")[0], "features": []}
                for n in numbers
            ]
            return call("write_cards", cards=cards, question="어느 쪽이 더 끌리세요?")
        shown = re.findall(r"번 = (.+?) \[(\d+)\]", last.text)
        titles = zip(["추천", "다른 후보"], reversed(shown))
        return AIMessage("이 가게를 추천할게요!\n" + "\n".join(f"{t}: {name} [{no}]" for t, (name, no) in titles))

    def invoke(self, messages):
        last = messages[-1]
        if isinstance(last, HumanMessage) and "돈카츠" in last.text:
            return call("search_restaurants", food="とんかつ", radius_m=500)
        if self.sushi(messages) and "새 후보" in last.text:
            if "남은 검색 2번" in last.text:
                return call("search_restaurants", food="とんかつ", radius_m=1000)
            if "ask_narrow로" in last.text:
                return self.invoke_sushi(messages)
        if isinstance(last, HumanMessage) and "초밥" in last.text:
            return call("search_restaurants", food="寿司", radius_m=500)
        if isinstance(last, HumanMessage) and "시부야" in last.text:
            return call("move_pin", place="渋谷駅", label="시부야역")
        # 화면에서 고른 반경을 그대로 쓴다
        chosen = re.findall(r"사용자가 고른 반경: (\d+)m", last.text)
        radius = int(chosen[-1]) if chosen else 500
        if "다시 찾아" in last.text:
            return call("search_restaurants", food="油そば", radius_m=radius)
        if isinstance(last, HumanMessage) and "아니요, 괜찮아요" in last.text:
            return AIMessage("네, 맛있게 드세요!")
        # "1번으로 할게요"처럼 화면의 가게를 고른 경우
        if isinstance(last, HumanMessage) and (picked := re.search(r"번\((.+?) \[(\d+)\]\)으로 할게요", last.text)):
            return AIMessage(f"좋은 선택이에요!\n선택: {picked[1]} [{picked[2]}]\n- 현금만 받아요")
        answered = last.text.startswith("사용자의 답")
        if self.sushi(messages) and (answered or "글로 답했다" in last.text or "예약" in last.text or "비교할 수 있는 후보" in last.text):
            return self.invoke_sushi(messages)
        picked_group = last.text.startswith("사용자가 고른 것")
        if (isinstance(last, HumanMessage) and not answered and not picked_group) or last.text.startswith("핀을 옮겼다"):
            return call("search_restaurants", food="油そば", radius_m=radius)
        if "새 후보" in last.text:
            one_group = "인기 가게 0곳" in last.text or "숨은 가게 0곳" in last.text
            return AIMessage("이 근처에는 한쪽 가게뿐이에요.") if one_group else call("ask_group", **self.said_day(messages))

        # 사용자가 버튼으로 고른 후보 번호. 글로 답했으면 세 곳 모두 쓴다
        numbers = [1, 2, 3]
        for message in messages:
            if picked := re.search(r"비교할 수 있는 후보: \[(.*)\]", message.text):
                numbers = [int(n) for n in re.findall(r"\d+", picked[1])]

        if last.text.startswith("사용자가"):
            cards = [{**CARDS[self.store(messages, no) - 1], "no": no} for no in numbers]
            return call("write_cards", cards=cards, question="어느 쪽이 더 끌리세요?")
        if len(numbers) == 1:
            # 실제 AI처럼 "추천:"을 빠뜨린다. 코드가 추천 모양으로 바꿔야 한다
            name, point = self.QUESTIONS[self.store(messages, numbers[0])]
            return AIMessage(f"{name} [{numbers[0]}]\n- {point}")
        lines = ["말씀하신 취향에 맞춰 이 가게를 추천할게요."]
        for title, no in zip(["추천", "다른 후보"], numbers):
            name, point = self.QUESTIONS[self.store(messages, no)]
            lines += [f"{title}: {name} [{no}]", f"- {point}"]
        return AIMessage("\n".join(lines))
