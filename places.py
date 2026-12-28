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


def find_places(food: str, pin: dict, radius_m: int) -> list[dict]:
    """핀 주변의 실제 가게를 구글에서 찾는다."""
    response = httpx.post(
        URL,
        headers={"X-Goog-Api-Key": os.environ["GOOGLE_MAPS_API_KEY"]},
        json={
            "textQuery": f"{food} レストラン",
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


HOMEPAGE = re.compile(r"https?://([^/\s?#·)]+)")
# 여러 가게가 함께 쓰는 주소. 같아도 같은 체인이 아니다
SHARED_SITES = {
    # 예약, 맛집 소개
    "tabelog.com", "hotpepper.jp", "owst.jp", "gnavi.co.jp", "gorp.jp", "retty.me",
    "dinii.jp", "tablecheck.com", "favy.jp", "japan-food.guide",
    # SNS, 링크 모음, 홈페이지 제작
    "instagram.com", "facebook.com", "x.com", "twitter.com", "line.me", "lin.ee",
    "linktr.ee", "lit.link", "ameblo.jp", "google.com", "goo.gl", "wixsite.com",
    "jimdofree.com", "studio.site",
    # 여러 브랜드를 운영하는 회사
    "gardengroup.co.jp", "odakyu-restaurant.jp", "jrfs.co.jp", "testajapan.com",
    "kichiri.co.jp",
}


def find_chain(description: str) -> str | None:
    """홈페이지 주소로 체인을 구분한다. 지점 이름이 영문과 일본어로 달라도 주소는 같다."""
    match = HOMEPAGE.search(description)
    if not match:
        return None
    parts = match[1].lower().split(":")[0].split(".")
    # shop.example.com → example.com, www.example.co.jp → example.co.jp
    is_jp = len(parts) > 2 and parts[-1] == "jp" and parts[-2] in {"co", "ne", "or", "gr"}
    site = ".".join(parts[-3 if is_jp else -2:])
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
            "description": re.sub(r"\s*\[\d+\]", "", description),
            "lat": place["location"]["latitude"],
            "lng": place["location"]["longitude"],
            "url": links["placeUrl"],
            "reviews_url": links.get("reviewsUrl", links["placeUrl"]),
        })
    return result
