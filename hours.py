"""구글 가게 설명에 적힌 영업시간을 읽는다. AI를 쓰지 않는다.

읽는 형식:
  Mon-Sat: 11AM-4AM; Sun: 11AM-10PM [Exception] 2027-01-01 to 2027-01-03: Closed
  [가게 이름] Mon-Sun: 11:30AM-3PM, 5-10PM / [Kitchen] Mon-Sun: 11:30AM-9PM

시각은 그날 0시부터 센 분으로 다룬다. 다음 날로 넘어가면 1440분보다 커진다.
(오전 11시~다음 날 오전 4시 = [660, 1680])
"""
import re
from datetime import date, datetime, timedelta

DAY = 1440
NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAYS = "월화수목금토일"

_DAY = rf"(?:{'|'.join(NAMES)})"
_DASH = r"\s*[-–—]\s*"
_DATE = r"\d{4}-\d{2}-\d{2}"
# 주소의 "Sunshine City" 같은 글과 헷갈리지 않게 요일 뒤에 콜론이 있는 곳만 찾는다
SCHEDULE = re.compile(rf"\b({_DAY}(?:(?:{_DASH}|\s*,\s*){_DAY})*:[^()]*)\)")
TIME = r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)"
# "5-10PM"처럼 앞의 AM/PM을 생략하면 뒤와 같다는 뜻이다
TIME_RANGE = re.compile(rf"{TIME}?{_DASH}{TIME}")


def _minutes(hour: str, minute: str | None, half: str) -> int:
    if not 1 <= int(hour) <= 12 or int(minute or 0) > 59:
        raise ValueError("없는 시각")
    return (int(hour) % 12 + (12 if half == "PM" else 0)) * 60 + int(minute or 0)


def _read_times(text: str) -> list[list[int]]:
    """"11AM-2PM, 5PM-1AM"을 [[660, 840], [1020, 1500]]으로 바꾼다. 휴무는 []."""
    text = re.sub(r"\s+", " ", text).strip()
    if text == "Closed":
        return []
    if text == "Open 24 hours":
        return [[0, DAY]]
    times = []
    for part in text.split(","):
        match = TIME_RANGE.fullmatch(part.strip())
        if not match:
            raise ValueError(f"모르는 시간 형식: {part}")
        hour, minute, half, *end_time = match.groups()
        start, end = _minutes(hour, minute, half or end_time[2]), _minutes(*end_time)
        times.append([start, end if end > start else end + DAY])
    return sorted(times)


def _read_days(text: str) -> list[int]:
    """"Mon-Wed, Fri"를 [0, 1, 2, 4]로 바꾼다."""
    days = []
    for part in text.split(","):
        ends = [NAMES.index(name) for name in re.split(_DASH, part.strip())]
        first, last = ends[0], ends[-1]
        days += [(first + i) % 7 for i in range((last - first) % 7 + 1)]
    return days


def _read_dates(text: str) -> list[str]:
    """"2027-01-01 to 2027-01-03"을 날짜 세 개로 바꾼다."""
    found = [date.fromisoformat(d) for d in re.findall(_DATE, text)]
    days = (found[-1] - found[0]).days
    if not 0 <= days <= 60:
        raise ValueError("날짜 범위가 이상함")
    return [str(found[0] + timedelta(i)) for i in range(days + 1)]


def parse_hours(description: str) -> dict | None:
    """가게 설명에서 영업시간을 읽는다.

    하나라도 모르는 형식이 있으면 None을 돌려준다.
    일부만 맞는 영업시간보다 "정보 없음"이 낫기 때문이다.
    """
    match = SCHEDULE.search(description)
    if not match:
        return None
    # 첫 묶음이 가게 영업시간이고, 뒤에는 주방이나 입장 시간이 따로 붙는다
    store_hours = re.split(r"\s/\s*\[", match[1])[0]
    # [Exception]은 여러 번 나올 수 있다
    weekly_text, *exception_texts = store_hours.split("[Exception]")
    exception_text = ";".join(exception_texts)
    weekly, exceptions = {}, {}
    try:
        for entry in filter(str.strip, weekly_text.split(";")):
            days, times = entry.split(":", 1)
            for day in _read_days(days):
                weekly[str(day)] = _read_times(times)
        for entry in filter(str.strip, exception_text.split(";")):
            dates, times = entry.split(":", 1)
            for day in _read_dates(dates):
                exceptions[day] = _read_times(times)
    except (ValueError, IndexError):
        return None
    return {"weekly": weekly, "exceptions": exceptions}


def times_on(hours: dict | None, day: date) -> list[list[int]] | None:
    """그 날짜의 영업시간. 휴무는 [], 모르면 None."""
    if hours is None:
        return None
    if str(day) in hours["exceptions"]:
        return hours["exceptions"][str(day)]
    return hours["weekly"].get(str(day.weekday()))


def open_status(hours: dict | None, now: datetime) -> str | None:
    """지금 영업 상태. 모르면 None."""
    today = times_on(hours, now.date())
    yesterday = times_on(hours, now.date() - timedelta(1)) or []
    minute = now.hour * 60 + now.minute

    # 어제 시작해 새벽까지 이어지는 영업도 "영업 중"이다
    if any(minute < end - DAY for _, end in yesterday):
        return "영업 중"
    if today is None:
        return None
    if any(start <= minute < end for start, end in today):
        return "영업 중"
    if not today:
        return "휴무"
    if minute < today[0][0]:
        return "영업 전"
    if minute < today[-1][0]:
        return "쉬는 시간"
    return "영업 종료"


def _clock(minute: int) -> str:
    if minute == DAY:
        return "밤 12시"
    next_day = "다음 날 " if minute > DAY else ""
    hour, rest = divmod(minute % DAY, 60)
    text = f"{'오전' if hour < 12 else '오후'} {hour if hour <= 12 else hour - 12}시"
    return next_day + text + (f" {rest}분" if rest else "")


def describe(times: list[list[int]] | None) -> str | None:
    """영업시간을 한국어로 쓴다."""
    if times is None:
        return None
    if not times:
        return "휴무"
    if times == [[0, DAY]]:
        return "24시간 영업"
    return ", ".join(f"{_clock(start)}~{_clock(end)}" for start, end in times)


def late_close(times: list[list[int]] | None) -> str | None:
    """밤 11시 이후까지 여는 가게면 언제까지인지 쓴다."""
    if not times or times[-1][1] < 23 * 60:
        return None
    return "24시간 영업" if times == [[0, DAY]] else f"{_clock(times[-1][1])}까지 영업"


def date_label(day: date) -> str:
    return f"{day.month}월 {day.day}일({WEEKDAYS[day.weekday()]})"


def special_days(hours: dict | None, today: date) -> list[str]:
    """내일부터 7일 안에 평소와 다르게 영업하는 날. 이어지는 날은 묶는다."""
    groups = []
    for day in (today + timedelta(i) for i in range(1, 8)):
        if hours is None or str(day) not in hours["exceptions"]:
            continue
        times = hours["exceptions"][str(day)]
        if times == hours["weekly"].get(str(day.weekday())):
            continue
        text = describe(times)
        if groups and groups[-1][2] == text and groups[-1][1] == day - timedelta(1):
            groups[-1][1] = day
        else:
            groups.append([day, day, text])
    return [
        f"{date_label(first)}{'' if first == last else '~' + date_label(last)} {text}"
        for first, last, text in groups
    ]
