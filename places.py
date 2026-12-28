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


def find_price(description: str) -> str | None:
    """가게 설명에서 가격 범위를 찾는다. 없으면 None."""
    for pattern in PRICES:
        if match := pattern.search(description):
            low, high = (int(n.replace(",", "")) for n in match.groups())
            return f"{low:,}~{high:,}엔"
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
            "description": re.sub(r"\s*\[\d+\]", "", description),
            "lat": place["location"]["latitude"],
            "lng": place["location"]["longitude"],
            "url": links["placeUrl"],
            "reviews_url": links.get("reviewsUrl", links["placeUrl"]),
        })
    return result
