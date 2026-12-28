import { useSyncExternalStore } from "react";
import type { Pin } from "@/components/ChatPanel";

/**
 * 저장한 가게. 구글 약관에 따라 place ID만 남기고,
 * 이름과 별점은 저장하지 않는다. 목록을 열 때 구글에서 새로 불러온다.
 */
export type SavedPlace = {
  id: string;
  saved_at: string;
  memo: string; // 사용자가 직접 쓴 글
};

export const MAX_SAVED = 10; // 목록을 열면 가게 수만큼 구글에 요청한다
export const MAX_MEMO = 100;

const KEY = "dotchi-saved";
const EMPTY: SavedPlace[] = [];
const listeners = new Set<() => void>();

// 브라우저가 저장을 막으면 새로고침 전까지만 여기에 남는다
let raw: string | null = null;
let parsed = EMPTY;
let blocked = false;

// 지도에 하트를 그릴 위치. 구글 정보라서 저장하지 않고 화면을 연 동안만 기억한다
type Spots = Record<string, Pin>;
const NO_SPOTS: Spots = {};
let spots = NO_SPOTS;

function parse(text: string | null): SavedPlace[] {
  try {
    const list: unknown = JSON.parse(text ?? "[]");
    if (!Array.isArray(list)) return EMPTY;
    return list.filter(
      (item) => typeof item?.id === "string" && typeof item.memo === "string",
    );
  } catch {
    return EMPTY;
  }
}

function read(): SavedPlace[] {
  let text = raw;
  if (!blocked) {
    try {
      text = localStorage.getItem(KEY);
    } catch {
      blocked = true;
    }
  }
  // 내용이 같으면 같은 배열을 돌려줘야 화면을 계속 다시 그리지 않는다
  if (text !== raw) {
    raw = text;
    parsed = parse(text);
  }
  return parsed;
}

function write(list: SavedPlace[]) {
  const text = JSON.stringify(list);
  try {
    localStorage.setItem(KEY, text);
  } catch {
    blocked = true;
  }
  raw = text;
  parsed = list;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener); // 다른 탭에서 바꾼 경우
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

export function useSaved() {
  return useSyncExternalStore(subscribe, read, () => EMPTY);
}

export function useSpots() {
  return useSyncExternalStore(subscribe, () => spots, () => NO_SPOTS);
}

export function rememberSpot(id: string, { lat, lng }: Pin) {
  spots = { ...spots, [id]: { lat, lng } };
  listeners.forEach((listener) => listener());
}

// 실수로 취소했다가 다시 저장하면 메모를 되살린다. 화면을 연 동안만 기억한다
const removedMemos = new Map<string, string>();

export function savePlace(id: string, pin: Pin) {
  const list = read();
  if (list.length >= MAX_SAVED || list.some((place) => place.id === id)) return;
  rememberSpot(id, pin);
  write([{ id, saved_at: new Date().toISOString(), memo: removedMemos.get(id) ?? "" }, ...list]);
}

export function removePlace(id: string) {
  const memo = read().find((place) => place.id === id)?.memo;
  if (memo) removedMemos.set(id, memo);
  write(read().filter((place) => place.id !== id));
}

export function writeMemo(id: string, memo: string) {
  write(read().map((place) => (place.id === id ? { ...place, memo } : place)));
}
