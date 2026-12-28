"""돗치 1: 인기 가게와 숨은 가게 중 고르기."""
import unittest
import uuid
from datetime import datetime
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

import agent
from main import app
from tests.fake import CARDS, DemoLLM, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}


def search():
    return call("search_restaurants", food="油そば", radius_m=500)


class GroupTest(unittest.TestCase):
    """가짜 데이터: 1번 인기(영업 중), 2번 숨은(쉬는 시간), 3번 숨은(영업시간 모름)"""

    def setUp(self):
        self.thread = str(uuid.uuid4())
        now = datetime(2026, 12, 28, 15, 0, tzinfo=agent.JAPAN_TIME)
        self.replace("find_places", fake_places)
        self.replace("japan_now", lambda: now)

    def replace(self, name, value):
        patcher = patch.object(agent, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def use(self, *responses):
        return self.replace("llm_with_tools", ScriptedLLM(*responses))

    def send(self, message="먹고 싶어", choice=None, pin=PIN, radius=500):
        return agent.chat(self.thread, message, pin, radius, choice)

    def test_가게를_보여주지_않고_개수로_묻는다(self):
        self.use(search(), call("ask_group"))
        result = self.send()
        self.assertEqual(result["places"], [])
        self.assertIn("인기 가게 1곳, 리뷰 적은 숨은 가게 2곳", result["reply"])
        choices = result["choices"]
        self.assertEqual([g["count"] for g in choices["groups"]], [1, 2])
        self.assertEqual([g["open_count"] for g in choices["groups"]], [1, 0])
        self.assertEqual(choices["open_label"], "지금 영업 중인 곳만")
        self.assertNotIn("open_only", choices)  # 칸을 켜는 것은 사용자만 한다

    def test_방문_시점에_따라_선택_칸이_바뀐다(self):
        # 1월 1일은 1번이 쉬고 2번은 확인이 필요하다. 12월 29일은 둘 다 연다
        for visit, label, counts in [("2027-01-01", "1월 1일(금)에 여는 곳만", [0, 0]),
                                     ("2026-12-29", "12월 29일(화)에 여는 곳만", [1, 1])]:
            with self.subTest(visit):
                self.thread = str(uuid.uuid4())
                self.use(search(), call("ask_group", visit_date=visit))
                result = self.send()
                self.assertEqual(result["visit"], visit)
                self.assertEqual(result["choices"]["open_label"], label)
                self.assertEqual([g["open_count"] for g in result["choices"]["groups"]], counts)

    def test_고른_그룹의_카드만_쓸_수_있다(self):
        llm = self.use(
            search(), call("ask_group"),
            call("write_cards", cards=CARDS[:2]),  # 고르지 않은 1번이 섞였다
            call("write_cards", cards=CARDS[1:]),
            AIMessage("[2] [3]"),
        )
        self.send()
        result = self.send("숨은 가게", {"group": "숨은", "open_only": False})
        self.assertIn("비교할 수 있는 후보: [2, 3]", llm.received[2][-1].text)
        self.assertIn("거절: [1]번은 사용자가 고르지 않았다", llm.received[3][-1].text)
        self.assertEqual(len(result["places"]), 2)
        self.assertIsNone(result["choices"])

    def test_다음_메시지에서는_다른_그룹도_볼_수_있다(self):
        llm = self.use(
            search(), call("ask_group"), call("write_cards", cards=CARDS[1:]),
            AIMessage("[2]"), call("write_cards", cards=CARDS[:1]), AIMessage("[1]"),
        )
        self.send()
        self.send("숨은 가게", {"group": "숨은", "open_only": False})
        self.send("인기 가게도 보여줘")
        self.assertIn("카드 저장", llm.received[5][-1].text)

    def test_영업_중만_고르면_닫힌_가게가_빠진다(self):
        llm = self.use(search(), call("ask_group"), AIMessage("끝"))
        self.send()
        self.send("인기 가게", {"group": "인기", "open_only": True})
        self.assertIn("지금 영업 중인 곳만\n비교할 수 있는 후보: [1]", llm.received[2][-1].text)

    def test_네_곳_이하면_모두_보여준다(self):
        llm = self.use(
            search(), call("ask_group"),
            call("write_cards", cards=CARDS[1:]),  # 1번을 빠뜨렸다
            call("write_cards", cards=CARDS),
            AIMessage("[1] [2] [3]"),
        )
        self.send()
        result = self.send("둘 다 상관없어요", {"group": "전체", "open_only": False})
        self.assertIn("비교할 수 있는 후보: [1, 2, 3]\n빼지 말고 모두", llm.received[2][-1].text)
        self.assertIn("거절: [1]번이 빠졌다", llm.received[3][-1].text)
        self.assertIn("카드 저장", llm.received[4][-1].text)
        self.assertEqual(len(result["places"]), 3)

    def test_둘_다에서_영업_중만_고르면_남은_그룹만_쓴다(self):
        llm = self.use(
            search(), call("ask_group"), call("write_cards", cards=CARDS[:1]), AIMessage("[1]")
        )
        self.send()
        self.send("둘 다 상관없어요", {"group": "전체", "open_only": True})
        self.assertIn("비교할 수 있는 후보: [1]", llm.received[2][-1].text)
        self.assertNotIn("적어도 한 곳씩", llm.received[2][-1].text)
        self.assertIn("카드 저장", llm.received[3][-1].text)

    def test_글로_답하면_그대로_AI에게_전한다(self):
        llm = self.use(search(), call("ask_group"), AIMessage("끝"))
        self.send()
        self.send("둘 다 좋은데 줄 안 서는 곳")
        self.assertIn("글로 답했다: 둘 다 좋은데 줄 안 서는 곳", llm.received[2][-1].text)

    def test_버튼과_같은_말은_버튼으로_다룬다(self):
        choices = {"groups": []}
        cases = [
            ("인기 가게로 보여줘", "인기"), ("유명한 곳이 좋아요", "인기"), ("숨은 가게!", "숨은"),
            ("둘 다 상관없어", "전체"), ("둘 다 보여줘", "전체"), ("아무거나 좋아요", "전체"),
            ("인기 가게 말고 숨은 가게", None), ("인기 가게는 몇 시까지 해?", None),
            ("인기 있는 카페로 찾아줘", None), ("예약되는 숨은 가게", None), ("좋아", None),
        ]
        for message, group in cases:
            with self.subTest(message):
                choice = agent.read_button(message, choices)
                self.assertEqual(choice and choice["group"], group)

    def test_핀을_옮긴_뒤의_버튼은_글로_다룬다(self):
        llm = self.use(search(), call("ask_group"), AIMessage("끝"))
        self.send()
        moved = {"lat": 35.0, "lng": 135.0}
        self.send("숨은 가게", {"group": "숨은", "open_only": False}, pin=moved)
        self.assertIn("글로 답했다: 숨은 가게", llm.received[2][-1].text)

    def test_한_그룹이_비면_묻지_않는다(self):
        self.replace("find_places", lambda *args: fake_places(*args)[:1])
        llm = self.use(search(), call("ask_group"), AIMessage("끝"))
        result = self.send()
        self.assertIn("거절: 숨은 가게가 없어", llm.received[2][-1].text)
        self.assertIsNone(result["choices"])

    def test_마지막에_찾은_음식의_가게만_센다(self):
        self.replace(
            "find_places", lambda food, *args: fake_places() if food == "油そば" else []
        )
        llm = self.use(
            search(), AIMessage("끝"),
            call("search_restaurants", food="寿司", radius_m=500), call("ask_group"),
            AIMessage("없어요"),
        )
        self.send()
        self.send("초밥은?")
        self.assertIn("거절", llm.received[4][-1].text)

    def test_반경_밖과_비슷한_음식을_알린다(self):
        self.use(
            search(),
            call("search_restaurants", food="まぜそば", radius_m=500, similar_to="油そば"),
            call("ask_group"),
        )
        self.replace("find_places", lambda food, *args: (
            fake_places()[:2] if food == "油そば" else fake_places()
        ))
        reply = self.send(radius=300)["reply"]
        self.assertIn("고른 반경 밖의 가게 1곳", reply)
        self.assertIn("비슷한 음식(まぜそば)", reply)

    def test_서버로_전체_흐름을_지난다(self):
        self.replace("llm_with_tools", DemoLLM())
        client = TestClient(app)
        body = {"thread_id": self.thread, "message": "먹고 싶어", "pin": PIN, "radius": 500}

        first = client.post("/chat", json=body).json()
        self.assertEqual(len(first["choices"]["groups"]), 2)
        second = client.post("/chat", json={**body, "choice": {"group": "숨은"}}).json()
        self.assertEqual(len(second["places"]), 2)
        third = client.post("/chat", json={**body, "message": "바로 입장"}).json()
        self.assertIn("추천", third["reply"])

        wrong = client.post("/chat", json={**body, "choice": {"group": "아무거나"}})
        self.assertEqual(wrong.status_code, 422)


if __name__ == "__main__":
    unittest.main()
