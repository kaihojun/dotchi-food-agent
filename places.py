import os
import re

import httpx
from dotenv import load_dotenv

load_dotenv()

URL = "https://mapstools.googleapis.com/v1:searchText"
RATING = re.compile(r"(\d(?:\.\d)?)★\s*\(([\d,]+)\)")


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


def parse_places(data: dict) -> list[dict]:
    """구글 응답을 agent가 쓰기 쉬운 목록으로 바꾼다."""
    paragraphs = data.get("summary", "").split("\n\n")
    result = []

    for index, place in enumerate(data.get("places", [])):
        # 요약에서 이 가게 번호([0], [1]...)가 붙은 문단을 찾는다
        description = next((p for p in paragraphs if f"[{index}]" in p), "")
        rating = RATING.search(description)
        result.append({
            "id": place["id"],
            "name": place["attribution"]["title"].removesuffix(" - Google Maps"),
            "rating": float(rating[1]) if rating else None,
            "reviews": int(rating[2].replace(",", "")) if rating else None,
            "description": re.sub(r"\s*\[\d+\]", "", description),
            "lat": place["location"]["latitude"],
            "lng": place["location"]["longitude"],
            "url": place["googleMapsLinks"]["placeUrl"],
        })
    return result
