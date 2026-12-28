import GooglePlace from "@/components/GooglePlace";
import {
  MAX_MEMO,
  MAX_SAVED,
  removePlace,
  useSaved,
  writeMemo,
} from "@/lib/saved";

export default function SavedList() {
  const saved = useSaved();

  if (saved.length === 0) {
    return (
      <p className="text-sm text-gray-600">
        아직 저장한 가게가 없어요. 추천 카드에서 &ldquo;저장&rdquo;을 눌러
        보세요.
      </p>
    );
  }

  return (
    <>
      <p className="text-sm text-gray-600">
        이 브라우저에만 {MAX_SAVED}곳까지 저장돼요.
      </p>
      <ul className="mt-3 flex flex-col gap-3">
        {saved.map((place) => (
          <li
            key={place.id}
            className="overflow-hidden rounded-xl border border-gray-200 shadow-sm"
          >
            <GooglePlace placeId={place.id} compact />
            <div className="flex items-center gap-2 border-t border-gray-200 p-2 text-sm">
              <input
                value={place.memo}
                onChange={(event) => writeMemo(place.id, event.target.value)}
                maxLength={MAX_MEMO}
                placeholder="메모 (예: 둘째 날 점심)"
                aria-label="메모"
                className="min-w-0 flex-1 rounded border border-gray-300 px-2 py-1"
              />
              <button
                onClick={() => removePlace(place.id)}
                className="rounded bg-gray-100 px-3 py-1 hover:bg-gray-200"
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
