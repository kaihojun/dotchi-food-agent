# 화면을 담는 상자. 만드는 곳과 켜는 곳을 나눠, 켤 때 필요 없는 것은 버린다

# 1. 만드는 곳: 필요한 도구를 모두 깔고 배포용 파일을 만든다
FROM node:26-slim AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
# NEXT_PUBLIC_ 값은 이때 화면 코드에 새겨진다. 바꾸려면 상자를 다시 만들어야 한다
ARG NEXT_PUBLIC_GOOGLE_MAPS_API_KEY
ARG NEXT_PUBLIC_API_URL
RUN npm run build

# 2. 켜는 곳: 만든 결과만 옮겨 온다
FROM node:26-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000

COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public

# 관리자가 아닌 사용자로 켠다
USER node
EXPOSE 3000
CMD ["node", "server.js"]
