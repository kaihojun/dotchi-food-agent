"""가짜 구글, 가짜 AI로 서버를 켠다. API 요금이 들지 않는다.

실행: venv\\Scripts\\python -m tests.fake_server
      venv\\Scripts\\python -m tests.fake_server --slow   기다리는 화면을 볼 때 (AI를 부를 때마다 3초)
"""
import sys
import time

import uvicorn

import agent
from main import app
from tests.fake import DemoLLM, fake_places

agent.find_places = fake_places


class SlowLLM(DemoLLM):
    def invoke(self, messages):
        time.sleep(3)
        return super().invoke(messages)


agent.llm_with_tools = SlowLLM() if "--slow" in sys.argv else DemoLLM()

if __name__ == "__main__":
    uvicorn.run(app, port=8000)
