import type { Pin } from "@/components/ChatPanel";

/** 두 위치 사이의 직선거리(m). agent.py의 distance_m과 같은 계산이다. */
export function distanceM(a: Pin, b: Pin) {
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) *
      Math.cos(b.lat * rad) *
      Math.sin(((b.lng - a.lng) * rad) / 2) ** 2;
  return Math.round(2 * 6371000 * Math.asin(Math.sqrt(h)));
}

/** 구글 지도 길찾기 주소를 만든다. */
export function directionsUrl(placeId: string, name: string, origin?: Pin) {
  const params = new URLSearchParams({
    api: "1",
    destination: name,
    destination_place_id: placeId,
  });
  if (origin) params.set("origin", `${origin.lat},${origin.lng}`);
  return `https://www.google.com/maps/dir/?${params}`;
}
