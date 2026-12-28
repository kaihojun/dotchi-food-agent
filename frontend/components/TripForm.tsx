"use client";

import { useState } from "react";
import { Calendar } from "@/components/DayPicker";
import Popup from "@/components/Popup";
import {
  MAX_LENGTH,
  MAX_NAME,
  periodLabel,
  removeTrip,
  saveTrip,
  useTrips,
  type Trip,
} from "@/lib/trips";
import { dayLabel, daysBetween, MAX_TRIP_DAYS, todayInJapan } from "@/lib/visit";

type Props = {
  trip?: Trip; // 고칠 여행. 없으면 새로 만든다
  onDone: () => void;
};

/** 이름과 기간으로 여행을 만들거나 고치는 팝업. 쓰던 내용을 잃지 않게 바깥을 눌러도 닫지 않는다. */
export default function TripForm({ trip, onDone }: Props) {
  const trips = useTrips();
  const [name, setName] = useState(trip?.name ?? "");
  const [start, setStart] = useState(trip?.start ?? null);
  const [end, setEnd] = useState(trip?.end ?? null);
  const today = todayInJapan();

  // 첫 번째로 누른 날이 시작, 두 번째로 누른 날이 마지막이다
  function pick(day: string) {
    if (!start || end || day < start) {
      setStart(day);
      setEnd(null);
    } else {
      setEnd(day);
    }
  }

  function problem() {
    if (!start || !end) return null;
    if (daysBetween(start, end).length > MAX_LENGTH) {
      return `한 여행은 ${MAX_LENGTH}일까지 만들 수 있어요.`;
    }
    // 기간이 겹치면 가게가 어느 여행의 것인지 알 수 없다
    const other = trips.find(
      (item) => item.id !== trip?.id && item.start <= end && start <= item.end,
    );
    return other ? `"${other.name}"과 날짜가 겹쳐요.` : null;
  }

  const error = problem();
  const guide = !start
    ? "떠나는 날을 눌러 주세요."
    : !end
      ? `${dayLabel(start)}부터 · 돌아오는 날을 눌러 주세요.`
      : periodLabel(start, end);

  return (
    <Popup title={trip ? "여행 수정" : "여행 만들기"} onClose={onDone}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!start || !end || error) return;
          saveTrip({
            id: trip?.id ?? String(Date.now()),
            name: name.trim() || "내 여행",
            start,
            end,
          });
          onDone();
        }}
      >
        <label className="block font-bold">
          여행 이름
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            maxLength={MAX_NAME}
            placeholder="예: 도쿄 여행"
            className="mt-1 block w-full rounded border border-line-strong px-3 py-2 font-normal max-md:text-base"
          />
        </label>
        <p className="mt-3 font-bold">여행 기간</p>
        <p aria-live="polite" className="mt-1 text-shu-dark">
          {guide}
        </p>
        <Calendar
          start={start}
          end={end}
          label="여행 기간"
          min={trip && trip.start < today ? trip.start : today}
          maxDays={MAX_TRIP_DAYS}
          onPick={pick}
        />
        {error && (
          <p role="alert" className="mt-2 rounded-lg bg-yuzu px-3 py-2 text-amber-900">
            {error}
          </p>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="submit"
            disabled={!start || !end || error !== null}
            className="rounded-lg bg-shu px-4 py-2 font-bold text-white hover:bg-shu-dark disabled:bg-sand disabled:text-muted"
          >
            {trip ? "수정" : "여행 만들기"}
          </button>
          <button
            type="button"
            onClick={onDone}
            className="rounded-lg bg-sand px-4 py-2 hover:bg-line"
          >
            취소
          </button>
          {trip && (
            <button
              type="button"
              onClick={() => {
                removeTrip(trip.id);
                onDone();
              }}
              className="ml-auto px-2 py-2 text-xs text-muted underline underline-offset-2 hover:text-ink"
            >
              여행 지우기 (가게는 남아요)
            </button>
          )}
        </div>
      </form>
    </Popup>
  );
}
