import logging
import os
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, StringConstraints

from agent import chat, hours_on
from limits import USAGE, LimitReached

load_dotenv()
logging.basicConfig()  # agent의 단계별 시간이 서버 기록에 나오게 한다
# 화면을 여는 주소. 배포하면 그 주소를 쉼표로 이어 적는다
ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if origin.strip()
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    if path := os.getenv("USAGE_FILE", "usage.json"):
        USAGE.open(path)
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


class Pin(BaseModel):
    lat: float
    lng: float


class Choice(BaseModel):
    """질문에서 누른 버튼. 첫 질문이면 group, 좁히는 질문이면 option이 온다"""

    group: Literal["인기", "숨은", "전체"] | None = None
    open_only: bool = False
    option: int | None = Field(default=None, ge=0, le=10)  # 선택지의 id. 0은 "골라 주세요"


class ChatRequest(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    # 긴 글로 AI 요금이 커지는 것을 막는다
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]
    pin: Pin
    radius: int = Field(gt=0, le=2000)
    choice: Choice | None = None
    # 지난 카드를 지도에서 보며 번호로 말할 때, 화면 번호 순서대로 적은 가게 ID
    viewing: list[Annotated[str, StringConstraints(max_length=300)]] = Field(default=[], max_length=20)


@app.post("/chat")
def chat_api(request: ChatRequest, http: Request):
    try:
        USAGE.start_message(http.client.host if http.client else "")
    except LimitReached as reached:
        raise HTTPException(status_code=429, detail=str(reached))
    try:
        return chat(
            request.thread_id,
            request.message,
            request.pin.model_dump(),
            request.radius,
            request.choice.model_dump() if request.choice else None,
            request.viewing,
        )
    except Exception:
        logging.exception("agent 실행 실패")
        raise HTTPException(status_code=503, detail="AI 응답에 실패했습니다.")


class HoursRequest(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    day: date | None = None  # 오늘이면 없다


@app.post("/hours")
def hours_api(request: HoursRequest):
    result = hours_on(request.thread_id, str(request.day) if request.day else None)
    if result is None:
        raise HTTPException(status_code=404, detail="대화를 찾을 수 없습니다.")
    return result
