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
  // 검색한 장소는 왼쪽(검색창 아래), 추천 가게는 오른쪽에 띄운다.
  // 지도가 좁으면 검색창을 가리지 않도록 그 아래에 두고, 넓으면 검색창 옆의 남는 자리에 둔다.
  // 휴대폰에서는 추천 가게를 전체 화면으로 띄운다. 검색한 장소는 지도를 가리므로 띄우지 않는다
  const position =
    side === "left"
      ? "absolute left-4 top-32 bottom-8 hidden w-80 rounded-lg md:flex"
      : "fixed inset-0 flex md:absolute md:bottom-4 md:left-auto md:right-4 md:top-28 md:w-80 md:rounded-lg md:@[43rem]:top-4 md:@[43rem]:w-[min(360px,calc(100%-23rem))]";

  return (
    <section
      aria-label={`${name} 정보`}
      className={`visible z-20 flex-col overflow-hidden bg-paper text-ink shadow-lg ${position}`}
    >
      <div className="flex items-center gap-2 border-b border-line p-3">
        <p className="flex-1 truncate text-sm">
          {distance === undefined ? name : `기준 위치에서 ${distance}m`}
        </p>
        <a
          href={directionsUrl(placeId, name, origin)}
          target="_blank"
          rel="noreferrer"
          className="rounded bg-shu px-3 py-1 text-sm text-white"
        >
          길찾기
        </a>
        <button
          onClick={onClose}
          aria-label="닫기"
          className="rounded bg-sand px-3 py-1 text-sm"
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
