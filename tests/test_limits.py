"""하루 사용량을 넘으면 AI와 구글을 부르지 않는지 확인한다."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import limits
import main
from limits import DailyUsage, LimitReached, visitor_key

TOKENS = {"input_tokens": 1_000_000, "output_tokens": 0, "total_tokens": 1_000_000}  # $0.10
BODY = {"thread_id": "t", "message": "라멘", "pin": {"lat": 35, "lng": 139}, "radius": 500}


class UsageTest(unittest.TestCase):
    def setUp(self):
        self.usage = DailyUsage()

    def test_AI_요금이_한도에_닿으면_막는다(self):
        with patch.object(limits, "DAILY_AI_USD", 0.15):
            self.usage.add_ai(TOKENS)
            self.usage.start_message("a")
            self.usage.add_ai(TOKENS)
            with self.assertRaises(LimitReached):
                self.usage.start_message("b")

    def test_구글_검색이_한도에_닿으면_막는다(self):
        with patch.object(limits, "DAILY_SEARCHES", 1):
            self.usage.start_message("a")
            self.usage.add_search()
            with self.assertRaises(LimitReached):
                self.usage.start_message("a")

    def test_한_방문자의_한도는_다른_방문자를_막지_않는다(self):
        with patch.object(limits, "DAILY_PER_VISITOR", 2):
            self.usage.start_message("1.1.1.1")
            self.usage.start_message("1.1.1.1")
            with self.assertRaisesRegex(LimitReached, "2번까지"):
                self.usage.start_message("1.1.1.1")
            self.usage.start_message("2.2.2.2")

    def test_날이_바뀌면_다시_쓸_수_있다(self):
        with patch.object(limits, "DAILY_SEARCHES", 1):
            self.usage.add_search()
            with patch.object(DailyUsage, "_today", staticmethod(lambda: "2999-01-01")):
                self.usage.start_message("a")

    def test_서버를_다시_켜도_이어서_센다(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "usage.json"
            self.usage.open(str(path))
            self.usage.start_message("203.0.113.7")
            self.usage.add_ai(TOKENS)
            self.usage.add_search()
            self.assertNotIn("203.0.113.7", path.read_text())  # 접속 주소는 남기지 않는다
            again = DailyUsage()
            again.open(str(path))
            self.assertAlmostEqual(again.usd, 0.1)
            self.assertEqual(again.searches, 1)
            path.write_text("{깨진 파일", encoding="utf-8")
            broken = DailyUsage()
            with self.assertLogs(level="WARNING"):
                broken.open(str(path))
            self.assertEqual(broken.searches, 0)

    def test_IPv6는_앞부분이_같으면_한_사람으로_본다(self):
        self.assertEqual(visitor_key("2001:db8::1"), visitor_key("2001:db8::2"))
        self.assertNotEqual(visitor_key("1.1.1.1"), visitor_key("1.1.1.2"))


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)  # with로 열지 않아 사용량 파일을 만들지 않는다
        patcher = patch.object(main, "USAGE", DailyUsage())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_한도를_넘으면_AI를_부르지_않고_이유를_알린다(self):
        with patch.object(limits, "DAILY_PER_VISITOR", 1), \
             patch.object(main, "chat", return_value={"reply": "네"}) as chat:
            self.assertEqual(self.client.post("/chat", json=BODY).status_code, 200)
            response = self.client.post("/chat", json=BODY)
        self.assertEqual(response.status_code, 429)
        self.assertIn("내일 다시", response.json()["detail"])
        self.assertEqual(chat.call_count, 1)

    def test_연습용_검색_주소는_없다(self):
        self.assertEqual(self.client.get("/search?area=a&food=b").status_code, 404)

    def test_허락한_주소의_화면만_쓸_수_있다(self):
        for origin, allowed in [("http://localhost:3000", "http://localhost:3000"), ("https://evil.example", None)]:
            with self.subTest(origin):
                response = self.client.post("/hours", json={"thread_id": "x"}, headers={"Origin": origin})
                self.assertEqual(response.headers.get("access-control-allow-origin"), allowed)
