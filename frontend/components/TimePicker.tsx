import { setTime, TIMES, type SavedPlace } from "@/lib/saved";

/** 그날의 언제 갈지 고르는 버튼. 고른 것을 다시 누르면 지운다. */
export default function TimePicker({ place }: { place: SavedPlace }) {
  return (
    <div role="group" aria-label="시간대" className="flex gap-1">
      {TIMES.map((time) => {
        const isPicked = place.time === time;
        return (
          <button
            key={time}
            type="button"
            onClick={() => setTime(place.id, isPicked ? null : time)}
            aria-pressed={isPicked}
            className={`min-h-9 flex-1 max-md:min-h-10 rounded-lg text-xs ${
              isPicked
                ? "bg-shu-soft font-bold text-shu-dark ring-1 ring-inset ring-shu"
                : "bg-cream text-muted hover:bg-sand"
            }`}
          >
            {time}
          </button>
        );
      })}
    </div>
  );
}
