"use client";

import { useRef, useState, type ReactNode } from "react";
import {
  addDays,
  addMonths,
  dayLabel,
  daysOfMonth,
  todayInJapan,
  WEEKDAYS,
  weekdayOf,
} from "@/lib/visit";

type Props = {
  picked: boolean; // 날을 골랐는지. 고르면 버튼이 채워진다
  chosen: string | null; // 달력에 표시할 날
  label: string;
  clearLabel: string;
  calendarLabel: string;
  note?: string;
  openAt?: string; // 고른 날이 없을 때 먼저 보여줄 날
  maxDays: number; // 오늘부터 며칠 뒤까지 고를 수 있는지
  isMarked?: (day: string) => boolean; // 옅게 칠할 날
  onPick: (day: string | null) => void; // 고른 날을 지우면 null
  quiet?: boolean; // 눈에 덜 띄는 글자 버튼
  before?: ReactNode; // 버튼 앞에 놓을 내용
  after?: ReactNode; // 버튼 뒤에 놓을 다른 버튼. 지우는 버튼은 달력 아래로 간다
};

/** 누르면 아래로 달력이 펼쳐지는 버튼 */
export default function DayPicker({
  picked,
  chosen,
  label,
  clearLabel,
  calendarLabel,
  note,
  openAt,
  maxDays,
  isMarked,
  onPick,
  quiet = false,
  before,
  after,
}: Props) {
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);

  function close() {
    setOpen(false);
    // 날짜순으로 자리가 옮겨진 뒤에 따라간다
    setTimeout(() => buttonRef.current?.focus());
  }

  function pick(day: string | null) {
    onPick(day);
    close();
  }

  const clearButton = picked && (
    <button
      onClick={() => pick(null)}
      className="min-h-8 rounded-full px-1 max-md:min-h-10 text-xs text-muted underline underline-offset-2 hover:text-ink"
    >
      {clearLabel}
    </button>
  );

  return (
    <div
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !open) return;
        close();
      }}
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {before}
        <button
          ref={buttonRef}
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className={`flex min-h-8 shrink-0 max-md:min-h-10 items-center gap-1 rounded-full text-xs ${
            quiet
              ? "px-1 text-muted hover:text-ink"
              : `border border-shu px-2.5 font-bold ${
                  picked
                    ? "bg-shu text-white hover:bg-shu-dark"
                    : "text-shu-dark hover:bg-shu-soft"
                }`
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
          {label}
          <span aria-hidden>{open ? "▴" : "▾"}</span>
        </button>
        {!after && clearButton}
        {after}
      </div>
      {open && (
        <div className="max-w-80">
          <Calendar
            start={chosen}
            label={calendarLabel}
            note={note}
            openAt={openAt}
            maxDays={maxDays}
            isMarked={isMarked}
            onPick={pick}
          />
        </div>
      )}
      {open && after && clearButton}
    </div>
  );
}

/** 하루나 기간을 보여주는 한 달 달력 */
export function Calendar({
  start,
  end = start,
  label,
  note,
  min,
  openAt,
  maxDays,
  isMarked,
  onPick,
}: {
  start: string | null;
  end?: string | null; // 기간이면 마지막 날
  label: string;
  note?: string;
  min?: string; // 고를 수 있는 첫날. 없으면 오늘
  openAt?: string; // 고른 날이 없을 때 먼저 보여줄 날
  maxDays: number;
  isMarked?: (day: string) => boolean;
  onPick: (day: string) => void;
}) {
  const today = todayInJapan();
  const first = min ?? today;
  const last = addDays(today, maxDays);
  // 지난 날을 골라 두었으면 이번 달부터 보여준다
  const shown = start ?? openAt;
  const [month, setMonth] = useState(
    (shown && shown > first ? shown : first).slice(0, 7),
  );
  const days = daysOfMonth(month);
  const [year, monthNumber] = month.split("-").map(Number);
  const isBetween = (day: string) =>
    Boolean(start && end && start < day && day < end);
  const arrow =
    "h-9 w-9 rounded-lg text-lg hover:bg-sand disabled:text-line-strong disabled:hover:bg-paper";

  return (
    <div
      role="group"
      aria-label={label}
      className="mt-2 rounded-xl border border-line p-3"
    >
      <div className="flex items-center justify-between">
        <button
          type="button"
          onClick={() => setMonth(addMonths(month, -1))}
          disabled={month <= first.slice(0, 7)}
          aria-label="지난달"
          className={arrow}
        >
          ‹
        </button>
        <p aria-live="polite" className="font-bold">
          {year}년 {monthNumber}월
        </p>
        <button
          type="button"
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
            type="button" // 여행 폼 안에서 눌러도 저장되지 않게 한다
            onClick={() => onPick(day)}
            disabled={day < first || day > last}
            aria-label={`${dayLabel(day)}${day === today ? " 오늘" : ""}`}
            aria-pressed={day === start || day === end || isBetween(day)}
            style={index === 0 ? { gridColumnStart: weekdayOf(day) + 1 } : undefined}
            className={`h-9 rounded-lg disabled:text-line-strong ${
              day === start || day === end
                ? "bg-shu font-bold text-white"
                : `enabled:hover:bg-shu-soft ${isBetween(day) || isMarked?.(day) ? "bg-shu-soft" : ""} ${day === today ? "font-bold text-shu-dark" : ""}`
            }`}
          >
            {Number(day.slice(8))}
          </button>
        ))}
      </div>
      {note && (
        <p className="mt-2 border-t border-line pt-2 text-xs text-muted">
          {note}
        </p>
      )}
    </div>
  );
}
