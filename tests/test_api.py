import unittest

from pydantic import ValidationError

from main import ChatRequest


def request(message, thread_id="t"):
    return ChatRequest(
        thread_id=thread_id, message=message, pin={"lat": 35, "lng": 139}, radius=500
    )


class LengthTest(unittest.TestCase):
    def test_500자까지_받고_앞뒤_빈칸은_뺀다(self):
        self.assertEqual(request("  라멘 ").message, "라멘")
        self.assertEqual(len(request("가" * 500).message), 500)

    def test_빈_글과_긴_글은_거절한다(self):
        for message in ("", "   ", "가" * 501):
            with self.subTest(length=len(message)), self.assertRaises(ValidationError):
                request(message)

    def test_대화_번호가_없거나_너무_길면_거절한다(self):
        for thread_id in ("", "a" * 101):
            with self.subTest(length=len(thread_id)), self.assertRaises(ValidationError):
                request("라멘", thread_id)
