"""답변 끝의 꼬리 질문. AI가 아니라 코드가 붙인다."""
import unittest
import uuid
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage

import agent
import places
from tests.fake import CARDS, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}
RECOMMEND = AIMessage("이 가게를 추천할게요!\n추천: 가짜 골목 소바 [2]")
CHOOSE = AIMessage("좋은 선택이에요!\n선택: 가짜 골목 소바 [2]")


class FollowUpTest(unittest.TestCase):
    def start(self, *responses):
        self.thread = str(uuid.uuid4())
        self.find = Mock(side_effect=fake_places)
        self.llm = ScriptedLLM(
            call("search_restaurants", food="油そば", radius_m=500),
            call("write_cards", cards=CARDS[1:]),
            *responses,
        )
        for name, value in [("find_places", self.find), ("llm_with_tools", self.llm)]:
            patcher = patch.object(agent, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return self.send("숨은 아부라소바")

    def send(self, message):
        return agent.chat(self.thread, message, PIN, 500)["reply"].split("\n")[-1]

    def heard(self):
        return self.llm.received[-1][-1].text

    def test_추천_선택_물음마다_다른_질문을_붙인다(self):
        first = self.start(RECOMMEND, CHOOSE, AIMessage("가짜 골목 소바 [2]는 현금만 받아요."))
        self.assertEqual(first, agent.ASK_DECIDE)
        self.assertEqual(self.send("응"), agent.ASK_CAFE)
        self.assertEqual(self.send("카드 돼?"), agent.ASK_MORE)

    def test_카페는_한_번만_권한다(self):
        self.assertEqual(self.start(CHOOSE, CHOOSE), agent.ASK_CAFE)
        self.assertEqual(self.send("역시 2번"), agent.ASK_MORE)

    def test_인사로_끝낼_때는_묻지_않는다(self):
        self.start(CHOOSE, AIMessage("맛있게 드세요!"), AIMessage("네."))
        self.assertEqual(self.send("고마워"), "맛있게 드세요!")
        self.send("안녕")
        self.assertNotIn("직전에 덧붙인 질문", self.heard())

    def test_짧은_대답의_뜻을_AI에게_알려준다(self):
        self.start(CHOOSE, AIMessage("네."))
        self.send("응")
        self.assertIn(f"직전에 덧붙인 질문: {agent.ASK_CAFE}", self.heard())

    def test_카페를_고르면_카페를_또_권하지_않는다(self):
        cafe = call("search_restaurants", food="カフェ", radius_m=500, category="카페")
        last = self.start(cafe, AIMessage("선택: 가짜 아부라소바 본점 [4]"))
        self.assertEqual(last, agent.ASK_MORE)
        self.assertEqual([c.args[3] for c in self.find.call_args_list], [False, True])

    def test_숨은_가게에_도전하는_문구를_보여준다(self):
        found = [{**p, "group": g, "distance_m": 100, "food": "a", "topic": "a"}
                 for p, g in zip(fake_places(), ["인기", "숨은"])]
        question = agent.group_question(found, 500, "오늘")["question"]
        self.assertIn("리뷰는 아직 적지만 별점은 4.0 이상", question)


class OneGroupTest(unittest.TestCase):
    def test_한_그룹만_찾으면_첫_비교_질문에서만_알린다(self):
        points = [{"no": 1, "point": "매운맛"}, {"no": 2, "point": "담백한 국물"}]
        cards = [{**CARDS[0], "no": no} for no in (1, 2)]
        ask = lambda: call("ask_user", question="어느 쪽이 끌리세요?", points=points)
        llm = ScriptedLLM(
            call("search_restaurants", food="油そば", radius_m=500),
            call("write_cards", cards=cards), ask(), ask(),
        )
        thread = str(uuid.uuid4())
        hidden = lambda *args: fake_places()[1:]  # 숨은 가게 두 곳만 남긴다
        with patch.object(agent, "find_places", hidden), patch.object(agent, "llm_with_tools", llm):
            first = agent.chat(thread, "아부라소바", PIN, 500)["reply"]
            second = agent.chat(thread, "음", PIN, 500)["reply"]
        self.assertTrue(first.startswith("이 근처에서는 리뷰 적은 숨은 가게만 찾았어요."))
        self.assertNotIn("만 찾았어요", second)


class QueryTest(unittest.TestCase):
    def test_카페를_찾을_때는_레스토랑을_붙이지_않는다(self):
        for cafe, query in [(False, "カフェ レストラン"), (True, "カフェ")]:
            response = Mock(is_error=False, json=lambda: {})
            with patch.object(places.httpx, "post", return_value=response) as post, \
                 patch.dict(places.os.environ, {"GOOGLE_MAPS_API_KEY": "fake"}):
                places.find_places("カフェ", PIN, 500, cafe)
            self.assertEqual(post.call_args.kwargs["json"]["textQuery"], query)
