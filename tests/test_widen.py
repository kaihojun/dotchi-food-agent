"""AI가 스스로 반경을 넓히면 그 사실과 이유를 화면에 알린다."""
import unittest
import uuid
from unittest.mock import patch

from langchain_core.messages import AIMessage

import agent
from tests.fake import DemoLLM, ScriptedLLM, call, far_places, many_places

PIN = {"lat": 35.6896, "lng": 139.7006}
WHY = "500m 안에는 숨은 가게가 적어서 1000m까지 찾아봤어요."


def search(radius):
    return call("search_restaurants", food="とんかつ", radius_m=radius)


class WidenTest(unittest.TestCase):
    def setUp(self):
        self.thread = str(uuid.uuid4())

    def use(self, llm, places=far_places):
        for name, value in [("find_places", places), ("llm_with_tools", llm)]:
            patcher = patch.object(agent, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def send(self, message="돈카츠", radius=500):
        return agent.chat(self.thread, message, PIN, radius)

    def test_첫_질문이_없어도_넓힌_이유를_한_번만_알린다(self):
        self.use(DemoLLM())
        first = self.send()
        self.assertTrue(first["reply"].startswith(f"{WHY} 고른 반경 밖의 가게 2곳도 들어 있어요.\n이 근처에서는"))
        self.assertEqual((first["searched"]["radius"], first["reach"]), (500, 1000))
        second = self.send("참치")
        self.assertNotIn("찾아봤어요", second["reply"])
        self.assertEqual(second["reach"], 1000)  # 점선 원은 그대로 남는다

    def test_첫_질문에서는_반경_밖의_수를_두_번_적지_않는다(self):
        near = lambda *args: far_places() + [
            {**many_places()[5], "lat": PIN["lat"] + 0.007}, {**many_places()[6], "lat": PIN["lat"]}]
        self.use(ScriptedLLM(search(500), search(1000), call("ask_group")), near)
        reply = self.send()["reply"]
        self.assertTrue(reply.startswith(WHY + "\n근처에"))
        self.assertEqual(reply.count("고른 반경 밖"), 1)

    def test_추천으로_바로_끝나도_알린다(self):
        self.use(ScriptedLLM(search(500), search(1000), AIMessage("추천: 가짜 스시 하나 [1]")))
        self.assertEqual(self.send()["reply"].split("\n")[:2], [WHY, "추천: 가짜 스시 하나 (1)"])

    def test_둘_다_부족했거나_처음부터_넓게_찾은_경우(self):
        self.use(ScriptedLLM(search(100), search(1000), AIMessage("끝"), search(1000), AIMessage("끝")))
        self.assertIn("100m 안에는 가게가 적어서 1000m까지", self.send(radius=100)["reply"])
        self.assertIn("고른 반경보다 넓은 1000m까지", self.send("다시", radius=300)["reply"])

    def test_넓히지_않으면_알리지_않는다(self):
        self.use(ScriptedLLM(search(500), AIMessage("끝")))
        result = self.send()
        self.assertEqual((result["reply"], result["reach"]), ("끝", 500))


if __name__ == "__main__":
    unittest.main()
