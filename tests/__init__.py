import logging
import os

# .env가 없어도 테스트할 수 있게 한다. .env보다 먼저 정해져서 진짜 키를 쓰는 일도 없다
for key in ("GOOGLE_MAPS_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ[key] = "test"

logging.getLogger("dotchi.time").disabled = True  # 테스트 결과가 시간 기록에 묻히지 않게 한다
