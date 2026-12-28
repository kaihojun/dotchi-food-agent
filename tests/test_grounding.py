"""AI가 쓴 카드 글을 코드가 가게 설명과 견주어 거르는지 확인한다."""
import unittest
import uuid
from datetime import datetime
from unittest.mock import patch

from langchain_core.messages import AIMessage

import agent
from places import fix_words, parse_places
from words import fix_typos, food_name, menu_words, translate, unknown_words
from tests.fake import CARDS, ScriptedLLM, call, fake_places

PIN = {"lat": 35.6896, "lng": 139.7006}
TEXT = "멸치 육수가 쌉싸름한 라멘 가게입니다. 저녁에는 줄이 길고 예약은 받지 않습니다."


class LineTest(unittest.TestCase):
    def test_설명에_없는_낱말이나_깨진_글자가_있으면_뺀다(self):
        cases = [
            ("쌉싸름한 멸치 육수", True),
            ("예약 불가", True),
            ("저녁에 줄이 김", True),
            ("멸치로 맛을 낸 육수", True),
            ("저녁 줄이 쌌쓤한 멸치 육수", False),
            ("진한 멸치 육수", False),
            ("미슐랭 선정 가게", False),
        ]
        for line, expected in cases:
            with self.subTest(line):
                self.assertEqual(agent.is_grounded(line, TEXT), expected)


    def test_없는_말은_하나만_섞여도_뺀다(self):
        text = "아보카도 연어 에그 토스트 같은 식사 메뉴가 있는 카페입니다. 전용 와이파이와 콘센트가 있습니다. 매운 소스도 고릅니다."
        cases = [
            ("공신어로 토스트 등 식사 메뉴 있음", False),
            ("아보카도 토스트 등 식사 메뉴 있음", True),
            ("와이파이와 콘센트를 쓸 수 있음", True),
            ("매워서 소스를 고를 수 있음", True),  # 말끝만 바뀐 말
            ("토스트에 넣는 뱌슬한 연어 있음", False),
        ]
        for line, expected in cases:
            with self.subTest(line):
                self.assertEqual(agent.is_grounded(line, text), expected)

    def test_자연스러운_이유는_남긴다(self):
        # evals/stores.py의 설명을 사람이 바꿔 쓴 것
        cases = [
            ("돼지 뼈를 오래 우린 국물이 좋아요", "돼지 뼈를 오래 우린 진한 돈코츠 국물로 알려진 라멘 전문점입니다."),
            ("혼자 먹기 좋은 칸막이 자리가 있어요", "혼자 앉기 좋은 칸막이 자리가 있습니다."),
            ("조용히 이야기를 나누고 싶을 때 좋아요", "조용히 이야기하기 좋고 직원이 과하게 말을 걸지 않는다는 평이 있습니다."),
            ("현금만 받아요", "신선한 회를 냅니다."),
            ("토핑을 골라 먹는 재미", "아부라소바 전문점입니다."),
            ("기다리지 않는 작은 가게", "카운터 8석입니다."),
            ("예약을 받지 않아요", "라멘집입니다."),
            ("1월 1일에는 쉬어요", "라멘집입니다."),
            ("카드 결제가 가능해요", "라멘집입니다."),
            ("그날 여는지 확인할 수 없어요", "라멘집입니다."),
            ("점심에는 줄이 길 수 있어요", "점심에는 대기가 생길 수 있습니다."),
        ]
        for line, source in cases:
            with self.subTest(line):
                reply = f"추천: 가 [1]\n- {line}"
                self.assertEqual(agent.clean_reasons(reply, source), reply)
        reply = "추천: 가 [1]\n- 공신어로 토스트가 있어요\n- 토스트가 있어요"
        self.assertEqual(agent.clean_reasons(reply, "토스트"), "추천: 가 [1]\n- 토스트가 있어요")


class WordTest(unittest.TestCase):
    def test_설명에_나온_낱말의_뜻만_준다(self):
        self.assertEqual(menu_words("縞ホッケ와 牡蠣"), {"縞ホッケ": "임연수어", "牡蠣": "굴"})

    def test_아는_낱말로만_된_메뉴는_코드가_옮긴다(self):
        cases = [("抹茶パフェ", "말차 파르페"), ("金目鯛の煮付け", "금눈돔 조림"), ("だし巻き玉子", "일본식 달걀말이"),
                 ("縞ホッケの開き", "임연수어 반건조 구이"), ("のどぐろ煮干し", "말린 눈볼대"),
                 ("ロースかつ定食", "등심 카츠 정식"), ("特製ラーメン", None), ("TKG", None),
                 ("牛かつ定食", "규카츠 정식"), ("和牛カツ", "와규 카츠"),
                 ("海鮮茶碗蒸し", "해산물 달걀찜"), ("自家製中太麺", "수제 중간 굵기 면"), ("十割そば", "메밀 100% 소바"),
                 ("黒毛和牛カルビ", "흑모 와규 갈비"), ("半熟卵", "반숙 달걀"), ("一頭買い和牛", "통째로 사들인 와규")]
        for name, korean in cases:
            with self.subTest(name):
                self.assertEqual(translate(name), korean)

    def test_찾은_음식을_한국어로_옮긴다(self):
        cases = [("油そば", "아부라소바"), ("寿司", "초밥"), ("味噌ラーメン", "된장 라멘"), ("라멘", "라멘"),
                 ("カフェ デザート", "카페"), ("エチオピア料理", None)]
        for food, korean in cases:
            with self.subTest(food):
                self.assertEqual(food_name(food), korean)

    def test_음식_이름의_오타를_고친다(self):
        cases = [
            ("츠케멸 메뉴 있음", "つけ麺と煮干し", "츠케멘 메뉴 있음"),
            ("닭꼬치와 마사시 등", "馬刺しが人気", "닭꼬치와 말고기 육회 등"),
            ("회 3점 모둥", "刺身三種盛り", "회 3점 모둠"),
            ("츠케멸 메뉴 있음", "ラーメン", "츠케멸 메뉴 있음"),  # 근거가 없으면 두고
            ("마사시의 라멘", "店主マサシ", "마사시의 라멘"),
            ("연어와 참치", "いくら丼", "연어와 참치"),  # 조사는 오타가 아니다
            ("츠케멘과 고등어", "つけ麺 さば", "츠케멘과 고등어"),
            ("지하 아능한 공간", "지하 카페", "지하 아늑한 공간"),
            ("반숙염유계란", "半熟", "반숙 달걀"),
            ("해산물 찻종찜", "해산물", "해산물 달걀찜"),
            ("와와규를 무한 리필로", "와규", "와규를 무한 리필로"),
            ("수제 중태면", "수제 면", "수제 중간 굵기 면"),
            ("스테이크가 얹은 스파이스 카레", "스테이크 카레", "스테이크가 올라간 스파이스 카레"),
            ("고기 투성이 중화소바", "중화소바", "고기 듬뿍 중화소바"),
            ("말차 라떼 시그널 음료", "말차 라떼", "말차 라떼 시그니처 음료"),
            ("우카츠 150g", "牛かつ150g", "규카츠 150g"),
            ("규우카츠 정식", "牛かつ定食", "규카츠 정식"),
            ("규카츠와 돈카츠", "牛かつ とんかつ", "규카츠와 돈카츠"),
        ]
        for text, source, expected in cases:
            with self.subTest(text, source=source):
                self.assertEqual(fix_typos(text, source), expected)

    def test_구글이_소리대로_적은_말을_바꾼다(self):
        data = {"summary": "생카키와 생우니가 인기입니다. 4.5★ (100) [0]", "places": [{
            "id": "a", "attribution": {"title": "가"}, "googleMapsLinks": {"placeUrl": "u"},
            "location": {"latitude": 1, "longitude": 1},
        }]}
        text = parse_places(data)[0]["description"]
        self.assertIn("생굴과 생우니", text)
        self.assertEqual(agent.pick_menus([{"name": "생굴", "korean": ""}], text), ["생굴"])

    def test_구글_낱말은_받침에_맞춰_조사를_바꾼다(self):
        self.assertEqual(fix_words("생카키가 좋다"), "생굴이 좋다")
        self.assertEqual(fix_words("십할 메밀소바가 좋다"), "메밀 100% 소바가 좋다")
        self.assertEqual(fix_words("일두 통째로 사들인"), "한 마리 통째로 사들인")

    def test_고친_낱말이_든_줄을_근거_없다고_빼지_않는다(self):
        cases = [
            ("와와규를 무한 리필로 즐기는 곳", "와규를 무한 리필로 즐기는 곳입니다.", "와규를 무한 리필로 즐기는 곳"),
            ("수제 중태면", "自家製中太麺을 쓰는 곳입니다.", "수제 중간 굵기 면"),
            ("십할 메밀소바가 시그니처", "十割そば가 시그니처인 곳입니다.", "메밀 100% 소바가 시그니처"),
            ("스테이크가 얹은 스파이스 카레", "스테이크를 얹은 스파이스 카레입니다.", "스테이크가 올라간 스파이스 카레"),
        ]
        for line, source, expected in cases:
            with self.subTest(line):
                self.assertEqual(agent.clean_lines([line], source), [expected])

    def test_깨진_번역은_보여주지_않는다(self):
        menus = [{"name": "濃厚そば", "korean": "쌌쓤한 소바"}]
        self.assertEqual(agent.pick_menus(menus, "濃厚そば"), ["濃厚そば"])

    def test_대기_정보를_따로_뽑아_준다(self):
        base = {**fake_places()[0], "no": 1, "food": "a", "topic": "a", "group": "인기", "distance_m": 1}
        self.assertIn("줄이 깁니다", agent.for_ai(base, 500)["대기·혼잡"][0])
        self.assertEqual(agent.for_ai({**base, "description": "맛있다."}, 500)["대기·혼잡"], "정보 없음")


class CardTest(unittest.TestCase):
    def chat(self, *responses, message="아부라소바"):
        self.llm = ScriptedLLM(call("search_restaurants", food="油そば", radius_m=500), *responses)
        now = datetime(2026, 12, 28, 15, 0, tzinfo=agent.JAPAN_TIME)
        with patch.object(agent, "find_places", fake_places), \
             patch.object(agent, "llm_with_tools", self.llm), \
             patch.object(agent, "japan_now", lambda: now):
            return agent.chat(str(uuid.uuid4()), message, PIN, 500)

    def test_찾던_음식을_팔지_않는_가게는_뺀다(self):
        cards = [{**CARDS[0], "fits_food": False}, CARDS[1], CARDS[2]]
        result = self.chat(call("write_cards", cards=cards, question="어느 쪽이 끌리세요?"))
        self.assertEqual([p["name"] for p in result["places"]], ["가짜 골목 소바", "가짜 새내기 멘"])

    def test_모두_다른_음식이면_알리게_한다(self):
        cards = [{**CARDS[0], "fits_food": False}]
        self.chat(call("write_cards", cards=cards), AIMessage("끝 [1]"))
        self.assertIn("모두 찾던 음식을 팔지 않는다", self.llm.received[-1][-1].text)

    def test_한_곳만_남으면_비교_질문을_하지_않는다(self):
        cards = [CARDS[0], {**CARDS[1], "fits_food": False}]
        result = self.chat(call("write_cards", cards=cards, question="어느 쪽?"), AIMessage("추천: 가 [1]"))
        self.assertNotIn("어느 쪽?", result["reply"])

    def test_근거_없는_차이는_카드에_남은_줄로_바꾼다(self):
        cards = [{**CARDS[0], "point": "미슐랭 선정"}, CARDS[1]]
        reply = self.chat(call("write_cards", cards=cards, question="어느 쪽?"))["reply"]
        self.assertNotIn("미슐랭", reply)
        self.assertIn("(1) 진한 간장 양념의 아부라소바 전문점", reply)

    def test_쓸_말이_없으면_코드가_아는_정보로_채운다(self):
        empty = {"fits_food": True, "point": "미슐랭 선정"}
        cards = [{**empty, "no": 1}, {**empty, "no": 2}, {**empty, "no": 3}]
        reply = self.chat(call("write_cards", cards=cards, question="어느 쪽?"))["reply"]
        self.assertIn("(1) 다음 날 오전 4시까지 영업", reply)
        self.assertNotIn("가짜", reply)  # 가게 이름만 나오지 않는다
        self.assertRegex(reply, r"\(3\) .+")

    def test_거리를_비교한_이유는_뺀다(self):
        reply = self.chat(AIMessage("추천: 가 [1]\n- 가장 가까워요\n- 토핑이 많아요"))["reply"]
        self.assertNotIn("가까워요", reply)
        self.assertIn("토핑이 많아요", reply)

    def test_연말연시_정보가_없으면_확인이_필요하다고_적는다(self):
        cards = [CARDS[0], CARDS[1]]
        result = self.chat(call("write_cards", cards=cards, visit_date="2027-01-01"), AIMessage("[1] [2]"))
        self.assertEqual([p["hours"] for p in result["places"]], [
            "1월 1일(금) 휴무",
            "1월 1일(금) 확인 필요 (평소 오전 11시 30분~오후 2시, 오후 5시~오후 9시)",
        ])
