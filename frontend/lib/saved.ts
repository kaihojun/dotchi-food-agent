import { useSyncExternalStore } from "react";
import type { Pin } from "@/components/ChatPanel";
import { createStored } from "@/lib/stored";
import { isDay } from "@/lib/visit";

/**
 * 저장한 가게. 구글 약관에 따라 place ID만 남기고,
 * 이름과 별점은 저장하지 않는다. 목록을 열 때 구글에서 새로 불러온다.
 */
export type SavedPlace = {
  id: string;
  saved_at: string;
  memo: string; // 사용자가 직접 쓴 글
  visit: string | null; // 사용자가 정한 가는 날(YYYY-MM-DD). 안 정했으면 null
  time: Time | null; // 그날의 언제 갈지. 안 정했으면 null
};

/** 하루 안의 순서대로 */
export const TIMES = ["아침", "점심", "간식", "저녁"] as const;
export type Time = (typeof TIMES)[number];

export const MAX_SAVED = 10; // 목록을 열면 가게 수만큼 구글에 요청한다
export const MAX_MEMO = 100;

const { read, write, useStored } = createStored<SavedPlace>("dotchi-saved", (items) =>
  (items as Partial<SavedPlace>[]).flatMap((item) =>
    typeof item?.id === "string" && typeof item.memo === "string"
      ? [
          {
            id: item.id,
            saved_at: item.saved_at ?? "",
            memo: item.memo,
            // 가는 날이 생기기 전에 저장한 가게에는 이 값이 없다
            visit: isDay(item.visit) ? item.visit : null,
            time: TIMES.find((time) => time === item.time) ?? null,
          },
        ]
      : [],
  ),
);
export const useSaved = useStored;

// 지도에 하트를 그릴 위치. 구글 정보라서 저장하지 않고 화면을 연 동안만 기억한다
type Spots = Record<string, Pin>;
const NO_SPOTS: Spots = {};
let spots = NO_SPOTS;
const spotListeners = new Set<() => void>();

function subscribeSpots(listener: () => void) {
  spotListeners.add(listener);
  return () => {
    spotListeners.delete(listener);
  };
}

export function useSpots() {
  return useSyncExternalStore(subscribeSpots, () => spots, () => NO_SPOTS);
}

export function rememberSpot(id: string, { lat, lng }: Pin) {
  spots = { ...spots, [id]: { lat, lng } };
  spotListeners.forEach((listener) => listener());
}

// 실수로 지웠다가 되돌리거나 다시 저장하면 메모와 가는 날을 되살린다. 화면을 연 동안만 기억한다
const removed = new Map<string, { place: SavedPlace; index: number }>();

export function savePlace(id: string, pin: Pin, visit: string | null) {
  const list = read();
  if (list.length >= MAX_SAVED || list.some((place) => place.id === id)) return;
  rememberSpot(id, pin);
  const before = removed.get(id)?.place;
  const place = {
    id,
    saved_at: new Date().toISOString(),
    memo: before?.memo ?? "",
    visit: visit ?? before?.visit ?? null,
    time: before?.time ?? null,
  };
  write([place, ...list]);
}

export function removePlace(id: string) {
  const list = read();
  const index = list.findIndex((place) => place.id === id);
  if (index < 0) return;
  removed.set(id, { place: list[index], index });
  write(list.filter((place) => place.id !== id));
}

/** 방금 지운 가게를 있던 자리에 되돌린다. */
export function restorePlace(id: string) {
  const before = removed.get(id);
  const list = read();
  if (!before || list.length >= MAX_SAVED || list.some((place) => place.id === id)) return;
  write(list.toSpliced(before.index, 0, before.place));
}

export function writeMemo(id: string, memo: string) {
  write(read().map((place) => (place.id === id ? { ...place, memo } : place)));
}

export function setVisit(id: string, visit: string | null) {
  write(read().map((place) => (place.id === id ? { ...place, visit } : place)));
}

export function setTime(id: string, time: Time | null) {
  write(read().map((place) => (place.id === id ? { ...place, time } : place)));
}
