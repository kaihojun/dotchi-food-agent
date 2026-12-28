"""AI가 빈 답을 보내거나 대기 정보를 빠뜨렸을 때 코드가 채우는지 본다."""
import unittest
import uuid
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage

import agent
from tests.fake import CARDS, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}
EMPTY = AIMessage("", response_metadata={"stop_reason": "end_turn"})
SEARCH = call("search_restaurants", food="油そば", radius_m=500)
FIRST = "추천: 가짜 아부라소바 본점 [1]"


class SafetyTest(unittest.TestCase):
    def setUp(self):
        self.thread = str(uuid.uuid4())
        self.find = Mock(side_effect=fake_places)
        self.patch("find_places", self.find)

    def patch(self, name, value):
        patcher = patch.object(agent, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def use(self, *responses):
        self.llm = ScriptedLLM(*responses)
        self.patch("llm_with_tools", self.llm)

    def send(self, message):
        return agent.chat(self.thread, message, PIN, 500)["reply"]


class EmptyTest(SafetyTest):
    def test_빈_답이면_같은_내용으로_한_번_더_묻는다(self):
        self.use(SEARCH, EMPTY, AIMessage("찾았어요."))
        with self.assertLogs(level="WARNING") as logs:
            self.assertIn("찾았어요.", self.send("아부라소바"))
        self.assertIn("end_turn", logs.output[0])
        self.assertEqual(self.llm.received[1], self.llm.received[2])
        self.find.assert_called_once()  # 구글은 다시 부르지 않는다

    def test_두_번_비면_멈추고_다음_말은_이어진다(self):
        self.use(EMPTY, EMPTY, AIMessage("안녕하세요!"))
        with self.assertLogs(level="WARNING"), self.assertRaises(RuntimeError):
            self.send("안녕")
        self.assertEqual(self.send("안녕"), "안녕하세요!")
        self.assertFalse([m for m in self.llm.received[-1] if m.type == "ai"])  # 빈 답이 남지 않는다


class TimeTest(SafetyTest):
    def test_단계별_시간을_남기고_대화는_남기지_않는다(self):
        self.use(SEARCH, AIMessage("비밀 답변"))
        with patch.object(agent.TIMES, "disabled", False), self.assertLogs(agent.TIMES) as logs:
            self.send("비밀 질문")
        text = "\n".join(logs.output)
        self.assertRegex(text, r"AI \d+\.\d초 · search_restaurants")
        self.assertRegex(text, r"구글 검색 500m \d+\.\d초")
        self.assertNotIn("비밀", text)


class CrowdTest(SafetyTest):
    def recommend(self, message, reply, *numbers):
        self.use(SEARCH, call("write_cards", cards=[CARDS[no - 1] for no in numbers or (1, 2)]), AIMessage(reply))
        return self.send(message).split("\n")

    def test_빠진_대기_정보를_추천한_가게에_붙인다(self):
        lines = self.recommend(
            "줄 안 서는 아부라소바",
            f"안 기다리는 게 중요하시군요!\n{FIRST}\n- 토핑 종류가 많아요\n\n다른 후보: 가짜 골목 소바 [2]\n- 현금만 받아요",
        )
        start = lines.index("추천: 가짜 아부라소바 본점 (1)")
        self.assertEqual(lines[start + 1:start + 3], ["- 토핑 종류가 많아요", "- 대기·혼잡: 저녁에는 줄이 김"])
        self.assertEqual(sum("대기·혼잡" in line for line in lines), 1)

    def test_카드에_없으면_가게_설명에서_찾는다(self):
        card = {"features": [], "pros": [], "cons": []}
        place = {"description": "**가게** (4.5★ · 주소) 은(는) 점심에 붐빕니다. 줄이 깁니다."}
        self.assertEqual(
            agent.add_crowd(FIRST, place, card).split("\n")[1], "- 대기·혼잡: 점심에 붐빕니다")

    def test_정보가_없으면_확인할_수_없다고_한다(self):
        note = "- 대기 정보는 확인할 수 없어요"
        reply = "추천: 가짜 새내기 멘 [3]\n- 매운맛을 골라요"
        card = {"features": [], "pros": [], "cons": []}
        place = {"description": "매운맛을 고를 수 있는 가게입니다."}
        self.assertEqual(agent.add_crowd(reply, place, card), f"{reply}\n{note}")
        told = f"대기 정보는 확인할 수 없어요.\n{reply}"
        self.assertEqual(agent.add_crowd(told, place, card), told)

    def test_AI가_이미_말했거나_묻지_않았으면_붙이지_않는다(self):
        for message, reason in [("줄 안 서는 아부라소바", "저녁에는 줄이 길어요"), ("아부라소바", "토핑 종류가 많아요")]:
            with self.subTest(message):
                self.thread = str(uuid.uuid4())
                self.assertNotIn("대기·혼잡", "".join(self.recommend(message, f"{FIRST}\n- {reason}")))

    def test_대기를_묻는_말을_알아듣는다(self):
        for text in ["줄 안 서는 곳", "줄이 없는 곳", "안 기다리는 데", "웨이팅 싫어", "사람 많은 건 싫어", "안 붐비는 곳"]:
            self.assertTrue(agent.ASKS_CROWD.search(text), text)
        for text in ["반경을 줄이고 찾아줘", "한 줄로 알려줘", "양 줄여도 돼?", "진한 국물"]:
            self.assertFalse(agent.ASKS_CROWD.search(text), text)


if __name__ == "__main__":
    unittest.main()
