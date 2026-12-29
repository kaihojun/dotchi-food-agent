"""구글이나 도구가 실패해도 같은 대화를 이어갈 수 있는지 확인한다."""
import unittest
import uuid
from unittest.mock import patch

from langchain_core.messages import AIMessage

import agent
from tests.fake import CARDS, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}
SORRY = "지금은 찾지 못했어요. 잠시 후 다시 말해 주세요."


def search(**args):
    return call("search_restaurants", **{"food": "油そば", "radius_m": 500, **args})


class FailureTest(unittest.TestCase):
    def setUp(self):
        self.thread = str(uuid.uuid4())
        self.google_calls = 0
        self.broken = True
        for name in ("find_places", "find_location"):
            self.patch(name, self.google)

    def patch(self, name, value):
        patcher = patch.object(agent, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def google(self, *args):
        self.google_calls += 1
        if self.broken:
            raise RuntimeError("구글 검색 실패 500: 비밀 내용")
        return fake_places()

    def use(self, *responses):
        self.llm = ScriptedLLM(*responses)
        self.patch("llm_with_tools", self.llm)

    def send(self, message):
        return agent.chat(self.thread, message, PIN, 500)

    def assert_all_answered(self):
        """AI가 받은 모든 기록에서 도구를 부른 말마다 결과가 있어야 한다. 없으면 Claude가 거부한다."""
        for messages in self.llm.received:
            called = [c["id"] for m in messages if m.type == "ai" for c in m.tool_calls]
            answered = [m.tool_call_id for m in messages if m.type == "tool"]
            self.assertEqual(called, answered)

    def test_검색이_실패해도_같은_대화에서_다시_찾는다(self):
        self.use(search(), AIMessage(SORRY), search(), AIMessage("이제 찾았어요."))
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.send("아부라소바")["reply"], SORRY)
        self.broken = False
        self.assertEqual(self.send("다시 찾아줘")["reply"], "이제 찾았어요.")
        self.assertIn("새 후보", self.llm.received[-1][-1].text)
        self.assert_all_answered()

    def test_위치_찾기가_실패하면_핀을_그대로_둔다(self):
        self.use(call("move_pin", place="渋谷駅", label="시부야역"), AIMessage(SORRY), AIMessage("네"))
        with self.assertLogs(level="ERROR"):
            self.assertIsNone(self.send("시부야")["moved"])
        self.send("알겠어")
        self.assert_all_answered()

    def test_실패한_검색도_횟수에_센다(self):
        self.use(search(), search(), search(), search(), AIMessage(SORRY))
        with self.assertLogs(level="ERROR"):
            self.send("아부라소바")
        self.assertEqual(self.google_calls, agent.MAX_SEARCHES)
        self.assertIn("거절", self.llm.received[-1][-1].text)

    def test_실패한_이유는_AI에게_보내지_않는다(self):
        self.use(search(), AIMessage(SORRY))
        with self.assertLogs(level="ERROR"):
            self.send("아부라소바")
        self.assertNotIn("비밀 내용", self.llm.received[-1][-1].text)

    def test_다른_도구가_실패해도_대화를_이어간다(self):
        self.broken = False
        self.use(search(), call("write_cards", cards=CARDS, question="어느 쪽이 끌리세요?"),
                 AIMessage(SORRY), AIMessage("네"))
        with patch.object(agent, "clean_lines", side_effect=ValueError("고장")), self.assertLogs(level="ERROR"):
            self.assertEqual(self.send("아부라소바")["reply"], SORRY)
        self.send("알겠어")
        self.assert_all_answered()

    def test_값을_잘못_넣으면_무엇이_틀렸는지_알려준다(self):
        self.use(search(radius_m="가까이"), AIMessage("끝"))
        self.send("아부라소바")
        self.assertIn("radius_m", self.llm.received[-1][-1].text)
        self.assertEqual(self.google_calls, 0)


if __name__ == "__main__":
    unittest.main()
