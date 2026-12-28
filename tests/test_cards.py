"""실행: venv\\Scripts\\python -m unittest discover tests -t ."""
import unittest
import uuid
from datetime import datetime, timedelta
from unittest.mock import patch

from langchain_core.messages import AIMessage

import agent
from places import find_chain, find_price, find_site
from tests.fake import CARDS, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}


def search():
    return call("search_restaurants", food="油そば", radius_m=500)


class PriceTest(unittest.TestCase):
    def test_가격_범위를_찾는다(self):
        for text in ["1,000~2,000엔입니다", "¥1,000-2,000", "￥1000～￥2000", "1000円〜2000円"]:
            with self.subTest(text):
                self.assertEqual(find_price(text), "1,000~2,000엔")

    def test_상한이나_하한만_있는_가격(self):
        self.assertEqual(find_price("· ¥10000+ ·"), "10,000엔 이상")
        self.assertEqual(find_price("· ¥1-1000 ·"), "1,000엔 이하")

    def test_범위가_아니면_금액으로_쓰지_않는다(self):
        for text in ["토핑은 100엔", "영업시간 11:00~22:00", "4.5★ (1,200)", ""]:
            with self.subTest(text):
                self.assertIsNone(find_price(text))


class ChainTest(unittest.TestCase):
    def test_주소로_체인을_구분한다(self):
        cases = [
            ("· https://shop.ganso-aburado.com/japan/detail/112427/?utm=1 ·", "ganso-aburado.com"),
            ("· https://shop.ganso-aburado.com/japan/detail/112553/ ·", "ganso-aburado.com"),
            ("· http://www.tunahachi.co.jp/store/5.html ·", "tunahachi.co.jp"),
            ("· https://www.hotpepper.jp/strJ003828052/ ·", None),
            ("· https://thecave.owst.jp/ ·", None),
            ("주소 없음", None),
        ]
        for text, expected in cases:
            with self.subTest(text):
                self.assertEqual(find_chain(text), expected)


class SiteTest(unittest.TestCase):
    def test_주소의_종류를_알려준다(self):
        cases = [
            ("https://www.aburatou.com/", "홈페이지"),
            ("https://tabelog.com/tokyo/A1304/A130401/13253593/", "타베로그"),
            ("https://www.hotpepper.jp/strJ003828052/", "핫페퍼"),
            ("https://thecave.owst.jp/", "핫페퍼"),
            ("https://www.instagram.com/ramen/", "인스타그램"),
            ("https://reservation-customer.self.dinii.jp/shops/46f2", "예약 페이지"),
            ("https://kichiri.co.jp/japanstyle/", "홈페이지"),
        ]
        for url, label in cases:
            with self.subTest(url):
                self.assertEqual(find_site(f"주소 · {url} · Mon-Sun"), {"url": url, "label": label})

    def test_홈페이지_타베로그_핫페퍼_순서로_고른다(self):
        sites = ["https://instagram.com/a", "https://hotpepper.jp/a", "https://tabelog.com/a", "https://a.com/"]
        for count, label in [(4, "홈페이지"), (3, "타베로그"), (2, "핫페퍼"), (1, "인스타그램")]:
            with self.subTest(label):
                self.assertEqual(find_site(" · ".join(sites[:count]))["label"], label)
        self.assertIsNone(find_site("주소 없음"))


class MenuTest(unittest.TestCase):
    def test_설명에_적힌_메뉴만_남긴다(self):
        text = "대표 메뉴로는 特製 油そば, TKG, 차슈동이 있습니다."
        menus = [
            {"name": "特製油そば", "korean": "특제 아부라소바"},
            {"name": "味噌ラーメン", "korean": "미소라멘"},  # 지어낸 메뉴
            {"name": "차슈동", "korean": ""},
            {"name": "TKG", "korean": "날달걀밥"},
            {"name": "", "korean": "빈 이름"},
        ]
        self.assertEqual(agent.pick_menus(menus, text), ["特製油そば (특제 아부라소바)", "차슈동", "TKG (날달걀밥)"])


class MenuTextTest(unittest.TestCase):
    def test_글자_모양만_다르면_같은_메뉴로_본다(self):
        menus = [{"name": "ＴＫＧ", "korean": "날달걀밥"}, {"name": "キスの天ふ\u309aら", "korean": ""}]
        self.assertEqual(len(agent.pick_menus(menus, "TKG, キスの天ぷら")), 2)

    def test_번역에_일본어가_섞이면_원래_이름만_보여준다(self):
        menus = [{"name": "大穴子の天麩羅", "korean": "통통한 大穴子 튀김"}]
        self.assertEqual(agent.pick_menus(menus, "大穴子の天麩羅"), ["大穴子の天麩羅"])


class KindTest(unittest.TestCase):
    def test_가게_종류의_경계값(self):
        cases = [
            (4.0, 300, "검증된 인기 가게"),
            (4.0, 299, "숨은 가게 후보"),
            (4.0, 50, "숨은 가게 후보"),
            (4.9, 49, "리뷰가 아주 적음"),
            (3.9, 5000, None),
            (3.9, 5, None),
            (None, None, None),
        ]
        for rating, reviews, expected in cases:
            with self.subTest(rating=rating, reviews=reviews):
                self.assertEqual(agent.place_kind(rating, reviews), expected)


class ChatTest(unittest.TestCase):
    def setUp(self):
        self.thread = str(uuid.uuid4())
        google = patch.object(agent, "find_places", fake_places)
        google.start()
        self.addCleanup(google.stop)
        # 2026-12-28 월요일 오후 3시에 시험하는 것으로 고정한다
        now = datetime(2026, 12, 28, 15, 0, tzinfo=agent.JAPAN_TIME)
        clock = patch.object(agent, "japan_now", lambda: now)
        clock.start()
        self.addCleanup(clock.stop)

    def use(self, llm):
        ai = patch.object(agent, "llm_with_tools", llm)
        ai.start()
        self.addCleanup(ai.stop)
        return llm

    def send(self, message):
        return agent.chat(self.thread, message, PIN, 500)

    def test_질문할_때_카드가_함께_온다(self):
        self.use(ScriptedLLM(
            search(),
            call("write_cards", cards=CARDS),
            call("ask_user", question="가게A [1], 가게B [2], 가게C [3] 중 어디요?"),
        ))
        result = self.send("아부라소바 먹고 싶어")
        first, second, third = result["places"]

        self.assertIn("(1)", result["reply"])
        self.assertNotIn("[", result["reply"])
        # 코드가 채운 값
        self.assertEqual((first["rating"], first["reviews"]), (4.5, 1200))
        self.assertEqual(first["price"], "1,000~2,000엔")
        self.assertAlmostEqual(first["distance_m"], 267, delta=2)
        kinds = [p["kind"] for p in result["places"]]
        self.assertEqual(kinds, ["검증된 인기 가게", "숨은 가게 후보", "리뷰가 아주 적음"])
        self.assertEqual(first["hours"], "오전 11시~다음 날 오전 4시")
        self.assertEqual(first["status"], "영업 중")
        self.assertEqual(first["special_days"], [
            "12월 31일(목) 오전 11시~오후 3시", "1월 1일(금)~1월 3일(일) 휴무",
        ])
        self.assertEqual(second["status"], "쉬는 시간")
        # AI가 쓴 값
        self.assertEqual(second["cons"], ["현금만 받음"])
        # 없는 정보
        self.assertIsNone(third["price"])
        self.assertEqual((third["hours"], third["pros"]), ("정보 없음", []))
        self.assertIsNone(third["status"])

    def test_다른_날에_가면_그날의_영업시간을_보여준다(self):
        llm = self.use(ScriptedLLM(
            search(),
            call("write_cards", cards=CARDS[:1], visit_date="2027-01-01"),
            AIMessage("끝 [1]"),
        ))
        card = self.send("1월 1일에 아부라소바")["places"][0]
        self.assertEqual((card["hours"], card["status"]), ("1월 1일(금) 휴무", None))
        self.assertIn("1월 1일(금) 휴무", llm.received[2][-1].text)

    def test_지난_날짜로는_카드를_쓰지_않는다(self):
        llm = self.use(ScriptedLLM(
            search(),
            call("write_cards", cards=CARDS[:1], visit_date="2026-12-27"),
            AIMessage("끝"),
        ))
        self.send("아부라소바")
        self.assertIn("지난 날짜", llm.received[2][-1].text)

    def test_답하면_추천한_순서로_카드가_온다(self):
        self.use(ScriptedLLM(
            search(),
            call("write_cards", cards=CARDS),
            call("ask_user", question="가게A [1]과 가게B [2] 중 어디요?"),
            AIMessage("가게B [2]를 추천해요. 다른 후보는 가게A [1]이에요."),
        ))
        self.send("아부라소바 먹고 싶어")
        result = self.send("바로 들어가는 곳")
        self.assertEqual(
            [p["name"] for p in result["places"]],
            ["가짜 골목 소바", "가짜 아부라소바 본점"],
        )
        self.assertEqual(result["places"][0]["pros"], ["바로 입장할 수 있음"])

    def test_시간이_지나도_앞의_메시지는_바뀌지_않는다(self):
        """앞부분이 한 글자라도 바뀌면 실제 Claude는 400 오류를 낸다."""
        llm = self.use(ScriptedLLM(
            search(), call("ask_group"), call("write_cards", cards=CARDS[1:]),
            call("ask_user", question="[2]와 [3] 중 어디요?"), AIMessage("[2]"),
            AIMessage("네"),
        ))
        start = datetime(2026, 12, 28, 15, 0, tzinfo=agent.JAPAN_TIME)
        steps = [("먹고 싶어", None), ("숨은", {"group": "숨은", "open_only": False}),
                 ("맵게", None), ("고마워", None)]
        for i, (message, choice) in enumerate(steps):
            with patch.object(agent, "japan_now", lambda i=i: start + timedelta(hours=i)):
                agent.chat(self.thread, message, PIN, 500 + i, choice)

        self.assertEqual(len(llm.received), 6)
        for before, after in zip(llm.received, llm.received[1:]):
            self.assertEqual(
                [(m.type, m.content) for m in before],
                [(m.type, m.content) for m in after[:len(before)]],
            )
        # 새 정보는 마지막 메시지에 들어간다
        self.assertIn("18:00", llm.received[-1][-1].text)

    def test_반경_이야기는_카드에서_뺀다(self):
        card = {"no": 1, "fits_food": True, "cons": ["고른 반경 밖(약 516m)", "예약 불가"]}
        self.use(ScriptedLLM(search(), call("write_cards", cards=[card]), AIMessage("[1]")))
        self.assertEqual(self.send("아부라소바")["places"][0]["cons"], ["예약 불가"])

    def test_빈_답이_두_번_오면_오류로_처리하고_다시_보낼_수_있다(self):
        self.use(ScriptedLLM(search(), AIMessage(""), AIMessage(""), AIMessage("다시 답해요")))
        with self.assertRaises(RuntimeError):
            self.send("아부라소바")
        self.assertEqual(self.send("다시")["reply"], "다시 답해요")

    def test_질문_도구와_함께_쓴_글도_보여준다(self):
        ask = call("ask_user", question="어느 쪽이 좋으세요?")
        ask.content = "가게B [2]는 1월 1일에 쉬어요."
        self.use(ScriptedLLM(search(), ask))
        result = self.send("1월 1일에 열어?")
        self.assertEqual(result["reply"], "가게B (1)는 1월 1일에 쉬어요.\n어느 쪽이 좋으세요?")

    def test_카드_없이_물으면_거절하고_카드를_쓰게_한다(self):
        # 메시지 ID가 같으면 LangGraph가 덮어쓰므로 매번 새로 만든다
        def ask():
            return call("ask_user", question="가게A [1]과 가게B [2] 중 어디요?")

        llm = self.use(ScriptedLLM(
            search(), ask(), call("write_cards", cards=CARDS[:2]), ask()
        ))
        result = self.send("아부라소바")
        self.assertIn("거절: [1, 2]번", llm.received[2][-1].text)
        self.assertEqual(len(result["places"]), 2)

    def test_검색에_없는_번호의_카드는_저장하지_않는다(self):
        llm = self.use(ScriptedLLM(
            search(), call("write_cards", cards=[CARDS[0], {"no": 99, "fits_food": True}]), AIMessage("끝 [1]")
        ))
        result = self.send("아부라소바")
        self.assertIn("거절", llm.received[2][-1].text)
        self.assertEqual(result["places"][0]["features"], [])

    def test_별점이_낮거나_먼_가게는_후보에서_뺀다(self):
        llm = self.use(ScriptedLLM(search(), AIMessage("끝")))
        self.send("아부라소바")
        found = llm.received[1][-1].text
        self.assertIn("인기 가게 1곳, 숨은 가게 2곳", found)
        self.assertIn("뺀 가게: 1곳", found)
        self.assertNotIn("별점낮은", found)
        self.assertNotIn("먼 소바", found)


if __name__ == "__main__":
    unittest.main()
