import type { Pin } from "@/components/ChatPanel";

/** 가게를 찾을 때 쓴 조건 */
export type Basis = { pin: Pin; radius: number; name: string };

export function sameBasis(a: Omit<Basis, "name">, b: Omit<Basis, "name">) {
  return (
    a.pin.lat === b.pin.lat && a.pin.lng === b.pin.lng && a.radius === b.radius
  );
}
