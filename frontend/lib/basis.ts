import type { Pin } from "@/components/ChatPanel";

/** 가게를 찾을 때 쓴 조건 */
export type Basis = {
  pin: Pin;
  radius: number;
  name: string;
  reach: number; // 실제로 찾은 가장 넓은 반경. AI가 넓혔으면 radius보다 크다
};

/** 서버가 알려주는 조건 */
export type Searched = Pick<Basis, "pin" | "radius">;

export function sameBasis(a: Searched, b: Searched) {
  return (
    a.pin.lat === b.pin.lat && a.pin.lng === b.pin.lng && a.radius === b.radius
  );
}
