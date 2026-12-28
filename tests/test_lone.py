"""고른 그룹에 가게가 하나뿐일 때의 추천과, 안 본 그룹을 이어서 보는 흐름."""
import unittest
import uuid
from unittest.mock import patch

from langchain_core.messages import AIMessage

import agent
from tests.fake import CARDS, ScriptedLLM, call, fake_places, many_places

PIN = {"lat": 35.6896, "lng": 139.7006}
FIRST = "가짜 아부라소바 본점"
BARE = AIMessage(f"{FIRST} [1]\n- 토핑 종류가 많아요\n- 줄이 길어요")  # "추천:"이 빠졌다


def write(*numbers, **args):
    return call("write_cards", cards=[CARDS[no - 1] for no in numbers], question="어느 쪽?", **args)


class LoneTest(unittest.TestCase):
    """가짜 데이터: 1번 인기, 2~3번 숨은"""

    def setUp(self):
        self.thread = str(uuid.uuid4())
        self.replace("find_places", fake_places)

    def replace(self, name, value):
        patcher = patch.object(agent, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def start(self, *responses, group="인기"):
        self.llm = self.replace("llm_with_tools", ScriptedLLM(
            call("search_restaurants", food="油そば", radius_m=500), call("ask_group"), *responses,
        ))
        self.send("아부라소바")
        return self.send("버튼", {"group": group, "open_only": False})

    def send(self, message, choice=None, pin=PIN):
        return agent.chat(self.thread, message, pin, 500, choice)

    def heard(self):
        return self.llm.received[-1][-1].text

    def test_추천이라는_말을_빠뜨려도_추천으로_보여준다(self):
        result = self.start(write(1), BARE)
        self.assertEqual(
            result["reply"],
            f"이 가게를 추천할게요!\n추천: {FIRST} (1)\n- 토핑 종류가 많아요\n- 줄이 길어요\n{agent.ASK_DECIDE}",
        )
        self.assertFalse(result["chosen"])

    def test_가게_번호를_빠뜨려도_카드가_나온다(self):
        result = self.start(write(1), AIMessage("토핑이 많은 곳이에요."))
        self.assertEqual([p["name"] for p in result["places"]], [FIRST])

    def test_AI가_쓴_추천이나_선택은_고치지_않는다(self):
        place = {"no": 1, "name": FIRST}
        for text in [f"추천: {FIRST} [1]", f"선택: {FIRST} [1]", f"{FIRST} [1]와 다른 곳 [2]"]:
            with self.subTest(text):
                self.assertIsNone(agent.as_pick(text, place))

    def test_찾던_음식을_팔지_않거나_이미_본_가게는_추천으로_바꾸지_않는다(self):
        bad = call("write_cards", cards=[{**CARDS[0], "fits_food": False}])
        self.assertNotIn("추천:", self.start(bad, BARE)["reply"])
        self.thread = str(uuid.uuid4())
        self.start(write(1), BARE, write(1, visit_date="2099-01-01"), AIMessage(f"{FIRST} [1]은 확인이 필요해요."))
        self.assertNotIn("추천:", self.send("그날 열어?")["reply"])

    def test_안_본_그룹을_이어서_본다(self):
        first = self.start(write(1), BARE, write(2, 3), AIMessage("선택: 가짜 골목 소바 [2]"))
        self.assertEqual(first["other_group"], {"group": "숨은", "label": "숨은 가게", "count": 2})
        second = self.send("숨은 가게도 볼래요", {"group": "숨은", "open_only": False})
        self.assertIn("비교할 수 있는 후보: [2, 3]", self.heard())
        self.assertEqual([p["number"] for p in second["places"]], [2, 3])
        self.assertTrue(second["added"])
        self.assertIsNone(second["other_group"])
        last = self.send("2번으로 할게요")
        self.assertTrue(last["chosen"])
        self.assertEqual([p["number"] for p in last["places"]], [2])

    def test_비교하는_중에도_다른_그룹을_볼_수_있다(self):
        first = self.start(write(2, 3), write(1), BARE, group="숨은")
        self.assertEqual(first["other_group"]["count"], 1)
        second = self.send("인기 가게도 보여줘")  # 글로 써도 버튼과 같다
        self.assertIn("비교할 수 있는 후보: [1]", self.llm.received[-2][-1].text)
        self.assertIn(f"추천: {FIRST} (3)", second["reply"])
        self.assertTrue(second["added"])

    def test_둘_다_봤거나_정했거나_핀을_옮겼으면_권하지_않는다(self):
        self.assertIsNone(self.start(write(1, 2, 3), group="전체")["other_group"])
        self.thread = str(uuid.uuid4())
        self.start(write(1), BARE, AIMessage(f"선택: {FIRST} [1]"))
        self.assertIsNone(self.send("1번으로 할게요")["other_group"])
        self.thread = str(uuid.uuid4())
        self.start(write(1), BARE, AIMessage("끝"))
        self.send("숨은 가게도 볼래요", {"group": "숨은", "open_only": False}, {"lat": 35.0, "lng": 135.0})
        self.assertIn("숨은 가게도 볼래요", self.heard())

    def test_새로_찾으면_정한_것으로_보지_않는다(self):
        self.start(write(1), BARE, AIMessage(f"선택: {FIRST} [1]"),
                   call("search_restaurants", food="カフェ", radius_m=500, category="카페"), call("ask_group"))
        self.assertTrue(self.send("1번으로 할게요")["chosen"])
        self.assertFalse(self.send("네, 찾아 주세요")["chosen"])

    def test_다시_찾아_같은_가게가_나와도_추천한다(self):
        self.start(write(1), BARE, call("search_restaurants", food="油そば", radius_m=500), call("ask_group"),
                   write(1), AIMessage(BARE.content))
        self.send("다시 찾아줘")
        result = self.send("인기", {"group": "인기", "open_only": False})
        self.assertIn(f"추천: {FIRST} (1)", result["reply"])
        self.assertEqual(result["other_group"]["count"], 2)

    def test_다른_그룹이_많으면_좁히고_번호를_잇는다(self):
        self.replace("find_places", many_places)
        cards = lambda *nos: call("write_cards", question="어느 쪽?", cards=[
            {"no": no, "fits_food": True, "point": "스시집"} for no in nos])
        narrow = call("ask_narrow", question="어떤 스시?", options=[
            {"label": "참치", "numbers": [1, 2]}, {"label": "회전", "numbers": [3, 4]}])
        self.assertEqual(self.start(cards(6, 7), narrow, cards(1, 2), group="숨은")["other_group"]["count"], 5)
        asked = self.send("인기 가게도 볼래요", {"group": "인기", "open_only": False})
        self.assertIn("ask_narrow로 좁히는 질문", self.llm.received[-1][-1].text)
        self.assertEqual(len(asked["choices"]["options"]), 3)
        result = self.send("참치", {"option": 1})
        self.assertEqual([p["number"] for p in result["places"]], [3, 4])
        self.assertTrue(result["added"])


if __name__ == "__main__":
    unittest.main()
