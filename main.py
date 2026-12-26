import os

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()
API_KEY = os.environ["GOOGLE_MAPS_API_KEY"]
URL = "https://mapstools.googleapis.com/v1:searchText"

app = FastAPI()


@app.get("/search")
def search(area: str, food: str):
    response = httpx.post(
        URL,
        headers={"X-Goog-Api-Key": API_KEY},
        json={"textQuery": f"{area} {food}", "languageCode": "ko"},
        timeout=30,
    )
    return response.json()