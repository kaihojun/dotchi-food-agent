import logging
import os
from typing import Annotated, Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, StringConstraints

from agent import chat

load_dotenv()
API_KEY = os.environ["GOOGLE_MAPS_API_KEY"]
URL = "https://mapstools.googleapis.com/v1:searchText"

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Pin(BaseModel):
    lat: float
    lng: float


class Choice(BaseModel):
    """첫 질문에서 누른 버튼"""

    group: Literal["인기", "숨은", "전체"]
    open_only: bool = False


class ChatRequest(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    # 긴 글로 AI 요금이 커지는 것을 막는다
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]
    pin: Pin
    radius: int = Field(gt=0, le=2000)
    choice: Choice | None = None


@app.post("/chat")
def chat_api(request: ChatRequest):
    try:
        return chat(
            request.thread_id,
            request.message,
            request.pin.model_dump(),
            request.radius,
            request.choice.model_dump() if request.choice else None,
        )
    except Exception:
        logging.exception("agent 실행 실패")
        raise HTTPException(status_code=503, detail="AI 응답에 실패했습니다.")


@app.get("/search")
def search(area: str, food: str):
    response = httpx.post(
        URL,
        headers={"X-Goog-Api-Key": API_KEY},
        json={"textQuery": f"{area} {food}", "languageCode": "ko"},
        timeout=30,
    )
    return response.json()
