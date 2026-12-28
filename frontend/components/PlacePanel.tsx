"use client";

import type { Pin } from "@/components/ChatPanel";
import GooglePlace from "@/components/GooglePlace";
import { directionsUrl } from "@/lib/directions";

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
          href={directionsUrl(placeId, name, origin)}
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
      <div className="min-h-0 flex-1 overflow-y-auto">
        <GooglePlace key={placeId} placeId={placeId} />
      </div>
    </section>
  );
}
