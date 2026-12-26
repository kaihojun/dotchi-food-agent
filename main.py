import logging
import os

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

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


class ChatRequest(BaseModel):
    thread_id: str
    message: str


@app.post("/chat")
def chat_api(request: ChatRequest):
    try:
        return {"reply": chat(request.thread_id, request.message)}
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