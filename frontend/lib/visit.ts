/**
 * 가는 날. "2027-01-02"처럼 적고, 오늘이면 null이다.
 * 사용자가 어느 나라에 있든 가게가 있는 일본의 날짜로 센다.
 */
export type Visit = string | null;

export const MAX_DAYS = 90; // 달력에서 고를 수 있는 가장 먼 날
export const KNOWN_DAYS = 7; // 구글이 특별 영업일을 알려주는 기간 (agent.py와 같게 둔다)
export const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

const DAY_MS = 24 * 60 * 60 * 1000;

export function todayInJapan(): string {
  // 스웨덴의 날짜 모양이 2027-01-02다
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format();
}

// 시간대 때문에 날이 밀리지 않도록 날짜 계산은 모두 UTC로 한다
const toDate = (day: string) => new Date(`${day}T00:00:00Z`);
const toText = (date: Date) => date.toISOString().slice(0, 10);

export const addDays = (day: string, count: number) =>
  toText(new Date(toDate(day).getTime() + count * DAY_MS));

export const weekdayOf = (day: string) => toDate(day).getUTCDay();

/** "1월 2일(토)" */
export function dayLabel(day: string) {
  const [, month, date] = day.split("-").map(Number);
  return `${month}월 ${date}일(${WEEKDAYS[weekdayOf(day)]})`;
}

/** "2027-01"의 다음 달이나 지난달 */
export function addMonths(month: string, count: number) {
  const date = toDate(`${month}-01`);
  date.setUTCMonth(date.getUTCMonth() + count);
  return toText(date).slice(0, 7);
}

export function daysOfMonth(month: string): string[] {
  const first = `${month}-01`;
  const count = (toDate(`${addMonths(month, 1)}-01`).getTime() - toDate(first).getTime()) / DAY_MS;
  return Array.from({ length: count }, (_, index) => addDays(first, index));
}
