"use client";

import { useEffect, useRef } from "react";
import { useMapsLibrary } from "@vis.gl/react-google-maps";
import type { Pin } from "@/components/ChatPanel";

type Props = {
  placeId: string;
  name: string;
  side: "left" | "right";
  origin?: Pin;
  distance?: number;
  onClose: () => void;
};

export default function PlacePanel({
  placeId,
  name,
  side,
  origin,
  distance,
  onClose,
}: Props) {
  const boxRef = useRef<HTMLDivElement>(null);
  const placesLibrary = useMapsLibrary("places");

  useEffect(() => {
    const box = boxRef.current;
    if (!box || !placesLibrary) return;

    // 구글이 만든 가게 정보창
    const details = new placesLibrary.PlaceDetailsElement();
    const request = new placesLibrary.PlaceDetailsPlaceRequestElement({
      place: placeId,
    });
    const content = new placesLibrary.PlaceAllContentElement();

    details.style.width = "100%";
    details.style.colorScheme = "light";
    details.append(request, content);
    box.append(details);

    return () => details.remove();
  }, [placesLibrary, placeId]);

  const directions = new URLSearchParams({
    api: "1",
    destination: name,
    destination_place_id: placeId,
  });
  if (origin) directions.set("origin", `${origin.lat},${origin.lng}`);

  // 검색한 장소는 왼쪽(검색창 아래), 추천 가게는 오른쪽에 띄운다
  const position =
    side === "left" ? "left-4 top-32 bottom-28 w-80" : "inset-y-4 right-4 w-[360px]";

  return (
    <section
      aria-label={`${name} 정보`}
      className={`absolute z-10 flex max-w-[calc(100%-2rem)] flex-col overflow-hidden rounded-lg bg-white text-black shadow-lg ${position}`}
    >
      <div className="flex items-center gap-2 border-b p-3">
        <p className="flex-1 truncate text-sm">
          {distance === undefined ? name : `기준 위치에서 ${distance}m`}
        </p>
        <a
          href={`https://www.google.com/maps/dir/?${directions}`}
          target="_blank"
          rel="noreferrer"
          className="rounded bg-rose-600 px-3 py-1 text-sm text-white"
        >
          길찾기
        </a>
        <button
          onClick={onClose}
          aria-label="닫기"
          className="rounded bg-gray-100 px-3 py-1 text-sm"
        >
          ✕
        </button>
      </div>
      <div ref={boxRef} className="min-h-0 flex-1 overflow-y-auto" />
    </section>
  );
}
