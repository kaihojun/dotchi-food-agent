"""말로 위치 옮기기와 답변 모양."""
import unittest
import uuid
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage

import agent
import places
from tests.fake import CARDS, ScriptedLLM, call, fake_places

SHINJUKU = {"lat": 35.6896, "lng": 139.7006}
SHIBUYA = {"lat": 35.6580, "lng": 139.7016}


def search():
    return call("search_restaurants", food="油そば", radius_m=500)


def move():
    return call("move_pin", place="渋谷駅", label="시부야역")


class MoveTest(unittest.TestCase):
    def setUp(self):
        self.thread = str(uuid.uuid4())
        self.searched = []

        def fake_find(food, pin, radius_m, cafe):
            self.searched.append(pin)
            # 옮긴 핀에서도 같은 거리에 가게가 있게 한다
            return [
                {**p, "lat": p["lat"] - SHINJUKU["lat"] + pin["lat"],
                 "lng": p["lng"] - SHINJUKU["lng"] + pin["lng"]}
                for p in fake_places()
            ]

        self.locate = Mock(return_value={"name": "Shibuya Station", **SHIBUYA})
        for name, value in [("find_places", fake_find), ("find_location", self.locate)]:
            patcher = patch.object(agent, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def use(self, *responses):
        self.llm = ScriptedLLM(*responses)
        patcher = patch.object(agent, "llm_with_tools", self.llm)
        patcher.start()
        self.addCleanup(patcher.stop)

    def send(self, message, pin=SHINJUKU, choice=None, radius=500):
        return agent.chat(self.thread, message, pin, radius, choice)

    def test_질문_중에_지역을_바꾸면_그곳에서_다시_찾는다(self):
        self.use(search(), call("ask_group"), move(), search(), call("ask_group"),
                 call("write_cards", cards=[]))
        self.assertIsNone(self.send("아부라소바")["moved"])
        result = self.send("아니야 시부야에서 찾아줘")
        self.assertEqual(result["moved"], {**SHIBUYA, "name": "시부야역"})
        self.assertEqual(self.searched, [SHINJUKU, SHIBUYA])
        # 버튼의 개수에 신주쿠 가게가 섞이지 않는다
        self.assertEqual([g["count"] for g in result["choices"]["groups"]], [1, 2])

    def test_옮긴_뒤에도_버튼을_쓸_수_있고_다시_옮긴_것으로_알리지_않는다(self):
        self.use(move(), search(), call("ask_group"),
                 call("write_cards", cards=[CARDS[1]]), AIMessage("추천: 가게 [2]"))
        self.send("시부야에서 아부라소바")
        result = self.send("숨은", SHIBUYA, {"group": "숨은", "open_only": False})
        self.assertIsNone(result["moved"])
        self.assertEqual(len(result["places"]), 1)

    def test_실제로_찾은_핀과_반경을_알려준다(self):
        self.use(search(), AIMessage("끝"), AIMessage("네"), search(), AIMessage("끝"))
        old = {"pin": SHINJUKU, "radius": 500}
        self.assertEqual(self.send("아부라소바")["searched"], old)
        # 핀을 옮기고 말만 했으면 아직 옛 조건의 결과다
        self.assertEqual(self.send("고마워", SHIBUYA)["searched"], old)
        self.assertEqual(self.send("다시 찾아", SHIBUYA)["searched"], {**old, "pin": SHIBUYA})

    def test_반경을_줄여_다시_찾으면_먼_가게는_세지_않는다(self):
        near = call("search_restaurants", food="油そば", radius_m=300)
        self.use(search(), call("ask_group"), near, call("ask_group"))
        counts = lambda result: [g["count"] for g in result["choices"]["groups"]]
        self.assertEqual(counts(self.send("아부라소바")), [1, 2])
        self.assertEqual(counts(self.send("다시 찾아", radius=300)), [1, 1])

    def test_찾기_전에는_조건이_없다(self):
        self.use(AIMessage("안녕하세요"))
        reply = self.send("안녕")
        self.assertIsNone(reply["searched"])
        self.assertIsNone(reply["food"])

    def test_옛_위치의_가게로는_카드를_쓰지_못한다(self):
        self.use(search(), move(), call("write_cards", cards=[CARDS[0]]), AIMessage("끝"))
        self.send("시부야")
        self.assertIn("지금 핀이 아닌 곳", self.llm.received[3][-1].text)

    def test_못_찾으면_핀을_그대로_둔다(self):
        self.locate.return_value = None
        self.use(move(), call("ask_user", question="어느 역 근처인가요?"))
        self.assertIsNone(self.send("없는동네에서")["moved"])
        self.assertIn("찾지 못했다", self.llm.received[1][-1].text)

    def test_메시지_하나에_두_번까지만_옮긴다(self):
        self.use(move(), move(), move(), AIMessage("끝"))
        self.send("시부야")
        self.assertEqual(self.locate.call_count, 2)

    def test_비교_질문은_가게마다_한_줄로_보여준다(self):
        self.use(search(), call("write_cards", cards=CARDS[1:], question="어느 쪽이 끌리세요?"))
        result = self.send("숨은 가게")
        self.assertEqual(result["reply"], "(1) 담백한 국물\n(2) 매운맛 단계\n어느 쪽이 끌리세요?")
        self.assertEqual(len(result["places"]), 2)


class LocationTest(unittest.TestCase):
    def locate(self, lat, lng):
        data = {"summary": "", "places": [{
            "id": "x", "attribution": {"title": "Shibuya Station - Google Maps"},
            "location": {"latitude": lat, "longitude": lng},
            "googleMapsLinks": {"placeUrl": "u"},
        }]}
        response = Mock(is_error=False, json=lambda: data)
        with patch.object(places.httpx, "post", return_value=response):
            return places.find_location("渋谷駅")

    def test_일본_안의_위치만_받는다(self):
        self.assertEqual(self.locate(35.658, 139.7016),
                         {"name": "Shibuya Station", "lat": 35.658, "lng": 139.7016})
        self.assertIsNone(self.locate(37.5665, 126.978 - 10))  # 일본 밖
