/** 남이 짐작할 수 없는 대화 번호를 만든다. crypto.randomUUID는 https나 localhost에서만 되어 쓰지 않는다. */
export function newThreadId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}
