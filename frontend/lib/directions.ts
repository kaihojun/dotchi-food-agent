import type { Pin } from "@/components/ChatPanel";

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
