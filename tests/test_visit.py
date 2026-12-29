"""글로 말한 날과 카드의 달력에서 고른 날로 영업시간을 계산한다."""
import unittest
import uuid
from datetime import date, datetime
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

import agent
from limits import DailyUsage
from main import app
from tests.fake import CARDS, DemoLLM, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}
FRIDAY, SATURDAY = "2027-01-01", "2027-01-02"


def search():
    return call("search_restaurants", food="油そば", radius_m=500)


def write(*numbers, **args):
    return call("write_cards", cards=[CARDS[no - 1] for no in numbers], **args)


class VisitTest(unittest.TestCase):
    """1번은 1월 1~3일 휴무, 2번은 토·일 휴무, 3번은 영업시간을 모른다. 오늘은 12월 28일(월)"""

    def setUp(self):
        self.thread = str(uuid.uuid4())
        self.now = datetime(2026, 12, 28, 15, 0, tzinfo=agent.JAPAN_TIME)
        self.replace("find_places", fake_places)
        self.replace("japan_now", lambda: self.now)

    def replace(self, name, value):
        patcher = patch.object(agent, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def use(self, *responses):
        self.llm = self.replace("llm_with_tools", ScriptedLLM(*responses))

    def send(self, message="먹고 싶어", choice=None):
        return agent.chat(self.thread, message, PIN, 500, choice)

    def heard(self, index=-1):
        return self.llm.received[index][-1].text

    def test_먼_날은_평소_영업시간이라고_알린다(self):
        place = {**fake_places()[0]}
        self.assertEqual(agent.hours_info(place, date(2027, 1, 20))["hours"],
                         "1월 20일(수) 오전 11시~다음 날 오전 4시 (평소 영업시간)")
        self.assertNotIn("평소", agent.hours_info(place, date(2026, 12, 29))["hours"])

    def test_글로_말한_날이면_달력도_따라간다(self):
        self.use(search(), call("ask_group", visit_date=FRIDAY), write(1), AIMessage("추천: 가짜 아부라소바 본점 [1]"))
        first = self.send("1월 1일에 아부라소바")
        self.assertEqual(first["visit"], FRIDAY)
        second = self.send("인기", {"group": "인기", "open_only": False})
        self.assertIn("가는 날: 2027-01-01 1월 1일(금)", self.heard(2))
        self.assertEqual(second["places"][0]["hours"], "1월 1일(금) 휴무")

    def test_오늘이라고_말하면_오늘로_돌아온다(self):
        self.use(search(), write(1, visit_date=FRIDAY), AIMessage("[1]"),
                 write(1, visit_date="2026-12-28"), AIMessage("[1]"))
        self.assertEqual(self.send("1월 1일에 갈래")["visit"], FRIDAY)
        result = self.send("아니 오늘 갈래")
        self.assertIsNone(result["visit"])
        self.assertEqual(result["places"][0]["status"], "영업 중")

    def test_달력은_AI를_부르지_않고_영업시간만_계산한다(self):
        self.use(search(), write(1, 2), AIMessage("[1] [2]"), AIMessage("[1]"))
        self.send()
        hours = agent.hours_on(self.thread, SATURDAY)
        self.assertEqual([(hours[f"fake-place-{no}"]["hours"], hours[f"fake-place-{no}"]["closed"]) for no in (1, 2)], [
            ("1월 2일(토) 휴무", True), ("1월 2일(토) 확인 필요 (평소 휴무)", False),
        ])
        self.assertEqual(agent.hours_on(self.thread, "2026-12-20")["fake-place-1"]["status"], "영업 중")
        self.assertEqual(len(self.llm.received), 3)
        self.assertIsNone(agent.hours_on("모르는 대화", FRIDAY))
        # 확인만 한 날은 AI에게 전하지 않는다
        self.send("알겠어")
        self.assertIn("가는 날: 오늘", self.heard())

    def test_AI가_지난_날로_물으면_거절한다(self):
        self.use(search(), call("ask_group", visit_date="2026-12-20"), AIMessage("끝"))
        self.send()
        self.assertIn("거절: 2026-12-20은 지난 날짜다", self.heard())

    def test_서버로_날짜를_주고받는다(self):
        self.replace("llm_with_tools", DemoLLM())
        # 다른 테스트가 쓴 검색까지 세어 하루 한도에 걸리지 않게 한다
        patcher = patch("main.USAGE", DailyUsage())
        patcher.start()
        self.addCleanup(patcher.stop)
        client = TestClient(app)
        body = {"thread_id": self.thread, "message": "먹고 싶어", "pin": PIN, "radius": 500}
        self.assertIsNone(client.post("/chat", json=body).json()["visit"])

        def ask(**body):
            return client.post("/hours", json=body)

        self.assertEqual(ask(thread_id=self.thread, day=FRIDAY).json()["fake-place-1"]["hours"], "1월 1일(금) 휴무")
        self.assertEqual(ask(thread_id=self.thread).json()["fake-place-1"]["status"], "영업 중")
        self.assertEqual(ask(thread_id="없음").status_code, 404)
        self.assertEqual(ask(thread_id=self.thread, day="내일").status_code, 422)


if __name__ == "__main__":
    unittest.main()
