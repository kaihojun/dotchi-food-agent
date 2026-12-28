import unittest
from datetime import date, datetime

from hours import describe, open_status, parse_hours, special_days, times_on

# 2026-12-27에 구글이 실제로 준 영업시간 형식 세 가지. 가게 정보는 뺐다.
LATE = "(4.3★ (100) · 주소 · ¥1000-2000 · Mon-Sat: 11AM-4AM; Sun: 11AM-10PM [Exception] 2027-01-01 to 2027-01-03: Closed) 은(는) 가게"
ALWAYS = "(4.3★ (100) · Mon-Sun: Open 24 hours [Exception] 2026-12-31: 12AM-10PM; 2027-01-01: 11AM-10PM; 2027-01-02: 11AM-12AM) 은(는)"
NORMAL = "(4.6★ (100) · Mon-Sun: 10AM-11PM [Exception] 2026-12-31: 10AM-3PM; 2027-01-01: Closed) 가게"
# 2026-12-28에 추가로 본 형식: 가게 이름과 주방 시간, 여러 번 나오는 [Exception], AM/PM 생략
KITCHEN = "(4.4★ (100) · [가게 이름] Mon-Sun: 10AM-10PM [Exception] 2026-12-31: 10AM-6:30PM; 2027-01-01: Closed / [Kitchen] Mon-Sun: 10:30AM-9:30PM) 가게"
REPEAT = "(4.1★ (100) · Mon-Sun: 11:30AM-3PM, 5:30-9:30PM [Exception] 2026-12-29 to 2026-12-30: 11:30AM-3PM, 5:30-8PM [Exception] 2027-01-01 to 2027-01-02: Closed; 2027-01-03: 11:30AM-3PM, 5:30-9PM) 가게"
NOON = "(4.5★ (100) · Mon-Fri: 12-2:30PM, 6-10:30PM; Sat-Sun: 6:30-10:30AM) 가게"
BREAK = "(4.0★ (10) · Mon, Wed-Fri: 11:30AM-2PM, 5PM-9PM; Tue: Closed) 가게"


def at(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M")


class ReadTest(unittest.TestCase):
    def test_날짜별_영업시간(self):
        cases = [
            (LATE, "2026-12-28", "오전 11시~다음 날 오전 4시"),
            (LATE, "2026-12-27", "오전 11시~오후 10시"),
            (LATE, "2027-01-02", "휴무"),
            (LATE, "2027-01-04", "오전 11시~다음 날 오전 4시"),
            (ALWAYS, "2026-12-28", "24시간 영업"),
            (ALWAYS, "2026-12-31", "오전 0시~오후 10시"),
            (ALWAYS, "2027-01-02", "오전 11시~밤 12시"),
            (NORMAL, "2026-12-31", "오전 10시~오후 3시"),
            (KITCHEN, "2026-12-28", "오전 10시~오후 10시"),
            (KITCHEN, "2026-12-31", "오전 10시~오후 6시 30분"),
            (REPEAT, "2026-12-30", "오전 11시 30분~오후 3시, 오후 5시 30분~오후 8시"),
            (REPEAT, "2027-01-02", "휴무"),
            (NOON, "2026-12-28", "오후 12시~오후 2시 30분, 오후 6시~오후 10시 30분"),
            (NOON, "2027-01-02", "오전 6시 30분~오전 10시 30분"),
            (BREAK, "2026-12-28", "오전 11시 30분~오후 2시, 오후 5시~오후 9시"),
            (BREAK, "2026-12-29", "휴무"),
            (BREAK, "2027-01-02", None),  # 토요일은 적혀 있지 않다
        ]
        for text, day, expected in cases:
            with self.subTest(text=text[:40], day=day):
                hours = parse_hours(text)
                self.assertIsNotNone(hours)
                self.assertEqual(describe(times_on(hours, date.fromisoformat(day))), expected)

    def test_모르는_형식은_추측하지_않는다(self):
        for text in [
            "",
            "매일 오전 11시에 엽니다",
            "(Sunshine City 1F · ¥1000-2000) 가게",
            "(Mon-Sun: 5-10) 가게",
            "(Mon-Sun: 25AM-10PM) 가게",
            "(Mon-Sat: 11AM-10PM; Sun: By appointment) 가게",
            "(Mon-Sun: 11AM-10PM [Exception] 2026-13-99: Closed) 가게",
        ]:
            with self.subTest(text):
                self.assertIsNone(parse_hours(text))


class StatusTest(unittest.TestCase):
    def test_영업_상태(self):
        cases = [
            (LATE, "2026-12-28 11:00", "영업 중"),
            (LATE, "2026-12-29 03:59", "영업 중"),  # 월요일 영업이 화요일 새벽까지
            (LATE, "2026-12-29 04:00", "영업 전"),
            (LATE, "2026-12-28 02:00", "영업 전"),  # 일요일은 밤 10시에 끝났다
            (LATE, "2026-12-27 22:00", "영업 종료"),
            (LATE, "2027-01-01 03:00", "영업 중"),  # 휴무일이지만 전날 영업이 이어짐
            (LATE, "2027-01-01 12:00", "휴무"),
            (ALWAYS, "2026-12-30 03:00", "영업 중"),
            (ALWAYS, "2026-12-31 22:00", "영업 종료"),
            (BREAK, "2026-12-28 15:00", "쉬는 시간"),
            (BREAK, "2027-01-02 12:00", None),
            ("", "2026-12-28 12:00", None),
        ]
        for text, now, expected in cases:
            with self.subTest(text=text[:40], now=now):
                self.assertEqual(open_status(parse_hours(text), at(now)), expected)


class SpecialDaysTest(unittest.TestCase):
    def test_7일_안의_특별_영업일을_묶는다(self):
        self.assertEqual(
            special_days(parse_hours(LATE), date(2026, 12, 28)),
            ["1월 1일(금)~1월 3일(일) 휴무"],
        )
        self.assertEqual(
            special_days(parse_hours(NORMAL), date(2026, 12, 28)),
            ["12월 31일(목) 오전 10시~오후 3시", "1월 1일(금) 휴무"],
        )

    def test_멀거나_모르면_비운다(self):
        self.assertEqual(special_days(parse_hours(LATE), date(2026, 12, 1)), [])
        self.assertEqual(special_days(None, date(2026, 12, 28)), [])


if __name__ == "__main__":
    unittest.main()
