"use client";

import { createContext, useContext, type ReactNode } from "react";
import DayPicker from "@/components/DayPicker";
import { dayLabel, KNOWN_DAYS, MAX_DAYS, todayInJapan, type Visit } from "@/lib/visit";

/** 카드의 영업시간이 어느 날의 것인지. 한 카드에서 바꾸면 같은 채팅의 카드가 모두 바뀐다. */
export const VisitContext = createContext<{
  visit: Visit;
  onChange: (visit: Visit) => void;
}>({ visit: null, onChange: () => {} });

/** 영업시간과, 다른 날에도 여는지 확인하는 버튼. 달력은 그 아래로 펼쳐진다. */
export default function VisitPicker({ hours }: { hours: ReactNode }) {
  const { visit, onChange } = useContext(VisitContext);
  const today = todayInJapan();
  return (
    <DayPicker
      before={hours}
      picked={visit !== null}
      chosen={visit ?? today}
      label={visit ? `${dayLabel(visit)} 기준` : "다른 날 확인"}
      clearLabel="오늘로"
      calendarLabel="영업을 확인할 날"
      note={`${KNOWN_DAYS}일 뒤부터는 평소 영업시간이에요. 공휴일에는 다를 수 있어요.`}
      maxDays={MAX_DAYS}
      onPick={(day) => onChange(day === today ? null : day)}
    />
  );
}
