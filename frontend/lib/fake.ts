import type { Pin } from "@/components/ChatPanel";

/**
 * 가짜 서버(tests/fake_server.py)의 가게. 구글에 없는 가게라 물어보면 오류만 나고 하루 사용량이 줄어든다.
 * 그래서 화면이 구글 대신 이 내용을 보여준다. 이름과 위치는 tests/fake.py와 같게 둔다.
 */
export type FakePlace = Pin & {
  name: string;
  rating: number;
  reviews: number;
  kind: string;
};

const sushi = (no: number, name: string, rating: number, reviews: number): FakePlace => ({
  name: `가짜 스시 ${name}`,
  rating,
  reviews,
  kind: "초밥 전문점",
  lat: 35.6896 + 0.0009 * (no - 4),
  lng: 139.7006 + 0.0012 * ((no % 3) - 1),
});

const PLACES: Record<string, FakePlace> = {
  "fake-place-1": {
    name: "가짜 아부라소바 본점",
    rating: 4.5,
    reviews: 1200,
    kind: "아부라소바 전문점",
    lat: 35.692,
    lng: 139.7006,
  },
  "fake-place-2": {
    name: "가짜 골목 소바",
    rating: 4.3,
    reviews: 85,
    kind: "아부라소바 전문점",
    lat: 35.6896,
    lng: 139.703,
  },
  "fake-place-3": {
    name: "가짜 새내기 멘",
    rating: 4.8,
    reviews: 6,
    kind: "아부라소바 전문점",
    lat: 35.686,
    lng: 139.7006,
  },
  "fake-place-4": {
    name: "가짜 별점낮은 라멘",
    rating: 3.2,
    reviews: 540,
    kind: "아부라소바 전문점",
    lat: 35.69,
    lng: 139.701,
  },
  "fake-place-5": {
    name: "가짜 먼 소바",
    rating: 4.6,
    reviews: 900,
    kind: "아부라소바 전문점",
    lat: 35.71,
    lng: 139.7006,
  },
  "fake-sushi-1": sushi(1, "하나", 4.5, 1500),
  "fake-sushi-2": sushi(2, "후타", 4.3, 900),
  "fake-sushi-3": sushi(3, "미츠", 4.2, 700),
  "fake-sushi-4": sushi(4, "요츠", 4.1, 600),
  "fake-sushi-5": sushi(5, "이츠", 4.4, 400),
  "fake-sushi-6": sushi(6, "무츠", 4.6, 120),
  "fake-sushi-7": sushi(7, "나나", 4.7, 80),
};

const MAP_PLACE: FakePlace = {
  name: "지도에서 누른 장소 (가짜 내용)",
  rating: 4.4,
  reviews: 320,
  kind: "장소",
  lat: 35.6896,
  lng: 139.7006,
};

/** 가짜 가게면 그 내용을, 진짜 구글 가게면 null을 준다. 배포한 화면에서는 늘 null이다. */
export function fakePlace(id: string): FakePlace | null {
  if (process.env.NODE_ENV === "production") return null;
  if (PLACES[id]) return PLACES[id];
  // 지도에 원래 있는 가게나 역은 진짜 구글 장소다. 시험할 때 사용량이 줄지 않게 가짜 내용으로 바꾼다
  return process.env.NEXT_PUBLIC_FAKE_PLACES === "1" ? MAP_PLACE : null;
}
