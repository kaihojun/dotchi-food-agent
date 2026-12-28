"""AI가 쓴 카드 글을 코드가 가게 설명과 견주어 거르는지 확인한다."""
import unittest
import uuid
from datetime import datetime
from unittest.mock import patch

from langchain_core.messages import AIMessage

import agent
from words import menu_words, translate
from tests.fake import CARDS, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}
TEXT = "멸치 육수가 쌉싸름한 라멘 가게입니다. 저녁에는 줄이 길고 예약은 받지 않습니다."


class LineTest(unittest.TestCase):
    def test_설명에_없는_낱말이나_깨진_글자가_있으면_뺀다(self):
        cases = [
            ("쌉싸름한 멸치 육수", True),
            ("예약 불가", True),
            ("저녁에 줄이 김", True),
            ("멸치로 맛을 낸 육수", True),
            ("저녁 줄이 쌌쓤한 멸치 육수", False),
            ("진한 멸치 육수", False),
            ("미슐랭 선정 가게", False),
        ]
        for line, expected in cases:
            with self.subTest(line):
                self.assertEqual(agent.is_grounded(line, TEXT), expected)


class WordTest(unittest.TestCase):
    def test_설명에_나온_낱말의_뜻만_준다(self):
        self.assertEqual(menu_words("縞ホッケ와 牡蠣"), {"縞ホッケ": "임연수어", "牡蠣": "굴"})

    def test_아는_낱말로만_된_메뉴는_코드가_옮긴다(self):
        cases = [("抹茶パフェ", "말차 파르페"), ("金目鯛の煮付け", "금눈돔 조림"), ("だし巻き玉子", "일본식 달걀말이"),
                 ("縞ホッケの開き", "임연수어 반건조 구이"), ("のどぐろ煮干し", "말린 눈볼대"),
                 ("ロースかつ定食", "등심 카츠 정식"), ("特製ラーメン", None), ("TKG", None)]
        for name, korean in cases:
            with self.subTest(name):
                self.assertEqual(translate(name), korean)

    def test_깨진_번역은_보여주지_않는다(self):
        menus = [{"name": "濃厚そば", "korean": "쌌쓤한 소바"}]
        self.assertEqual(agent.pick_menus(menus, "濃厚そば"), ["濃厚そば"])

    def test_대기_정보를_따로_뽑아_준다(self):
        base = {**fake_places()[0], "no": 1, "food": "a", "topic": "a", "group": "인기", "distance_m": 1}
        self.assertIn("줄이 깁니다", agent.for_ai(base, 500)["대기·혼잡"][0])
        self.assertEqual(agent.for_ai({**base, "description": "맛있다."}, 500)["대기·혼잡"], "정보 없음")


class CardTest(unittest.TestCase):
    def chat(self, *responses, message="아부라소바"):
        self.llm = ScriptedLLM(call("search_restaurants", food="油そば", radius_m=500), *responses)
        now = datetime(2026, 12, 28, 15, 0, tzinfo=agent.JAPAN_TIME)
        with patch.object(agent, "find_places", fake_places), \
             patch.object(agent, "llm_with_tools", self.llm), \
             patch.object(agent, "japan_now", lambda: now):
            return agent.chat(str(uuid.uuid4()), message, PIN, 500)

    def test_찾던_음식을_팔지_않는_가게는_뺀다(self):
        cards = [{**CARDS[0], "fits_food": False}, CARDS[1], CARDS[2]]
        result = self.chat(call("write_cards", cards=cards, question="어느 쪽이 끌리세요?"))
        self.assertEqual([p["name"] for p in result["places"]], ["가짜 골목 소바", "가짜 새내기 멘"])

    def test_모두_다른_음식이면_알리게_한다(self):
        cards = [{**CARDS[0], "fits_food": False}]
        self.chat(call("write_cards", cards=cards), AIMessage("끝 [1]"))
        self.assertIn("모두 찾던 음식을 팔지 않는다", self.llm.received[-1][-1].text)

    def test_한_곳만_남으면_비교_질문을_하지_않는다(self):
        cards = [CARDS[0], {**CARDS[1], "fits_food": False}]
        result = self.chat(call("write_cards", cards=cards, question="어느 쪽?"), AIMessage("추천: 가 [1]"))
        self.assertNotIn("어느 쪽?", result["reply"])

    def test_근거_없는_차이는_카드에_남은_줄로_바꾼다(self):
        cards = [{**CARDS[0], "point": "미슐랭 선정"}, CARDS[1]]
        reply = self.chat(call("write_cards", cards=cards, question="어느 쪽?"))["reply"]
        self.assertNotIn("미슐랭", reply)
        self.assertIn("(1) 진한 간장 양념의 아부라소바 전문점", reply)

    def test_거리를_비교한_이유는_뺀다(self):
        reply = self.chat(AIMessage("추천: 가 [1]\n- 가장 가까워요\n- 토핑이 많아요"))["reply"]
        self.assertNotIn("가까워요", reply)
        self.assertIn("토핑이 많아요", reply)

    def test_연말연시_정보가_없으면_확인이_필요하다고_적는다(self):
        cards = [CARDS[0], CARDS[1]]
        result = self.chat(call("write_cards", cards=cards, visit_date="2027-01-01"), AIMessage("[1] [2]"))
        self.assertEqual([p["hours"] for p in result["places"]], [
            "1월 1일(금) 휴무",
            "1월 1일(금) 확인 필요 (평소 오전 11시 30분~오후 2시, 오후 5시~오후 9시)",
        ])
