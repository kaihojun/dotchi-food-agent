"""평가 코드가 맞게 채점하는지 가짜 응답으로 확인한다."""
import unittest
from unittest.mock import patch

from langchain_core.messages import AIMessage, ToolMessage

import agent
from evals import run as evals
from evals.questions import CASES, Case
from tests.fake import DemoLLM, ScriptedLLM, call, fake_places


class EvalTest(unittest.TestCase):
    def play(self, case):
        with patch.object(agent, "find_places", fake_places), \
             patch.object(agent, "llm_with_tools", DemoLLM()):
            return evals.play(case)

    def test_질문은_20개이고_번호가_겹치지_않는다(self):
        self.assertEqual([case.id for case in CASES], list(range(1, 21)))

    def test_버튼과_취향을_답해_추천까지_간다(self):
        run = self.play(Case(1, "취향", "아부라소바", "매운 게 좋아", group="숨은"))
        self.assertEqual([t["user"] for t in run["turns"]], ["아부라소바", "리뷰 적은 숨은 가게", "매운 게 좋아"])
        self.assertEqual(evals.check_shape(run), [])

    def test_고른_가게로_끝나지_않으면_알아챈다(self):
        run = self.play(Case(1, "선택", "아부라소바", end="선택", group="숨은"))
        problems = evals.check_shape(run)  # 가짜 AI는 번호로 골라도 추천을 한다
        self.assertIn("고른 가게와 다른 가게가 나옴", problems)
        self.assertIn("선택으로 끝나야 하는데 추천", problems)

    def test_핀이_말한_지역에_없으면_알아챈다(self):
        far = {"lat": 34.6, "lng": 135.5}
        run = self.play(Case(1, "지역", "아부라소바", "매운 게 좋아", area=far))
        self.assertIn("핀이 말한 지역에 없음", evals.check_shape(run))

    def test_요금과_구글_횟수를_센다(self):
        tokens = {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "total_tokens": 2_000_000,
                  "input_token_details": {"cache_read": 500_000}}
        messages = [
            AIMessage("", usage_metadata=tokens),
            ToolMessage("검색 반경: 500m", name="search_restaurants", tool_call_id="1"),
            ToolMessage("거절: 메시지 하나에 검색은 3번까지다.", name="search_restaurants", tool_call_id="2"),
        ]
        result = evals.usage(messages)
        self.assertAlmostEqual(result["cost"], 0.05 + 0.005 + 0.5)
        self.assertEqual((result["ai_calls"], result["google_calls"]), (1, 1))

    def test_구글_한도에_걸리면_실패로_세지_않는다(self):
        for error, expected in [("구글 검색 실패 429: ...", None), ("다른 오류", False)]:
            with self.subTest(error), patch.object(evals, "play", return_value={"error": error}):
                case = CASES[0]
                with patch.object(evals, "check_shape", return_value=["오류"]):
                    self.assertIs(evals.evaluate(case)["scores"]["shape"], expected)

    def test_검색이_한도에_걸린_대화는_채점하지_않는다(self):
        def limited(*args):
            raise RuntimeError("구글 검색 실패 429: 한도")

        with patch.object(agent, "find_places", limited), self.assertLogs(level="ERROR"), \
             patch.object(agent, "llm_with_tools", ScriptedLLM(
                 call("search_restaurants", food="油そば", radius_m=500), AIMessage("잠시 후 다시 말해 주세요."))), \
             patch.object(evals, "judge") as judge:
            run = evals.evaluate(CASES[0])
        judge.assert_not_called()
        self.assertFalse(run["measured"])
        self.assertIsNone(run["scores"]["shape"])

    def test_보고서에_가게_이름을_넣지_않는다(self):
        run = self.play(Case(1, "취향", "아부라소바", "매운 게 좋아"))
        run.update(problems=[], measured=True, verdict=None, judge_cost=0,
                   scores={"shape": True, "asked": None, "grounded": None, "natural": None})
        report = evals.make_report([run])
        self.assertIn("| 1 | 취향 | 아부라소바 | O | - | - | - |", report)
        self.assertNotIn("가짜", report)
