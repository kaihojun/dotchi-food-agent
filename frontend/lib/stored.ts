import { useSyncExternalStore } from "react";

/** 이 브라우저에만 남기는 목록. 다른 탭에서 바꿔도 화면이 따라간다. */
export function createStored<T>(key: string, parse: (items: unknown[]) => T[]) {
  const empty: T[] = [];
  const listeners = new Set<() => void>();
  // 브라우저가 저장을 막으면 새로고침 전까지만 여기에 남는다
  let raw: string | null = null;
  let parsed = empty;
  let blocked = false;

  function parseText(text: string | null): T[] {
    try {
      const items: unknown = JSON.parse(text ?? "[]");
      return Array.isArray(items) ? parse(items) : empty;
    } catch {
      return empty;
    }
  }

  function read(): T[] {
    let text = raw;
    if (!blocked) {
      try {
        text = localStorage.getItem(key);
      } catch {
        blocked = true;
      }
    }
    // 내용이 같으면 같은 배열을 돌려줘야 화면을 계속 다시 그리지 않는다
    if (text !== raw) {
      raw = text;
      parsed = parseText(text);
    }
    return parsed;
  }

  function write(items: T[]) {
    const text = JSON.stringify(items);
    try {
      localStorage.setItem(key, text);
    } catch {
      blocked = true;
    }
    raw = text;
    parsed = items;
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

  const useStored = () => useSyncExternalStore(subscribe, read, () => empty);
  return { read, write, useStored };
}
