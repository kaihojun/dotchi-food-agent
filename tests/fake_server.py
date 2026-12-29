"""가짜 구글, 가짜 AI로 서버를 켠다. API 요금이 들지 않는다.

실행: venv\\Scripts\\python -m tests.fake_server
      venv\\Scripts\\python -m tests.fake_server --slow   기다리는 화면을 볼 때 (AI를 부를 때마다 3초)
"""
import os
import sys
import time

import uvicorn

os.environ["USAGE_FILE"] = ""  # 가짜로 쓴 양을 실제 사용량에 더하지 않는다

import agent
from main import app
from tests.fake import DemoLLM, fake_places, far_places, many_places

# 초밥은 가게가 많아서 좁히는 질문을, 돈카츠는 가까운 곳이 적어서 반경을 넓히는 것을 볼 수 있다
STORES = {"寿司": many_places, "とんかつ": far_places}
agent.find_places = lambda food, *args: STORES.get(food, fake_places)()


class SlowLLM(DemoLLM):
    def invoke(self, messages):
        time.sleep(3)
        return super().invoke(messages)


agent.llm_with_tools = SlowLLM() if "--slow" in sys.argv else DemoLLM()

if __name__ == "__main__":
    uvicorn.run(app, port=8000)
