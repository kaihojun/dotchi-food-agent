import { createStored } from "@/lib/stored";
import { dayLabel, daysBetween, isDay } from "@/lib/visit";

/** 사용자가 만든 여행. 가게는 따로 넣지 않고, 가는 날이 기간 안이면 이 여행의 가게로 본다. */
export type Trip = {
  id: string;
  name: string;
  start: string; // YYYY-MM-DD
  end: string;
};

export const MAX_NAME = 30;
export const MAX_LENGTH = 30; // 한 여행의 가장 긴 날 수

const { read, write, useStored } = createStored<Trip>("dotchi-trips", (items) =>
  (items as Partial<Trip>[]).flatMap((item) =>
    typeof item?.id === "string" &&
    typeof item.name === "string" &&
    isDay(item.start) &&
    isDay(item.end) &&
    item.start <= item.end
      ? [{ id: item.id, name: item.name, start: item.start, end: item.end }]
      : [],
  ),
);

/** 먼저 떠나는 여행부터 */
export const useTrips = useStored;

/** 같은 id가 있으면 고치고, 없으면 새로 만든다. */
export function saveTrip(trip: Trip) {
  const others = read().filter((item) => item.id !== trip.id);
  write([...others, trip].toSorted((a, b) => a.start.localeCompare(b.start)));
}

/** 여행만 지운다. 가게와 가는 날은 저장 목록에 남는다. */
export function removeTrip(id: string) {
  write(read().filter((trip) => trip.id !== id));
}

export const isInTrip = (trip: Trip, day: string | null) =>
  day !== null && trip.start <= day && day <= trip.end;

/** "1월 1일(금) ~ 1월 5일(화) · 4박 5일" */
export function periodLabel(start: string, end: string) {
  const count = daysBetween(start, end).length;
  if (count === 1) return `${dayLabel(start)} · 당일`;
  return `${dayLabel(start)} ~ ${dayLabel(end)} · ${count - 1}박 ${count}일`;
}
