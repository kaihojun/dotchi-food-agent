import os
import re

import httpx
from dotenv import load_dotenv

from hours import parse_hours

load_dotenv()

URL = "https://mapstools.googleapis.com/v1:searchText"
RATING = re.compile(r"(\d(?:\.\d)?)★\s*\(([\d,]+)\)")

# "1,000~2,000엔", "¥1,000-2,000"처럼 범위로 적힌 가격만 찾는다.
# "토핑 100엔" 같은 메뉴 하나의 가격을 가게 금액으로 잘못 쓰지 않기 위해서다.
NUMBER = r"(\d{1,3}(?:,\d{3})+|\d+)"
DASH = r"\s*[~〜∼～\-–—]\s*"
PRICES = [
    re.compile(rf"[¥￥]\s*{NUMBER}{DASH}[¥￥]?\s*{NUMBER}"),
    re.compile(rf"{NUMBER}\s*(?:엔|円)?{DASH}{NUMBER}\s*(?:엔|円|JPY)"),
]


def find_places(food: str, pin: dict, radius_m: int, cafe: bool = False) -> list[dict]:
    """핀 주변의 실제 가게를 구글에서 찾는다."""
    # 카페나 디저트에 "레스토랑"을 붙이면 식당이 섞이므로 음식 이름만 쓴다
    query = food if cafe else f"{food} レストラン"
    response = httpx.post(
        URL,
        headers={"X-Goog-Api-Key": os.environ["GOOGLE_MAPS_API_KEY"]},
        json={
            "textQuery": query,
            "languageCode": "ko",
            "regionCode": "JP",
            "pageSize": 10,
            "includeExtendedDetails": True,
            "locationBias": {
                "circle": {
                    "center": {"latitude": pin["lat"], "longitude": pin["lng"]},
                    "radiusMeters": radius_m,
                }
            },
        },
        timeout=30,
    )
    if response.is_error:
        raise RuntimeError(f"구글 검색 실패 {response.status_code}: {response.text}")
    return parse_places(response.json())


def find_location(name: str) -> dict | None:
    """역이나 동네 이름으로 위치를 찾는다. 일본에서 못 찾으면 None."""
    response = httpx.post(
        URL,
        headers={"X-Goog-Api-Key": os.environ["GOOGLE_MAPS_API_KEY"]},
        json={"textQuery": name, "languageCode": "ko", "regionCode": "JP", "pageSize": 1},
        timeout=30,
    )
    if response.is_error:
        raise RuntimeError(f"구글 위치 찾기 실패 {response.status_code}: {response.text}")
    places = parse_places(response.json())
    if not places or not (20 <= places[0]["lat"] <= 46 and 122 <= places[0]["lng"] <= 154):
        return None
    return {key: places[0][key] for key in ("name", "lat", "lng")}


WEB_URL = re.compile(r"https?://([^/\s?#·)]+)[^\s·)]*")
# 가게 홈페이지가 아닌 곳. 화면에 어디로 가는 링크인지 보여준다
SITE_LABELS = {
    "tabelog.com": "타베로그",
    "hotpepper.jp": "핫페퍼", "owst.jp": "핫페퍼",
    "tablecheck.com": "예약 페이지", "dinii.jp": "예약 페이지",
    "gnavi.co.jp": "맛집 사이트", "gorp.jp": "맛집 사이트", "retty.me": "맛집 사이트",
    "favy.jp": "맛집 사이트", "japan-food.guide": "맛집 사이트",
    "instagram.com": "인스타그램", "facebook.com": "페이스북",
    "x.com": "X", "twitter.com": "X", "line.me": "라인", "lin.ee": "라인",
    "linktr.ee": "링크 모음", "lit.link": "링크 모음",
    "google.com": "구글", "goo.gl": "구글",
}
# 앞에 있을수록 먼저 보여준다. 여기 없는 종류는 그다음이다
SITE_ORDER = ["홈페이지", "타베로그", "핫페퍼"]
# 여러 가게가 함께 쓰는 주소. 같아도 같은 체인이 아니다
SHARED_SITES = {
    *SITE_LABELS,
    # 블로그, 홈페이지 제작
    "ameblo.jp", "wixsite.com", "jimdofree.com", "studio.site",
    # 여러 브랜드를 운영하는 회사
    "gardengroup.co.jp", "odakyu-restaurant.jp", "jrfs.co.jp", "testajapan.com",
    "kichiri.co.jp",
}


def site_name(host: str) -> str:
    """shop.example.com → example.com, www.example.co.jp → example.co.jp"""
    parts = host.lower().split(":")[0].split(".")
    is_jp = len(parts) > 2 and parts[-1] == "jp" and parts[-2] in {"co", "ne", "or", "gr"}
    return ".".join(parts[-3 if is_jp else -2:])


def find_site(description: str) -> dict | None:
    """가게가 구글에 올린 주소와 그 종류를 찾는다. 여러 개면 SITE_ORDER가 앞선 것을 쓴다."""
    sites = [
        {"url": match[0], "label": SITE_LABELS.get(site_name(match[1]), "홈페이지")}
        for match in WEB_URL.finditer(description)
    ]

    def order(site: dict) -> int:
        label = site["label"]
        return SITE_ORDER.index(label) if label in SITE_ORDER else len(SITE_ORDER)

    return min(sites, key=order, default=None)


def find_chain(description: str) -> str | None:
    """홈페이지 주소로 체인을 구분한다. 지점 이름이 영문과 일본어로 달라도 주소는 같다."""
    match = WEB_URL.search(description)
    site = site_name(match[1]) if match else None
    return None if site in SHARED_SITES else site


def find_price(description: str) -> str | None:
    """가게 설명에서 가격 범위를 찾는다. 없으면 None."""
    if match := re.search(rf"[¥￥]\s*{NUMBER}\+", description):
        return f"{int(match[1].replace(',', '')):,}엔 이상"
    for pattern in PRICES:
        if match := pattern.search(description):
            low, high = (int(n.replace(",", "")) for n in match.groups())
            return f"{low:,}~{high:,}엔" if low > 1 else f"{high:,}엔 이하"
    return None


# 구글 설명이 일본어를 소리 나는 대로만 옮긴 말. 처음 읽을 때 바꿔야 AI와 카드가 같은 말을 쓴다
GOOGLE_WORDS = {"생카키": "생굴", "십할 메밀소바": "메밀 100% 소바", "일두 통째로": "한 마리 통째로"}
# 받침이 없던 말이 받침 있는 말로 바뀌면 뒤의 조사도 맞춘다
PARTICLES = {"와": "과", "가": "이", "는": "은", "를": "을"}


def fix_words(text: str) -> str:
    for wrong, right in GOOGLE_WORDS.items():
        ends_closed = (ord(right[-1]) - ord("가")) % 28 != 0  # 받침으로 끝나는지
        text = re.sub(
            rf"{wrong}([와가는를](?![가-힣]))?",
            lambda m: right + ((PARTICLES.get(m[1]) if ends_closed else m[1]) or ""), text,
        )
    return text


def parse_places(data: dict) -> list[dict]:
    """구글 응답을 agent가 쓰기 쉬운 목록으로 바꾼다."""
    paragraphs = data.get("summary", "").split("\n\n")
    result = []

    for index, place in enumerate(data.get("places", [])):
        # 요약에서 이 가게 번호([0], [1]...)가 붙은 문단을 찾는다
        description = next((p for p in paragraphs if f"[{index}]" in p), "")
        rating = RATING.search(description)
        links = place["googleMapsLinks"]
        result.append({
            "id": place["id"],
            "name": place["attribution"]["title"].removesuffix(" - Google Maps"),
            "rating": float(rating[1]) if rating else None,
            "reviews": int(rating[2].replace(",", "")) if rating else None,
            "price": find_price(description),
            "hours": parse_hours(description),
            "chain": find_chain(description),
            "site": find_site(description),
            "description": fix_words(re.sub(r"\s*\[\d+\]", "", description)),
            "lat": place["location"]["latitude"],
            "lng": place["location"]["longitude"],
            "url": links["placeUrl"],
            "reviews_url": links.get("reviewsUrl", links["placeUrl"]),
        })
    return result
