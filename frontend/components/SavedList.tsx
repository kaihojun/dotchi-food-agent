import { useEffect, useState } from "react";
import { useMap } from "@vis.gl/react-google-maps";
import DayPicker from "@/components/DayPicker";
import GooglePlace from "@/components/GooglePlace";
import { centerOn, SAVED_ZOOM } from "@/components/MapFocus";
import { Heart } from "@/components/SavedMarkers";
import TimePicker from "@/components/TimePicker";
import TripForm from "@/components/TripForm";
import {
  MAX_MEMO,
  MAX_SAVED,
  removePlace,
  restorePlace,
  setVisit,
  TIMES,
  useSaved,
  useSpots,
  writeMemo,
  type SavedPlace,
} from "@/lib/saved";
import { isInTrip, periodLabel, useTrips, type Trip } from "@/lib/trips";
import { dayLabel, daysBetween, MAX_TRIP_DAYS, todayInJapan } from "@/lib/visit";

const UNDO_MS = 8000;

type Props = {
  openedId?: string; // 정보창을 연 가게
  onOpen: (place: SavedPlace) => void;
  onFind: () => void; // 가게를 찾으러 대화로 돌아간다
};

/** 바탕색으로 나누는 구역. 여행은 붉은 바탕, 여행에 안 든 가게는 모래색 바탕에 모은다. */
type Zone = "trip" | "loose";
const ZONE_COLOR = { trip: "bg-shu-soft", loose: "bg-sand" };

/** 목록의 한 칸. 구역마다 머리, 날짜 제목과 가게, 끝이 차례로 온다. */
type Row = { key: string; zone: Zone } & (
  | { kind: "trip"; trip: Trip; count: number }
  | { kind: "top" }
  | { kind: "bottom" }
  | { kind: "title"; title: string; note?: string; empty?: boolean }
  | { kind: "place"; place: SavedPlace; alone: boolean } // 두 칸으로 놓을 때 옆이 비는지
);

/** 시간대를 안 정한 가게는 그날의 맨 뒤에 둔다. */
const timeOrder = ({ time }: SavedPlace) =>
  time ? TIMES.indexOf(time) : TIMES.length;

/** 다가오는 여행, 여행 밖의 날, 날짜를 안 정한 가게, 지난 날 순서로 늘어놓는다. */
function toRows(saved: SavedPlace[], trips: Trip[], today: string): Row[] {
  const onDay = (day: string | null, zone: Zone): Row[] =>
    saved
      .filter((place) => place.visit === day)
      .toSorted((a, b) => timeOrder(a) - timeOrder(b))
      .map((place, index, places) => ({
        kind: "place",
        key: place.id,
        zone,
        place,
        alone: index % 2 === 0 && index === places.length - 1,
      }));

  /** 여행의 하루하루. 이어지는 빈 날은 "2~7일차" 한 줄로 묶고, 오늘은 찾기 쉽게 따로 둔다. */
  function tripDays(trip: Trip): Row[] {
    const rows: Row[] = [];
    const days = daysBetween(trip.start, trip.end);
    const isEmpty = (day: string) => !saved.some((place) => place.visit === day);
    for (let index = 0; index < days.length; index++) {
      const day = days[index];
      const empty = isEmpty(day);
      let last = index;
      if (empty && day !== today) {
        while (
          last + 1 < days.length &&
          days[last + 1] !== today &&
          isEmpty(days[last + 1])
        ) {
          last++;
        }
      }
      // 끝난 여행은 간 날만 보여준다
      if (!empty || trip.end >= today) {
        const isRange = last > index;
        rows.push(
          {
            kind: "title",
            key: day,
            zone: "trip",
            title: isRange ? `${index + 1}~${last + 1}일차` : `${index + 1}일차`,
            note: isRange
              ? `${dayLabel(day)} ~ ${dayLabel(days[last])}`
              : `${dayLabel(day)}${day === today ? " · 오늘" : ""}`,
            empty,
          },
          ...onDay(day, "trip"),
        );
      }
      index = last;
    }
    return rows;
  }

  const tripRows = (trip: Trip): Row[] => [
    {
      kind: "trip",
      key: `trip-${trip.id}`,
      zone: "trip",
      trip,
      count: saved.filter((place) => isInTrip(trip, place.visit)).length,
    },
    ...tripDays(trip),
    { kind: "bottom", key: `trip-${trip.id}-bottom`, zone: "trip" },
  ];

  const looseZone = (key: string, rows: Row[]): Row[] =>
    rows.length === 0
      ? []
      : [
          { kind: "top", key: `${key}-top`, zone: "loose" },
          ...rows,
          { kind: "bottom", key: `${key}-bottom`, zone: "loose" },
        ];

  const outside = saved
    .flatMap(({ visit }) => (visit === null ? [] : [visit]))
    .filter((day) => !trips.some((trip) => isInTrip(trip, day)));
  const otherDays = [...new Set(outside)].toSorted();
  const dayRows = (day: string): Row[] => [
    {
      kind: "title",
      key: day,
      zone: "loose",
      title: dayLabel(day),
      note: day === today ? "오늘" : day < today ? "지난 날" : undefined,
    },
    ...onDay(day, "loose"),
  ];

  const undated = onDay(null, "loose");
  // 날짜를 정한 가게나 여행이 없으면 제목 없이 가게만 늘어놓는다
  const title: Row[] =
    undated.length > 0 && trips.length + otherDays.length > 0
      ? [
          {
            kind: "title",
            key: "undated",
            zone: "loose",
            title: "날짜 미정",
            note: "가는 날을 고르면 그날로 옮겨져요",
          },
        ]
      : [];
  return [
    ...trips.filter((trip) => trip.end >= today).flatMap(tripRows),
    ...looseZone("coming", otherDays.filter((day) => day >= today).flatMap(dayRows)),
    ...looseZone("undated", [...title, ...undated]),
    ...trips.filter((trip) => trip.end < today).toReversed().flatMap(tripRows),
    ...looseZone("past", otherDays.filter((day) => day < today).toReversed().flatMap(dayRows)),
  ];
}

/** 저장한 가게를 여행과 날짜별로 보여주는 목록. 가게를 누르면 지도에서 하트를 눌렀을 때처럼 정보창을 연다. */
export default function SavedList({ openedId, onOpen, onFind }: Props) {
  const saved = useSaved();
  const trips = useTrips();
  const spots = useSpots();
  const map = useMap();
  // 고치는 여행의 id. 새로 만들 때는 "new"
  const [editing, setEditing] = useState<string | null>(null);
  const [removedId, setRemovedId] = useState<string | null>(null); // 방금 지운 가게
  const today = todayInJapan();

  useEffect(() => {
    if (!removedId) return;
    const timer = setTimeout(() => setRemovedId(null), UNDO_MS);
    return () => clearTimeout(timer);
  }, [removedId]);

  function open(place: SavedPlace) {
    onOpen(place);
    const spot = spots[place.id];
    if (map && spot) centerOn(map, spot, true, SAVED_ZOOM);
  }

  return (
    <div className="@container">
      <button
        onClick={() => setEditing("new")}
        className="w-full rounded-xl border border-dashed border-shu bg-paper px-4 py-3 text-sm font-bold text-shu-dark hover:bg-shu-soft"
      >
        + 여행 만들기
      </button>
      {editing && (
        <TripForm
          trip={trips.find((trip) => trip.id === editing)}
          onDone={() => setEditing(null)}
        />
      )}
      <p className="mt-2 text-xs text-muted">
        가게 {saved.length}곳 · 이 브라우저에만 {MAX_SAVED}곳까지 저장돼요.
      </p>
      {/* 여행이나 날별로 목록을 나누면 날을 바꿀 때마다 구글에 다시 묻게 된다. 한 목록에 두고 바탕색으로 나눈다 */}
      <ul className="grid grid-cols-1 @lg:grid-cols-2">
        {toRows(saved, trips, today).map((row) => {
          const color = ZONE_COLOR[row.zone];
          if (row.kind === "top") {
            return (
              <li
                key={row.key}
                aria-hidden
                className={`col-span-full mt-6 h-2 rounded-t-2xl ${color}`}
              />
            );
          }
          if (row.kind === "bottom") {
            return (
              <li
                key={row.key}
                aria-hidden
                className={`col-span-full h-3 rounded-b-2xl ${color}`}
              />
            );
          }
          if (row.kind === "trip") {
            return (
              <li
                key={row.key}
                className="col-span-full mt-6 flex items-start gap-3 rounded-t-2xl bg-shu px-4 py-3 text-white"
              >
                <div className="min-w-0 flex-1">
                  <h2 className="font-display text-lg font-bold">
                    {row.trip.name}
                  </h2>
                  <p className="text-sm">
                    {periodLabel(row.trip.start, row.trip.end)} · 가게 {row.count}곳
                  </p>
                </div>
                <button
                  onClick={() => setEditing(row.trip.id)}
                  aria-label={`${row.trip.name} 수정`}
                  className="shrink-0 rounded-lg bg-shu-dark px-3 py-1.5 text-sm hover:bg-ink max-md:min-h-10"
                >
                  수정
                </button>
              </li>
            );
          }
          if (row.kind === "title") {
            return (
              <li
                key={row.key}
                className={`col-span-full flex flex-wrap items-baseline gap-x-2 px-4 pb-1 pt-3 text-sm ${color}`}
              >
                <h3 className={`font-bold ${row.empty ? "text-muted" : "text-base"}`}>
                  {row.title}
                </h3>
                {row.note && <span className="text-muted">{row.note}</span>}
                {row.empty && (
                  <span className="ml-auto text-xs text-muted">비어 있음</span>
                )}
              </li>
            );
          }
          const { place } = row;
          return (
            <li
              key={row.key}
              className={`p-2 ${color} ${row.alone ? "@lg:col-span-full" : ""}`}
            >
              <div
                className={`flex h-full flex-col overflow-hidden rounded-2xl border bg-paper shadow-sm ${
                  row.alone ? "@lg:w-[calc(50%-0.5rem)]" : ""
                } ${place.id === openedId ? "border-shu ring-1 ring-shu" : "border-line"}`}
              >
                {/* 가게 칸 전체를 눌러도 열린다. 키보드로는 아래 버튼을 쓴다 */}
                <div
                  onClick={() => open(place)}
                  className="cursor-pointer hover:bg-sand"
                >
                  <GooglePlace placeId={place.id} compact />
                </div>
                <div className="mt-auto flex flex-col gap-2 p-3 text-sm">
                  <TimePicker place={place} />
                  <input
                    value={place.memo}
                    onChange={(event) => writeMemo(place.id, event.target.value)}
                    maxLength={MAX_MEMO}
                    placeholder="메모 남기기"
                    aria-label="메모"
                    className="w-full rounded-lg bg-cream px-3 py-2 hover:bg-sand max-md:text-base"
                  />
                  {/* 날짜는 위의 제목에 있으므로, 정한 가게에는 바꾸는 버튼만 작게 둔다 */}
                  <DayPicker
                    quiet={place.visit !== null}
                    picked={place.visit !== null}
                    chosen={place.visit}
                    label={place.visit ? "날짜 바꾸기" : "날짜 정하기"}
                    clearLabel="날짜 지우기"
                    calendarLabel="가는 날"
                    note={trips.length > 0 ? "옅은 빨간색은 여행 기간이에요." : undefined}
                    openAt={trips.find((trip) => trip.end >= today)?.start}
                    maxDays={MAX_TRIP_DAYS}
                    isMarked={(day) => trips.some((trip) => isInTrip(trip, day))}
                    onPick={(day) => setVisit(place.id, day)}
                    after={
                      <>
                        <button
                          onClick={() => open(place)}
                          className="ml-auto min-h-8 rounded-lg px-1 text-xs font-bold hover:text-shu-dark max-md:min-h-10"
                        >
                          정보 보기
                        </button>
                        <button
                          onClick={() => {
                            removePlace(place.id);
                            setRemovedId(place.id);
                          }}
                          aria-label="저장 목록에서 빼기"
                          className="h-8 w-8 rounded-lg text-muted hover:bg-sand hover:text-ink max-md:h-10 max-md:w-10"
                        >
                          ✕
                        </button>
                      </>
                    }
                  />
                </div>
              </div>
            </li>
          );
        })}
      </ul>
      {saved.length === 0 && (
        <div className="flex flex-col items-center gap-2 px-4 py-12 text-center text-sm">
          <Heart className="h-14 w-14" />
          <p className="mt-1 font-display text-xl font-bold">
            아직 저장한 가게가 없어요
          </p>
          <p className="text-muted">
            마음에 드는 가게에서 ♡ 저장을 누르면
            <br />
            여행 날짜별로 여기에 모여요.
          </p>
          <button
            onClick={onFind}
            className="mt-3 rounded-lg bg-shu px-5 py-2.5 font-bold text-white hover:bg-shu-dark"
          >
            맛집 찾으러 가기
          </button>
        </div>
      )}
      {removedId && !saved.some((place) => place.id === removedId) && (
        <div
          key={removedId}
          role="status"
          className="sticky bottom-0 mt-4 flex items-center gap-3 rounded-xl bg-ink px-4 py-3 text-sm text-white shadow-lg"
        >
          <p className="flex-1">저장 목록에서 뺐어요.</p>
          <button
            autoFocus // 지운 가게의 버튼이 사라지므로 키보드 위치를 여기로 옮긴다
            onClick={() => {
              restorePlace(removedId);
              setRemovedId(null);
            }}
            className="font-bold underline underline-offset-4 focus-visible:outline-white"
          >
            되돌리기
          </button>
        </div>
      )}
    </div>
  );
}
