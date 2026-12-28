import { useState } from "react";
import type { Pin } from "@/components/ChatPanel";
import SaveNote from "@/components/SaveNote";
import { MAX_SAVED, removePlace, savePlace, useSaved } from "@/lib/saved";

type Props = {
  placeId: string;
  name?: string; // 지도에서 누른 장소는 이름을 모른다. 구글 정보창의 이름은 읽어 올 수 없다
  pin?: Pin; // 아직 위치를 모르면 없다
  onPlacePin: (pin: Pin) => void;
};

/** 지도에서 누르거나 검색하거나 저장한 장소의 정보창에 붙는 버튼. */
export default function PlaceActions({
  placeId,
  name = "이 장소",
  pin,
  onPlacePin,
}: Props) {
  const saved = useSaved();
  const [noting, setNoting] = useState(false); // 날짜와 메모를 고르는 중인지
  const savedPlace = saved.find((item) => item.id === placeId);
  const isFull = !savedPlace && saved.length >= MAX_SAVED;
  const buttonStyle =
    "flex-1 whitespace-nowrap rounded-lg bg-sand px-2 py-2 text-center hover:bg-line disabled:text-muted disabled:hover:bg-sand max-md:py-2.5";

  return (
    <div className="flex flex-col gap-2 border-b border-line p-3 text-sm">
      <div className="flex gap-2">
        <button
          onClick={() => {
            if (savedPlace) removePlace(placeId);
            else if (pin) savePlace(placeId, pin, null);
            setNoting(!savedPlace);
          }}
          disabled={isFull || (!savedPlace && !pin)}
          className={buttonStyle}
        >
          {isFull ? (
            `${MAX_SAVED}곳까지 저장`
          ) : (
            <>
              <span aria-hidden className="mr-1 text-base leading-none text-shu">
                {savedPlace ? "♥" : "♡"}
              </span>
              {savedPlace ? "저장됨" : "저장"}
            </>
          )}
        </button>
        <button
          onClick={() => pin && onPlacePin(pin)}
          disabled={!pin}
          className={buttonStyle}
        >
          핀 꽂기
        </button>
      </div>
      {savedPlace && (
        <SaveNote
          place={{ name, closed: false }}
          saved={savedPlace}
          open={noting}
          onOpen={setNoting}
        />
      )}
    </div>
  );
}
