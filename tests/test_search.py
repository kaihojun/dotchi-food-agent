"""찾기 단계: 두 그룹 분류, 부족 판정, 검색 제한."""
import unittest
import uuid
from unittest.mock import patch

from langchain_core.messages import AIMessage

import agent
from tests.fake import ScriptedLLM, call

PIN = {"lat": 35.6896, "lng": 139.7006}


def place(name, meters, reviews, rating=4.5, chain=None):
    """핀에서 북쪽으로 meters만큼 떨어진 가짜 가게."""
    return {
        "id": name, "name": name, "rating": rating, "reviews": reviews,
        "price": None, "hours": None, "description": name, "chain": chain, "site": None,
        "lat": PIN["lat"] + meters / 111195, "lng": PIN["lng"],
        "url": "", "reviews_url": "",
    }


def search(radius, food="油そば", **args):
    return call("search_restaurants", food=food, radius_m=radius, **args)


class SearchTest(unittest.TestCase):
    def run_agent(self, places, *responses):
        """places는 {음식: 가게 목록}. 구글처럼 반경에 상관없이 돌려준다."""
        self.google_calls = []

        def fake_find(food, pin, radius_m, cafe):
            self.google_calls.append((food, radius_m))
            return places[food]

        self.llm = ScriptedLLM(*responses)
        for name, value in [("find_places", fake_find), ("llm_with_tools", self.llm)]:
            patcher = patch.object(agent, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.thread = str(uuid.uuid4())
        return self.send("먹고 싶어")

    def send(self, message, radius=500):
        return agent.chat(self.thread, message, PIN, radius)

    def result(self, index):
        """index번째 AI 호출이 받은 마지막 도구 결과."""
        return self.llm.received[index][-1].text

    def test_그룹_경계값(self):
        cases = [
            (4.0, 300, "인기"), (4.0, 299, "숨은"), (5.0, 3, "숨은"),
            (3.9, 5000, None), (None, None, None),
        ]
        for rating, reviews, expected in cases:
            with self.subTest(rating=rating, reviews=reviews):
                self.assertEqual(agent.place_group(rating, reviews), expected)

    def test_넓히면_이전_후보와_합쳐서_판정한다(self):
        places = {"油そば": [
            place("인기1", 100, 900), place("인기2", 200, 500),
            place("숨은1", 300, 50), place("숨은2", 800, 80),
        ]}
        result = self.run_agent(places, search(500), search(1000), AIMessage("[4] 추천"))

        self.assertIn("인기 가게 2곳, 숨은 가게 1곳", self.result(1))
        self.assertIn("부족 (숨은 가게가 2곳 미만)", self.result(1))
        self.assertIn("다음 반경 1000m", self.result(1))
        self.assertIn("남은 검색 2번", self.result(1))
        self.assertIn("인기 가게 2곳, 숨은 가게 2곳", self.result(2))
        self.assertIn("판정: 충분", self.result(2))
        self.assertNotIn("고를 수 있는 행동", self.result(2))
        self.assertNotIn("'인기1'", self.result(2))  # 이미 찾은 가게는 다시 주지 않는다
        self.assertEqual(result["places"][0]["name"], "숨은2")
        self.assertTrue(result["places"][0]["outside_radius"])

    def test_인기_가게가_3곳이면_숨은_가게가_없어도_충분하다(self):
        places = {"油そば": [place(f"인기{i}", 100 * i, 900) for i in (1, 2, 3)]}
        self.run_agent(places, search(500), AIMessage("끝"))
        self.assertIn("판정: 인기 가게만으로 충분", self.result(1))
        self.assertNotIn("부족", self.result(1))
        # 숨은 가게를 원하는 사용자를 위해 넓히는 방법은 남겨 둔다
        self.assertIn("사용자가 숨은 가게를 원할 때만 고를 수 있는 행동: 반경 넓히기(다음 반경 1000m)", self.result(1))

    def test_숨은_가게만_많으면_여전히_부족하다(self):
        places = {"油そば": [place(f"숨은{i}", 100 * i, 50) for i in (1, 2, 3)]}
        self.run_agent(places, search(500), AIMessage("끝"))
        self.assertIn("판정: 부족 (인기 가게가 2곳 미만)", self.result(1))

    def test_부족해도_AI가_멈출_수_있다(self):
        places = {"油そば": [place("숨은1", 100, 50)]}
        result = self.run_agent(places, search(500), AIMessage("[1]뿐이에요"))
        self.assertEqual(len(self.google_calls), 1)
        self.assertFalse(result["places"][0]["outside_radius"])

    def test_비슷한_음식은_한_묶음으로_세고_표시한다(self):
        places = {
            "油そば": [place("인기1", 100, 900)],
            "まぜそば": [place("인기1", 100, 900), place("인기2", 150, 800),
                      place("숨은1", 200, 20), place("숨은2", 250, 30)],
        }
        self.run_agent(
            places, search(500), search(500, food="まぜそば", similar_to="油そば"),
            AIMessage("끝"),
        )
        self.assertNotIn("비슷한 음식'", self.result(1))
        self.assertIn("인기 가게 2곳, 숨은 가게 2곳", self.result(2))
        self.assertIn("'비슷한 음식': 'まぜそば'", self.result(2))

    def test_같은_체인은_가장_가까운_한_곳만_남긴다(self):
        places = {"油そば": [
            place("체인 먼 곳", 300, 900, chain="a.com"),
            place("체인 가까운 곳", 100, 50, chain="a.com"),
            place("체인 더 먼 곳", 800, 60, chain="a.com"),
            place("다른 가게", 200, 40, chain="b.com"),
            place("주소 없음1", 210, 30), place("주소 없음2", 220, 30),
        ]}
        self.run_agent(places, search(500), search(1000), AIMessage("끝"))
        self.assertIn("'체인 가까운 곳'", self.result(1))
        self.assertNotIn("'체인 먼 곳'", self.result(1))
        self.assertIn("인기 가게 0곳, 숨은 가게 4곳", self.result(1))
        self.assertIn("다른 지점이라 뺀 가게: 1곳", self.result(1))
        # 반경을 넓혀도 이미 찾은 체인은 다시 넣지 않는다
        self.assertIn("인기 가게 0곳, 숨은 가게 4곳", self.result(2))

    def test_별점이_낮은_지점_때문에_좋은_지점이_빠지지_않는다(self):
        places = {"油そば": [
            place("낮은 지점", 100, 900, rating=3.0, chain="a.com"),
            place("좋은 지점", 300, 900, chain="a.com"),
        ]}
        self.run_agent(places, search(500), AIMessage("끝"))
        self.assertIn("'좋은 지점'", self.result(1))

    def test_새_음식은_따로_센다(self):
        places = {
            "油そば": [place("인기1", 100, 900)],
            "ラーメン": [place("라멘1", 100, 900)],
        }
        self.run_agent(places, search(500), search(500, food="ラーメン"), AIMessage("끝"))
        self.assertIn("인기 가게 1곳, 숨은 가게 0곳", self.result(2))

    def test_네_번째_검색은_구글을_부르지_않고_거절한다(self):
        places = {"油そば": []}
        self.run_agent(
            places, search(500), search(1000), search(2000), search(2000),
            AIMessage("없어요"), search(500), AIMessage("없어요"),
        )
        # 2000m에서 세 번을 다 쓰면 남은 방법은 멈추기뿐이다
        self.assertIn("고를 수 있는 행동: 멈추기 / 남은 검색 0번", self.result(3))
        self.assertIn("거절", self.result(4))
        self.assertEqual(len(self.google_calls), 3)
        # 사용자가 다시 말하면 횟수를 새로 센다
        self.send("다시 찾아줘")
        self.assertEqual(len(self.google_calls), 4)

    def test_질문에_답해도_횟수를_새로_센다(self):
        places = {"油そば": []}
        self.run_agent(
            places, search(500), search(1000), search(2000),
            call("ask_user", question="다른 음식도 괜찮으세요?"),
            search(500), AIMessage("끝"),
        )
        self.send("네")
        self.assertEqual(len(self.google_calls), 4)

    def test_반경은_2000m를_넘지_않는다(self):
        self.run_agent({"油そば": []}, search(9000), AIMessage("끝"))
        self.assertEqual(self.google_calls, [("油そば", 2000)])
        self.assertNotIn("반경 넓히기", self.result(1))
        self.assertIn("비슷한 음식으로 검색", self.result(1))

    def test_그룹별_최대_개수(self):
        many = [place(f"인기{i}", 100 + i, 900) for i in range(12)]
        many += [place(f"숨은{i}", 200 + i, 90) for i in range(7)]
        self.run_agent({"油そば": many}, search(500), AIMessage("끝"))
        self.assertIn("인기 가게 10곳, 숨은 가게 5곳", self.result(1))


if __name__ == "__main__":
    unittest.main()
