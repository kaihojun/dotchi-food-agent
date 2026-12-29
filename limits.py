"""하루 사용량을 세고, 정한 양을 넘으면 새 메시지를 받지 않는다. 누구나 쓸 수 있는 곳에 올려도 요금이 정한 만큼만 나오게 한다.

서버를 한 대, 프로세스 하나로 켤 때만 맞다. 여러 개로 켜면 저마다 따로 센다.
"""
import ipaddress
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock

from dotenv import load_dotenv

load_dotenv()

DAILY_AI_USD = float(os.getenv("DAILY_AI_USD", "0.5"))  # 하루에 쓸 AI 요금
DAILY_SEARCHES = int(os.getenv("DAILY_SEARCHES", "140"))  # 하루에 부를 구글 검색. 구글 쪽 한도(150)보다 작게 둔다
DAILY_PER_VISITOR = int(os.getenv("DAILY_PER_VISITOR", "30"))  # 방문자 한 명이 하루에 보낼 메시지
# Claude Haiku 5.5의 100만 토큰당 달러 (2026-12 기준). 캐시 읽기, 캐시 쓰기, 새 입력, 출력
PRICE = {"read": 0.01, "write": 0.125, "input": 0.10, "output": 0.50}
SEOUL = timezone(timedelta(hours=9))


class LimitReached(Exception):
    """하루 사용량을 다 썼다. 글은 화면에 그대로 보여준다."""


def ai_cost(usage: dict) -> float:
    """토큰 수로 AI 요금을 계산한다."""
    details = usage.get("input_token_details") or {}
    read = details.get("cache_read") or 0
    write = (details.get("cache_creation") or 0) + (details.get("ephemeral_5m_input_tokens") or 0)
    fresh = usage["input_tokens"] - read - write
    return (
        read * PRICE["read"] + write * PRICE["write"]
        + fresh * PRICE["input"] + usage["output_tokens"] * PRICE["output"]
    ) / 1_000_000


def visitor_key(host: str) -> str:
    """IPv6는 한 사람이 주소를 수없이 바꿀 수 있어서 앞부분만 본다."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return host


class DailyUsage:
    """오늘 쓴 양. 한국 시각 자정에 0으로 돌아간다."""

    def __init__(self):
        self._lock = Lock()
        self._path: Path | None = None
        self._reset(self._today())

    @staticmethod
    def _today() -> str:
        return str(datetime.now(SEOUL).date())

    def _reset(self, day: str):
        self.day, self.usd, self.searches = day, 0.0, 0
        self._visitors: dict[str, int] = {}  # 접속 주소가 들어 있어 파일에 적지 않는다

    def _roll(self):
        if (today := self._today()) != self.day:
            self._reset(today)

    def _save(self):
        if not self._path:
            return
        try:
            draft = self._path.with_suffix(".tmp")
            draft.write_text(json.dumps({"day": self.day, "usd": self.usd, "searches": self.searches}))
            draft.replace(self._path)  # 쓰다가 꺼져도 깨진 파일이 남지 않는다
        except OSError:
            logging.exception("사용량을 파일에 적지 못함")

    def open(self, path: str):
        """서버를 다시 켜도 이어서 세도록 파일에 적는다. 시험할 때는 부르지 않아 메모리에만 센다."""
        with self._lock:
            self._path = Path(path)
            try:
                saved = json.loads(self._path.read_text())
                if saved["day"] == self._today():
                    self.day, self.usd, self.searches = saved["day"], float(saved["usd"]), int(saved["searches"])
            except FileNotFoundError:
                pass
            except (ValueError, KeyError, TypeError):
                logging.warning("사용량 파일을 읽지 못해 0부터 센다")

    def start_message(self, host: str):
        """새 메시지를 받아도 되는지 보고 센다. 한도를 넘었으면 LimitReached를 낸다."""
        key = visitor_key(host)
        with self._lock:
            self._roll()
            if self.usd >= DAILY_AI_USD or self.searches >= DAILY_SEARCHES:
                raise LimitReached("오늘 준비한 사용량을 모두 썼어요. 내일 다시 찾아 주세요.")
            if self._visitors.get(key, 0) >= DAILY_PER_VISITOR:
                raise LimitReached(f"하루에 {DAILY_PER_VISITOR}번까지 물어볼 수 있어요. 내일 다시 찾아 주세요.")
            self._visitors[key] = self._visitors.get(key, 0) + 1

    def add_ai(self, usage: dict | None):
        if usage:
            with self._lock:
                self._roll()
                self.usd += ai_cost(usage)
                self._save()

    def add_search(self):
        with self._lock:
            self._roll()
            self.searches += 1
            self._save()


USAGE = DailyUsage()
