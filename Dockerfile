# 서버를 담는 상자. 만들기: docker build -t dotchi-server .

# 1. Python이 깔린 작은 리눅스에서 시작한다
FROM python:3.13-slim

# 기록을 모아 두지 않고 바로 보여준다
ENV PYTHONUNBUFFERED=1
WORKDIR /app

# 2. 필요한 도구를 먼저 깐다. 코드만 바뀌면 Docker가 이 단계를 다시 하지 않아 빨리 만들어진다
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 3. 서버에 필요한 코드만 넣는다. 키는 넣지 않고 켤 때 알려준다
COPY agent.py hours.py limits.py main.py places.py words.py ./

# 4. 관리자가 아닌 사용자로 켠다. 이 사용자는 사용량을 적는 /data에만 쓸 수 있다
RUN useradd --no-create-home dotchi && mkdir /data && chown dotchi /data
ENV USAGE_FILE=/data/usage.json
USER dotchi

# 5. 상자를 열면 서버를 켠다. 사용량을 맞게 세려면 프로세스가 하나여야 한다
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
