"""실행: venv\\Scripts\\python -m unittest discover tests -t ."""
import unittest
import uuid
from datetime import datetime
from unittest.mock import patch

from langchain_core.messages import AIMessage

import agent
from places import find_price
from tests.fake import CARDS, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}


def search():
    return call("search_restaurants", food="油そば", radius_m=500)


class PriceTest(unittest.TestCase):
    def test_가격_범위를_찾는다(self):
        for text in ["1,000~2,000엔입니다", "¥1,000-2,000", "￥1000～￥2000", "1000円〜2000円"]:
            with self.subTest(text):
                self.assertEqual(find_price(text), "1,000~2,000엔")

    def test_범위가_아니면_금액으로_쓰지_않는다(self):
        for text in ["토핑은 100엔", "영업시간 11:00~22:00", "4.5★ (1,200)", ""]:
            with self.subTest(text):
                self.assertIsNone(find_price(text))


class KindTest(unittest.TestCase):
    def test_가게_종류의_경계값(self):
        cases = [
            (4.0, 300, "검증된 인기 가게"),
            (4.0, 299, "숨은 가게 후보"),
            (4.0, 10, "숨은 가게 후보"),
            (4.9, 9, "리뷰가 아주 적음"),
            (3.9, 5000, None),
            (3.9, 5, None),
            (None, None, None),
        ]
        for rating, reviews, expected in cases:
            with self.subTest(rating=rating, reviews=reviews):
                self.assertEqual(agent.place_kind(rating, reviews), expected)


class ChatTest(unittest.TestCase):
    def setUp(self):
        self.thread = str(uuid.uuid4())
        google = patch.object(agent, "find_places", fake_places)
        google.start()
        self.addCleanup(google.stop)
        # 2026-12-28 월요일 오후 3시에 시험하는 것으로 고정한다
        now = datetime(2026, 12, 28, 15, 0, tzinfo=agent.JAPAN_TIME)
        clock = patch.object(agent, "japan_now", lambda: now)
        clock.start()
        self.addCleanup(clock.stop)

    def use(self, llm):
        ai = patch.object(agent, "llm_with_tools", llm)
        ai.start()
        self.addCleanup(ai.stop)
        return llm

    def send(self, message):
        return agent.chat(self.thread, message, PIN, 500)

    def test_질문할_때_카드가_함께_온다(self):
        self.use(ScriptedLLM(
            search(),
            call("write_cards", cards=CARDS),
            call("ask_user", question="가게A [1], 가게B [2], 가게C [3] 중 어디요?"),
        ))
        result = self.send("아부라소바 먹고 싶어")
        first, second, third = result["places"]

        self.assertIn("(1)", result["reply"])
        self.assertNotIn("[", result["reply"])
        # 코드가 채운 값
        self.assertEqual((first["rating"], first["reviews"]), (4.5, 1200))
        self.assertEqual(first["price"], "1,000~2,000엔")
        self.assertAlmostEqual(first["distance_m"], 267, delta=2)
        kinds = [p["kind"] for p in result["places"]]
        self.assertEqual(kinds, ["검증된 인기 가게", "숨은 가게 후보", "리뷰가 아주 적음"])
        self.assertEqual(first["hours"], "오전 11시~다음 날 오전 4시")
        self.assertEqual(first["status"], "영업 중")
        self.assertEqual(first["special_days"], [
            "12월 31일(목) 오전 11시~오후 3시", "1월 1일(금)~1월 3일(일) 휴무",
        ])
        self.assertEqual(second["status"], "쉬는 시간")
        # AI가 쓴 값
        self.assertEqual(second["cons"], ["현금만 받음"])
        # 없는 정보
        self.assertIsNone(third["price"])
        self.assertEqual((third["hours"], third["pros"]), ("정보 없음", []))
        self.assertIsNone(third["status"])

    def test_다른_날에_가면_그날의_영업시간을_보여준다(self):
        llm = self.use(ScriptedLLM(
            search(),
            call("write_cards", cards=CARDS[:1], visit_date="2027-01-01"),
            AIMessage("끝 [1]"),
        ))
        card = self.send("1월 1일에 아부라소바")["places"][0]
        self.assertEqual((card["hours"], card["status"]), ("1월 1일(금) 휴무", None))
        self.assertIn("1월 1일(금) 휴무", llm.received[2][-1].text)

    def test_지난_날짜로는_카드를_쓰지_않는다(self):
        llm = self.use(ScriptedLLM(
            search(),
            call("write_cards", cards=CARDS[:1], visit_date="2026-12-27"),
            AIMessage("끝"),
        ))
        self.send("아부라소바")
        self.assertIn("지난 날짜", llm.received[2][-1].text)

    def test_답하면_추천한_순서로_카드가_온다(self):
        self.use(ScriptedLLM(
            search(),
            call("write_cards", cards=CARDS),
            call("ask_user", question="가게A [1]과 가게B [2] 중 어디요?"),
            AIMessage("가게B [2]를 추천해요. 다른 후보는 가게A [1]이에요."),
        ))
        self.send("아부라소바 먹고 싶어")
        result = self.send("바로 들어가는 곳")
        self.assertEqual(
            [p["name"] for p in result["places"]],
            ["가짜 골목 소바", "가짜 아부라소바 본점"],
        )
        self.assertEqual(result["places"][0]["pros"], ["바로 입장할 수 있음"])

    def test_카드_없이_물으면_거절하고_카드를_쓰게_한다(self):
        # 메시지 ID가 같으면 LangGraph가 덮어쓰므로 매번 새로 만든다
        def ask():
            return call("ask_user", question="가게A [1]과 가게B [2] 중 어디요?")

        llm = self.use(ScriptedLLM(
            search(), ask(), call("write_cards", cards=CARDS[:2]), ask()
        ))
        result = self.send("아부라소바")
        self.assertIn("거절: [1, 2]번", llm.received[2][-1].text)
        self.assertEqual(len(result["places"]), 2)

    def test_검색에_없는_번호의_카드는_저장하지_않는다(self):
        llm = self.use(ScriptedLLM(
            search(), call("write_cards", cards=[CARDS[0], {"no": 99}]), AIMessage("끝 [1]")
        ))
        result = self.send("아부라소바")
        self.assertIn("거절", llm.received[2][-1].text)
        self.assertEqual(result["places"][0]["features"], [])

    def test_별점이_낮거나_먼_가게는_후보에서_뺀다(self):
        llm = self.use(ScriptedLLM(search(), AIMessage("끝")))
        self.send("아부라소바")
        found = llm.received[1][-1].text
        self.assertIn("인기 가게 1곳, 숨은 가게 2곳", found)
        self.assertIn("뺀 가게: 1곳", found)
        self.assertNotIn("별점낮은", found)
        self.assertNotIn("먼 소바", found)


if __name__ == "__main__":
    unittest.main()
