import { useMap } from "@vis.gl/react-google-maps";
import GooglePlace from "@/components/GooglePlace";
import { centerOn, SAVED_ZOOM } from "@/components/MapFocus";
import {
  MAX_MEMO,
  MAX_SAVED,
  removePlace,
  useSaved,
  useSpots,
  writeMemo,
  type SavedPlace,
} from "@/lib/saved";

type Props = {
  openedId?: string; // 정보창을 연 가게
  onOpen: (place: SavedPlace) => void;
};

/** 저장한 가게 목록. 가게를 누르면 지도에서 하트를 눌렀을 때처럼 정보창을 연다. */
export default function SavedList({ openedId, onOpen }: Props) {
  const saved = useSaved();
  const spots = useSpots();
  const map = useMap();

  function open(place: SavedPlace) {
    onOpen(place);
    const spot = spots[place.id];
    if (map && spot) centerOn(map, spot, true, SAVED_ZOOM);
  }

  if (saved.length === 0) {
    return (
      <p className="text-sm text-muted">
        아직 저장한 가게가 없어요. 추천 카드에서 &ldquo;저장&rdquo;을 눌러
        보세요.
      </p>
    );
  }

  return (
    <>
      <p className="text-sm text-muted">
        이 브라우저에만 {MAX_SAVED}곳까지 저장돼요.
      </p>
      <ul className="mt-3 flex flex-col gap-3">
        {saved.map((place) => (
          <li
            key={place.id}
            className={`overflow-hidden rounded-xl border shadow-sm ${
              place.id === openedId ? "border-shu ring-1 ring-shu" : "border-line"
            }`}
          >
            {/* 가게 칸 전체를 눌러도 열린다. 키보드로는 아래 버튼을 쓴다 */}
            <div
              onClick={() => open(place)}
              className="cursor-pointer hover:bg-sand"
            >
              <GooglePlace placeId={place.id} compact />
            </div>
            <div className="flex items-center gap-2 border-t border-line p-2 text-sm">
              <input
                value={place.memo}
                onChange={(event) => writeMemo(place.id, event.target.value)}
                maxLength={MAX_MEMO}
                placeholder="메모 (예: 둘째 날 점심)"
                aria-label="메모"
                className="min-w-0 flex-1 rounded border border-line-strong px-2 py-1"
              />
              <button
                onClick={() => open(place)}
                className="shrink-0 rounded bg-sand px-3 py-1 hover:bg-line"
              >
                정보 보기
              </button>
              <button
                onClick={() => removePlace(place.id)}
                className="shrink-0 rounded bg-sand px-3 py-1 hover:bg-line"
              >
                삭제
              </button>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
