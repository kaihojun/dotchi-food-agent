"""사용자가 말하는 "3번"은 화면 번호다. AI가 쓰는 검색 결과의 no와 다를 수 있다."""
import unittest
import uuid
from unittest.mock import patch

from langchain_core.messages import AIMessage

import agent
from tests.fake import CARDS, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}


class NumberTest(unittest.TestCase):
    def setUp(self):
        self.thread = str(uuid.uuid4())
        patcher = patch.object(agent, "find_places", fake_places)
        patcher.start()
        self.addCleanup(patcher.stop)

    def use(self, *responses):
        # 화면에는 no 3이 1번, no 2가 2번으로 나온다
        self.llm = ScriptedLLM(
            call("search_restaurants", food="油そば", radius_m=500),
            call("write_cards", cards=[CARDS[2], CARDS[1]], question="어느 쪽이 끌리세요?"),
            *responses,
        )
        patcher = patch.object(agent, "llm_with_tools", self.llm)
        patcher.start()
        self.addCleanup(patcher.stop)
        return self.send("숨은 아부라소바")

    def send(self, message):
        return agent.chat(self.thread, message, PIN, 500)

    def heard(self):
        return self.llm.received[-1][-1].text

    def test_화면_번호가_어느_가게인지_AI에게_알려준다(self):
        first = self.use(AIMessage("선택: 가짜 골목 소바 [2]"))
        self.assertEqual([p["name"] for p in first["places"]], ["가짜 새내기 멘", "가짜 골목 소바"])
        self.send("2번 괜찮은 것 같아")
        self.assertIn("1번 = 가짜 새내기 멘 [3], 2번 = 가짜 골목 소바 [2]", self.heard())

    def test_이름_앞뒤에_번호를_두_번_적지_않는다(self):
        self.use(AIMessage("네. [2]번 가짜 골목 소바 [2]은 돼요."), AIMessage("[2]번은 [3]보다 가까워요."))
        self.assertIn("네. 가짜 골목 소바 (2)은 돼요.", self.send("2번 예약 돼?")["reply"])
        self.assertIn("(2)번은 (1)보다 가까워요.", self.send("거리는?")["reply"])

    def test_말한_번호_옆에_가게_이름을_적는다(self):
        names = ["가 [5]", "나 [2]"]
        cases = [
            ("2번은 예약 돼?", "2번(나 [2])은 예약 돼?"),
            ("첫 번째랑 2 번 중에", "첫 번째(가 [5])랑 2 번(나 [2]) 중에"),
            ("3번은?", "3번(화면에 없는 번호)은?"),
            ("2번 출구 근처", "2번 출구 근처"),
            ("두 번 갔어", "두 번 갔어"),
            ("12번", "12번(화면에 없는 번호)"),
        ]
        for message, expected in cases:
            with self.subTest(message):
                self.assertEqual(agent.name_numbers(message, names), expected)

    def test_같은_가게는_답변이_바뀌어도_같은_번호를_쓴다(self):
        self.use(AIMessage("가짜 골목 소바 [2]는 현금만 받아요."), AIMessage("네."), AIMessage("네."))
        result = self.send("2번은 카드 돼?")
        self.assertEqual(result["reply"], f"가짜 골목 소바 (2)는 현금만 받아요.\n{agent.ASK_MORE}")
        self.assertEqual([p["number"] for p in result["places"]], [2])
        for _ in range(2):  # 가게가 안 나온 답변 뒤에도 번호는 이어진다
            self.send("1번은?")
            self.assertIn("1번 = 가짜 새내기 멘 [3], 2번 = 가짜 골목 소바 [2]", self.heard())

    def test_처음_보는_가게가_섞이면_번호를_새로_붙인다(self):
        self.use(AIMessage("추천: 가짜 아부라소바 본점 [1]\n다른 후보: 가짜 골목 소바 [2]"), AIMessage("네."))
        result = self.send("유명한 곳은?")
        self.assertEqual([p["number"] for p in result["places"]], [1, 2])
        self.send("1번")
        self.assertIn("1번 = 가짜 아부라소바 본점 [1], 2번 = 가짜 골목 소바 [2]", self.heard())

    def test_지난_카드를_보며_말하면_그_카드의_번호로_안다(self):
        self.use(AIMessage("추천: 가짜 아부라소바 본점 [1]\n다른 후보: 가짜 골목 소바 [2]"),
                 AIMessage("선택: 가짜 새내기 멘 [3]"), AIMessage("네."))
        self.send("유명한 곳은?")
        viewing = ["fake-place-3", "fake-place-2"]  # 처음 나온 카드의 1번, 2번
        result = agent.chat(self.thread, "1번으로 할게요", PIN, 500, viewing=viewing)
        self.assertIn("1번(가짜 새내기 멘 [3])으로", self.heard())
        self.assertEqual([(p["name"], p["number"]) for p in result["places"]], [("가짜 새내기 멘", 1)])
        # 모르는 가게가 섞여 있으면 마지막 답변의 번호를 쓴다
        agent.chat(self.thread, "1번은?", PIN, 500, viewing=["모르는 가게"])
        self.assertIn("1번(가짜 새내기 멘 [3])은?", self.heard())

    def test_핀을_옮긴_뒤_고른_가게의_거리는_새_핀에서_잰다(self):
        first = self.use(AIMessage("선택: 가짜 골목 소바 [2]"))
        pin = {"lat": PIN["lat"] + 0.01, "lng": PIN["lng"]}  # 북쪽으로 약 1.1km
        result = agent.chat(self.thread, "2번으로 할래", pin, 500)
        self.assertFalse(first["places"][1]["outside_radius"])
        self.assertGreater(result["places"][0]["distance_m"], 1000)
        self.assertTrue(result["places"][0]["outside_radius"])
