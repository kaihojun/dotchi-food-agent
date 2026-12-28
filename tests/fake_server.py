"""가짜 구글, 가짜 AI로 서버를 켠다. API 요금이 들지 않는다.

실행: venv\\Scripts\\python -m tests.fake_server
"""
import uvicorn

import agent
from main import app
from tests.fake import DemoLLM, fake_places

agent.find_places = fake_places
agent.llm_with_tools = DemoLLM()

if __name__ == "__main__":
    uvicorn.run(app, port=8000)
