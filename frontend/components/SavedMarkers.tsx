"use client";

import { useEffect, useRef } from "react";
import {
  AdvancedMarker,
  useMap,
  useMapsLibrary,
} from "@vis.gl/react-google-maps";
import { centerOn, SAVED_ZOOM } from "@/components/MapFocus";
import { fakePlace } from "@/lib/fake";
import {
  rememberSpot,
  useSaved,
  useSpots,
  type SavedPlace,
} from "@/lib/saved";

type Props = {
  hiddenIds: string[]; // 이미 번호로 표시한 가게. 번호 위에 작은 하트를 붙인다
  openedId?: string; // 정보창을 연 가게
  onOpen: (place: SavedPlace) => void;
};

/** 저장한 가게를 지도에 하트로 보여준다. */
export default function SavedMarkers({ hiddenIds, openedId, onOpen }: Props) {
  const saved = useSaved();
  const spots = useSpots();
  const map = useMap();
  const placesLibrary = useMapsLibrary("places");
  const asked = useRef(new Set<string>());

  // 전에 저장한 가게는 위치를 모른다. 화면을 연 동안 가게마다 한 번만 구글에 묻는다
  useEffect(() => {
    for (const { id } of saved) {
      if (spots[id] || asked.current.has(id)) continue;
      const fake = fakePlace(id);
      if (fake) {
        rememberSpot(id, fake);
        continue;
      }
      if (!placesLibrary) continue;
      asked.current.add(id);
      const place = new placesLibrary.Place({ id });
      // 위치만 받아야 요금이 가장 싸다
      place
        .fetchFields({ fields: ["location"] })
        .then(() => {
          if (place.location) rememberSpot(id, place.location.toJSON());
        })
        .catch(() => console.warn("저장한 가게의 위치를 가져오지 못했습니다."));
    }
  }, [placesLibrary, saved, spots]);

  return saved.map((place) => {
    const spot = spots[place.id];
    if (!spot || hiddenIds.includes(place.id)) return null;
    const isOpen = place.id === openedId;
    return (
      <AdvancedMarker
        key={place.id}
        position={spot}
        title={place.memo || "저장한 가게"}
        zIndex={isOpen ? 200 : undefined}
        onClick={() => {
          onOpen(place);
          if (map) centerOn(map, spot, true, SAVED_ZOOM);
        }}
      >
        <div className="relative">
          {isOpen && <Ripple />}
          <Heart
            className={`relative transition-[width,height] duration-300 motion-reduce:transition-none ${
              isOpen ? "h-14 w-14" : "h-8 w-8"
            }`}
          />
        </div>
      </AdvancedMarker>
    );
  });
}

/** 고른 자리에서 물결이 세 번 퍼지고 사라진다. */
export function Ripple() {
  return (
    <span
      aria-hidden
      className="absolute inset-0 animate-ping rounded-full bg-shu/60 [animation-fill-mode:forwards] [animation-iteration-count:3] motion-reduce:hidden"
    />
  );
}

/** 채워진 하트. 지도의 글자나 번호와 섞이지 않게 흰 테두리를 두른다 */
export function Heart({ className }: { className: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden
      className={`fill-shu stroke-white drop-shadow ${className}`}
      strokeWidth={2}
      strokeLinejoin="round"
    >
      <path d="M12 21C5 15.5 2 12 2 8a5.3 5.3 0 0 1 10-2.5A5.3 5.3 0 0 1 22 8c0 4-3 7.5-10 13Z" />
    </svg>
  );
}
