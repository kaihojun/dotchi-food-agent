"""돗치 2: 가게가 5곳 이상이면 특징으로 좁히고, 나머지 선택지도 볼 수 있다."""
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

import agent
from main import app
from tests.fake import DemoLLM, ScriptedLLM, call, many_places

PIN = {"lat": 35.6896, "lng": 139.7006}
TUNA = {"label": "참치", "numbers": [1, 2]}
BELT = {"label": "회전 스시", "numbers": [3, 4]}


def cards(*numbers, bad=()):
    return call("write_cards", question="어느 쪽이 끌리세요?", cards=[
        {"no": no, "fits_food": no not in bad, "point": "스시집"} for no in numbers
    ])


def narrow(*options, question="어떤 스시가 끌리세요?"):
    return call("ask_narrow", question=question, options=list(options))


class NarrowTest(unittest.TestCase):
    """가짜 데이터: 1~5번 인기, 6~7번 숨은"""

    def setUp(self):
        self.thread = str(uuid.uuid4())
        self.replace("find_places", many_places)

    def replace(self, name, value):
        patcher = patch.object(agent, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def start(self, *responses, group="인기"):
        """첫 질문의 버튼까지 누른다."""
        self.llm = self.replace("llm_with_tools", ScriptedLLM(
            call("search_restaurants", food="寿司", radius_m=500), call("ask_group"), *responses,
        ))
        self.send("초밥")
        return self.send("버튼", {"group": group, "open_only": False})

    def send(self, message, choice=None, pin=PIN):
        return agent.chat(self.thread, message, pin, 500, choice)

    def heard(self, index=-1):
        return self.llm.received[index][-1].text

    def test_특징으로_나눈_선택지를_묻고_빠진_가게는_따로_묶는다(self):
        result = self.start(narrow(TUNA, BELT))
        self.assertIn("ask_narrow로 좁히는 질문을 해라", self.heard())
        self.assertEqual(result["reply"], "후보가 5곳이나 있어요!\n어떤 스시가 끌리세요?")
        self.assertEqual(result["places"], [])
        self.assertFalse(result["choices"]["more"])
        self.assertEqual(
            [(o["label"], o["count"]) for o in result["choices"]["options"]],
            [("참치", 2), ("회전 스시", 2), ("그 밖의 가게", 1)],
        )

    def test_근거_없는_가게는_선택지에서_뺀다(self):
        result = self.start(narrow({"label": "참치", "numbers": [1, 2, 3]}, BELT))
        self.assertEqual([o["count"] for o in result["choices"]["options"]], [2, 2, 1])

    def test_고른_선택지의_카드를_보여주고_나머지를_권한다(self):
        self.start(narrow(TUNA, BELT), cards(1, 2))
        result = self.send("참치", {"option": 1})
        self.assertEqual([p["number"] for p in result["places"]], [1, 2])
        self.assertFalse(result["added"])
        self.assertTrue(result["reply"].startswith("참치 2곳이에요.\n(1) "))
        self.assertTrue(result["reply"].endswith("마음에 드는 곳이 있으세요? 다른 선택지도 볼 수 있어요."))
        self.assertEqual([o["id"] for o in result["choices"]["options"]], [2, 3])

    def test_나머지를_보면_번호가_이어지고_본_것은_빠진다(self):
        self.start(narrow(TUNA, BELT), cards(1, 2), cards(4), cards(3, 4), cards(5),
                   AIMessage("추천: 가짜 스시 미츠 [3]\n다른 후보: 가짜 스시 하나 [1]"))
        self.send("참치", {"option": 1})
        second = self.send("회전 스시", {"option": 2})
        self.assertIn("거절: [3]번이 빠졌다", self.heard())
        self.assertTrue(second["added"])
        self.assertEqual([(p["name"], p["number"]) for p in second["places"]],
                         [("가짜 스시 미츠", 3), ("가짜 스시 요츠", 4)])
        third = self.send("그 밖의 가게", {"option": 3})
        self.assertEqual([p["number"] for p in third["places"]], [5])
        self.assertEqual(third["choices"], {"options": [], "more": True})
        self.assertTrue(third["reply"].endswith("마음에 드는 곳이 있으세요?"))
        # 본 가게 전체에서 고르고, 번호도 그대로다
        last = self.send("이 중에서 골라 주세요")
        self.assertIn("1번 = 가짜 스시 하나 [1], 2번 = 가짜 스시 후타 [2], 3번", self.heard())
        self.assertEqual([p["number"] for p in last["places"]], [3, 1])
        self.assertFalse(last["added"])

    def test_카드를_본_뒤_번호로_바로_고를_수_있다(self):
        self.start(narrow(TUNA, BELT), cards(1, 2), AIMessage("선택: 가짜 스시 후타 [2]"))
        self.send("참치", {"option": 1})
        result = self.send("2번으로 할게요")
        self.assertIn("2번(가짜 스시 후타 [2])으로 할게요", self.heard())
        self.assertIsNone(result["choices"])

    def test_상관없으면_AI가_고르고_몇_곳을_골랐는지_알린다(self):
        self.start(narrow({"label": "참치", "numbers": [1, 2, 6]}, BELT),
                   cards(1, 3), cards(1, 3, 7), group="전체")
        result = self.send("상관없어요", {"option": 0})
        self.assertIn("거절: 숨은 가게가 빠졌다", self.heard())
        self.assertIn("7곳 중 3곳을 골랐어요.", result["reply"])
        self.assertIsNone(result["choices"])

    def test_버튼과_같은_말은_버튼으로_다룬다(self):
        options = [{"id": 1, "label": "참치", "count": 2}, {"id": 2, "label": "회전 스시", "count": 2}]
        cases = [
            ("참치", 1, 1), ("참치가 좋아", 1, 1), ("회전스시도 보여줘", 2, 2), ("회전 스시 가게도 볼래요", 2, 2),
            ("아무거나 골라줘", 0, None), ("상관없어요", 0, None),
            ("참치 말고 회전 스시", None, None), ("참치 뱃살이 있는 곳", None, None), ("참치 돼?", None, None),
            ("초밥 말고 라멘", None, None), ("2번으로 할게요", None, None),
        ]
        for message, first, later in cases:
            for more, expected in [(False, first), (True, later)]:
                with self.subTest(message, more=more):
                    choice = agent.read_button(message, {"options": options, "more": more})
                    self.assertEqual(choice and choice["option"], expected)

    def test_글로_골라도_버튼과_같은_흐름이다(self):
        self.start(narrow(TUNA, BELT), cards(1, 2), cards(3, 4))
        first = self.send("참치가 좋아")
        self.assertEqual([o["id"] for o in first["choices"]["options"]], [2, 3])
        second = self.send("회전 스시도 보여줘")
        self.assertEqual([p["number"] for p in second["places"]], [3, 4])

    def test_AI가_글을_읽을_때도_선택지를_알려준다(self):
        self.start(narrow(TUNA, BELT), cards(1, 2), cards(3, 4))
        first = self.send("기름진 생선이 당기네")
        self.assertIn("선택지: 참치 [1, 2] / 회전 스시 [3, 4] / 그 밖의 가게 [5]", self.heard())
        self.assertEqual([o["id"] for o in first["choices"]["options"]], [2, 3])
        second = self.send("빙글빙글 도는 데도 궁금하네")
        self.assertIn("아직 안 본 선택지: 회전 스시 [3, 4] / 그 밖의 가게 [5]", self.heard())
        self.assertEqual([p["number"] for p in second["places"]], [3, 4])

    def test_다른_것을_물어도_나머지_버튼이_남는다(self):
        self.start(narrow(TUNA, BELT), cards(1, 2), AIMessage("가짜 스시 하나 [1]의 예약 정보는 없어요."),
                   cards(3, 4), AIMessage("추천: 가짜 스시 미츠 [3]"))
        self.send("참치", {"option": 1})
        answer = self.send("1번 예약 돼?")
        self.assertEqual([o["id"] for o in answer["choices"]["options"]], [2, 3])
        second = self.send("회전 스시", {"option": 2})
        self.assertTrue(second["added"])
        self.assertEqual([p["number"] for p in second["places"]], [3, 4])
        # 추천한 뒤에는 나머지를 권하지 않는다
        self.assertIsNone(self.send("이 중에서 골라 주세요")["choices"])

    def test_뜻이_다른_글이나_옛_버튼은_AI가_읽는다(self):
        moved = {"lat": 35.0, "lng": 135.0}
        for choice, pin in [(None, PIN), ({"option": 1}, moved), ({"option": 9}, PIN),
                            ({"group": "인기", "open_only": False}, PIN)]:
            with self.subTest(choice=choice, pin=pin):
                self.thread = str(uuid.uuid4())
                self.start(narrow(TUNA, BELT), AIMessage("끝"))
                self.send("기름진 게 좋아", choice, pin)
                self.assertIn("글로 답했다: 기름진 게 좋아", self.heard())

    def test_나누지_못하면_다시_묻지_않고_AI가_고른다(self):
        quiet = {"label": "조용한 분위기", "numbers": [1, 2]}  # 설명에 없는 말이다
        # 근거 있는 선택지가 하나라도 있고 나머지가 4곳 이하면 물을 수 있다
        result = self.start(narrow(quiet, BELT))
        self.assertEqual([o["label"] for o in result["choices"]["options"]], ["회전 스시", "그 밖의 가게"])
        self.thread = str(uuid.uuid4())
        with self.assertLogs(level="WARNING"):
            self.start(narrow(quiet), narrow(quiet), cards(1, 3))
        self.assertIn("한 번만 다시 나눠라", self.heard(-2))
        self.assertIn("다시 묻지 말고", self.heard())
        self.assertIn("5곳 중 2곳을 골랐어요.", agent.current_reply(
            agent.graph.get_state({"configurable": {"thread_id": self.thread}}))[0])

    def only_popular(self, first, *responses):
        """숨은 가게가 없어서 첫 질문을 건너뛰는 경우"""
        self.replace("find_places", lambda *args: many_places()[:5])
        self.llm = self.replace("llm_with_tools", ScriptedLLM(
            call("search_restaurants", food="寿司", radius_m=500), *responses,
        ))
        return self.send(first)

    def test_한_그룹뿐이어도_좁히는_질문을_건너뛰지_못한다(self):
        result = self.only_popular("초밥 먹고 싶어", cards(1, 3), narrow(TUNA, BELT), cards(1, 2))
        self.assertIn("다음 할 일: 후보가 5곳 이상이므로 ask_narrow로", self.heard(1))
        self.assertIn("거절: 좁히는 질문을 건너뛰었다", self.heard())
        self.assertTrue(result["reply"].startswith("이 근처에서는 리뷰 많은 인기 가게만 찾았어요.\n후보가 5곳"))
        self.assertEqual(len(self.send("참치", {"option": 1})["places"]), 2)

    def test_취향을_말했으면_바로_카드를_쓴다(self):
        write = cards(1, 2)
        write.tool_calls[0]["args"]["taste"] = "기름진 참치"
        result = self.only_popular("기름진 참치 초밥 먹고 싶어", write)
        self.assertIn("5곳 중 2곳을 골랐어요.", result["reply"])

    def test_음식을_찾는_말은_취향이_아니다(self):
        from langchain_core.messages import HumanMessage
        state = {"messages": [HumanMessage("유명한 초밥 먹고 싶어, 조용한 곳으로")], "last_search": {"topic": "寿司"}}
        for taste, expected in [("유명한 초밥 먹고 싶어", False), ("초밥", False), ("", False),
                                ("조용한 곳", True), ("진한 국물", False)]:
            with self.subTest(taste):
                self.assertEqual(agent.told_taste(taste, state), expected)

    def test_고르지_않은_가게나_없는_번호는_거절한다(self):
        self.start(narrow({"label": "참치", "numbers": [1, 6]}), narrow({"label": "참치", "numbers": [1, 99]}),
                   AIMessage("끝"))
        self.assertIn("거절: [6]번은 사용자가 고르지 않았다", self.heard(-2))
        self.assertIn("없는 번호 [99]", self.heard())

    def test_네_곳_이하면_좁히지_않는다(self):
        self.start(narrow({"label": "스시집", "numbers": [6, 7]}), AIMessage("끝"), group="숨은")
        self.assertIn("거절: 남은 후보가 2곳뿐", self.heard())

    def test_음식이_다른_가게를_빼면_알린다(self):
        self.start(narrow(TUNA, BELT), cards(1, 2, bad=[2]))
        result = self.send("참치", {"option": 1})
        self.assertTrue(result["reply"].startswith("참치 1곳이에요.\n1곳은 찾던 음식을 팔지 않아 뺐어요."))
        self.assertEqual(len(result["places"]), 1)

    def test_서버로_전체_흐름을_지난다(self):
        self.replace("llm_with_tools", DemoLLM())
        client = TestClient(app)

        def post(message, **choice):
            body = {"thread_id": self.thread, "message": message, "pin": PIN, "radius": 500}
            return client.post("/chat", json={**body, **({"choice": choice} if choice else {})})

        post("초밥 먹고 싶어")
        self.assertEqual(len(post("둘 다", group="전체").json()["choices"]["options"]), 3)
        self.assertEqual(len(post("참치", option=1).json()["places"]), 3)
        more = post("회전 스시", option=2).json()
        self.assertEqual([p["number"] for p in more["places"]], [4, 5])
        self.assertIn("추천: 가짜 스시 요츠 (5)", post("이 중에서 골라 주세요").json()["reply"])
        self.assertEqual(post("이상한 값", option=-1).status_code, 422)


if __name__ == "__main__":
    unittest.main()
