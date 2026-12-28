import { useContext, useState } from "react";
import type { Place } from "@/components/ChatPanel";
import { Calendar } from "@/components/DayPicker";
import Popup from "@/components/Popup";
import TimePicker from "@/components/TimePicker";
import TripForm from "@/components/TripForm";
import { VisitContext } from "@/components/VisitPicker";
import { MAX_MEMO, setVisit, writeMemo, type SavedPlace } from "@/lib/saved";
import { isInTrip, useTrips } from "@/lib/trips";
import { dayLabel, daysBetween, MAX_TRIP_DAYS, todayInJapan } from "@/lib/visit";

type Props = {
  place: Pick<Place, "name" | "closed">;
  saved: SavedPlace;
  open: boolean;
  onOpen: (open: boolean) => void;
};

/** 저장한 카드에 붙는 한 줄과 팝업. 팝업에서 여행의 어느 날에 갈지 고르고 메모를 남긴다. 고르는 대로 저장된다. */
export default function SaveNote({ place, saved, open, onOpen }: Props) {
  const trips = useTrips();
  const { visit, onChange } = useContext(VisitContext);
  const [creating, setCreating] = useState(false);
  const today = todayInJapan();
  const coming = trips.filter((trip) => trip.end >= today);
  const trip = trips.find((item) => isInTrip(item, saved.visit));

  function pick(day: string) {
    setVisit(saved.id, day);
    // 카드의 영업시간도 그날로 바꿔 쉬는 날인지 바로 보여준다
    onChange(day === today ? null : day);
  }

  const isClosed = place.closed && saved.visit !== null && saved.visit === (visit ?? today);
  const guide = saved.visit
    ? [
        dayLabel(saved.visit),
        trip && `${trip.name} ${daysBetween(trip.start, saved.visit).length}일차`,
      ]
        .filter(Boolean)
        .join(" · ")
    : coming.length > 0
      ? "옅은 빨간색이 여행 기간이에요."
      : "아직 못 정했으면 비워 두어도 돼요.";
  const summary = [
    trip?.name,
    [saved.visit ? dayLabel(saved.visit) : "날짜 미정", saved.time]
      .filter(Boolean)
      .join(" "),
    saved.memo,
  ].filter(Boolean);

  return (
    <>
      <div className="flex items-center gap-2 rounded-lg bg-shu-soft px-3 py-2">
        <p className="min-w-0 flex-1 truncate">
          <span aria-hidden className="mr-1 text-shu">
            ♥
          </span>
          {summary.join(" · ")}
        </p>
        <button
          onClick={() => onOpen(true)}
          className="shrink-0 font-bold text-shu-dark underline underline-offset-2 max-md:-my-2 max-md:-mr-2 max-md:min-h-10 max-md:px-2"
        >
          바꾸기
        </button>
      </div>
      {/* 여행을 만드는 동안에는 여행 팝업으로 바뀌었다가, 끝나면 이 팝업으로 돌아온다 */}
      {open && creating && <TripForm onDone={() => setCreating(false)} />}
      {open && !creating && (
        <Popup
          title={
            <>
              <span className="block text-sm text-shu-dark">
                <span aria-hidden>♥ </span>저장한 가게
              </span>
              {place.name}
            </>
          }
          closeOnOutside
          onClose={() => onOpen(false)}
        >
          <form
            onSubmit={(event) => {
              event.preventDefault();
              onOpen(false);
            }}
            className="flex flex-col gap-4"
          >
            <div>
              <div className="flex min-h-6 items-baseline justify-between gap-2">
                <p className="font-bold">언제 갈까요?</p>
                {saved.visit && (
                  <button
                    type="button"
                    onClick={() => setVisit(saved.id, null)}
                    className="text-xs text-muted underline underline-offset-2 hover:text-ink"
                  >
                    날짜 지우기
                  </button>
                )}
              </div>
              <p aria-live="polite" className="mt-1 text-shu-dark">
                {guide}
              </p>
              <Calendar
                start={saved.visit}
                label="가는 날"
                openAt={coming[0]?.start}
                maxDays={MAX_TRIP_DAYS}
                isMarked={(day) => coming.some((item) => isInTrip(item, day))}
                onPick={pick}
              />
              {coming.length === 0 && (
                <button
                  type="button"
                  onClick={() => setCreating(true)}
                  className="mt-2 font-bold text-shu-dark underline underline-offset-4 hover:text-ink"
                >
                  + 여행 만들기
                </button>
              )}
            </div>
            {isClosed && (
              <p
                role="alert"
                className="rounded-lg bg-shu-soft px-3 py-2 font-bold text-shu-dark"
              >
                {dayLabel(saved.visit!)}에는 쉬는 가게예요.
              </p>
            )}
            <TimePicker place={saved} />
            <label className="font-bold">
              메모
              <input
                value={saved.memo}
                onChange={(event) => writeMemo(saved.id, event.target.value)}
                maxLength={MAX_MEMO}
                placeholder="예: 예약함, 창가 자리"
                className="mt-1 block w-full rounded-lg border border-line-strong px-3 py-2 font-normal max-md:text-base"
              />
            </label>
            <button
              type="submit"
              className="rounded-lg bg-shu px-4 py-2.5 font-bold text-white hover:bg-shu-dark"
            >
              완료
            </button>
          </form>
        </Popup>
      )}
    </>
  );
}
