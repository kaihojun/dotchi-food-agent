"use client";

import { createContext, useContext, useRef, useState } from "react";
import {
  addDays,
  addMonths,
  dayLabel,
  daysOfMonth,
  KNOWN_DAYS,
  MAX_DAYS,
  todayInJapan,
  WEEKDAYS,
  weekdayOf,
  type Visit,
} from "@/lib/visit";

/** 카드의 영업시간이 어느 날의 것인지. 한 카드에서 바꾸면 같은 채팅의 카드가 모두 바뀐다. */
export const VisitContext = createContext<{
  visit: Visit;
  onChange: (visit: Visit) => void;
}>({ visit: null, onChange: () => {} });

/** 다른 날에도 여는지 확인하는 버튼과 달력. 카드 안에서 펼쳐진다. */
export default function VisitPicker() {
  const { visit, onChange } = useContext(VisitContext);
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);

  function pick(day: Visit) {
    onChange(day);
    setOpen(false);
    buttonRef.current?.focus();
  }

  return (
    <div
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !open) return;
        setOpen(false);
        buttonRef.current?.focus();
      }}
    >
      <div className="flex flex-wrap items-center gap-2">
        <button
          ref={buttonRef}
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className={`flex min-h-9 items-center gap-1.5 rounded-full border border-shu px-3 py-1 text-xs font-bold ${
            visit
              ? "bg-shu text-white hover:bg-shu-dark"
              : "text-shu-dark hover:bg-shu-soft"
          }`}
        >
          <svg
            viewBox="0 0 24 24"
            aria-hidden
            className="h-4 w-4 fill-none stroke-current"
            strokeWidth={2}
            strokeLinecap="round"
          >
            <rect x="3" y="5" width="18" height="16" rx="2" />
            <path d="M3 10h18M8 3v4M16 3v4" />
          </svg>
          {visit ? `${dayLabel(visit)} 기준` : "다른 날 영업 확인"}
          <span aria-hidden>{open ? "▴" : "▾"}</span>
        </button>
        {visit && (
          <button
            onClick={() => pick(null)}
            className="min-h-9 rounded-full px-2 text-xs text-muted underline underline-offset-2 hover:text-ink"
          >
            오늘로
          </button>
        )}
      </div>
      {open && <Calendar visit={visit} onPick={pick} />}
    </div>
  );
}

function Calendar({
  visit,
  onPick,
}: {
  visit: Visit;
  onPick: (visit: Visit) => void;
}) {
  const today = todayInJapan();
  const last = addDays(today, MAX_DAYS);
  const chosen = visit ?? today;
  const [month, setMonth] = useState(chosen.slice(0, 7));
  const days = daysOfMonth(month);
  const [year, monthNumber] = month.split("-").map(Number);
  const arrow =
    "h-9 w-9 rounded-lg text-lg hover:bg-sand disabled:text-line-strong disabled:hover:bg-paper";

  return (
    <div
      role="group"
      aria-label="영업을 확인할 날"
      className="mt-2 max-w-80 rounded-xl border border-line p-3"
    >
      <div className="flex items-center justify-between">
        <button
          onClick={() => setMonth(addMonths(month, -1))}
          disabled={month <= today.slice(0, 7)}
          aria-label="지난달"
          className={arrow}
        >
          ‹
        </button>
        <p aria-live="polite" className="font-bold">
          {year}년 {monthNumber}월
        </p>
        <button
          onClick={() => setMonth(addMonths(month, 1))}
          disabled={month >= last.slice(0, 7)}
          aria-label="다음 달"
          className={arrow}
        >
          ›
        </button>
      </div>
      <div className="mt-1 grid grid-cols-7 text-center">
        {WEEKDAYS.map((name) => (
          <span key={name} aria-hidden className="py-1 text-xs text-muted">
            {name}
          </span>
        ))}
        {days.map((day, index) => (
          <button
            key={day}
            onClick={() => onPick(day === today ? null : day)}
            disabled={day < today || day > last}
            aria-label={`${dayLabel(day)}${day === today ? " 오늘" : ""}`}
            aria-pressed={day === chosen}
            style={index === 0 ? { gridColumnStart: weekdayOf(day) + 1 } : undefined}
            className={`h-9 rounded-lg disabled:text-line-strong ${
              day === chosen
                ? "bg-shu font-bold text-white"
                : `enabled:hover:bg-shu-soft ${day === today ? "font-bold text-shu-dark" : ""}`
            }`}
          >
            {Number(day.slice(8))}
          </button>
        ))}
      </div>
      <p className="mt-2 border-t border-line pt-2 text-xs text-muted">
        {KNOWN_DAYS}일 뒤부터는 평소 영업시간이에요. 공휴일에는 다를 수 있어요.
      </p>
    </div>
  );
}
