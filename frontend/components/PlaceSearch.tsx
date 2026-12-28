"use client";

import { useEffect, useRef } from "react";
import { useMap, useMapsLibrary } from "@vis.gl/react-google-maps";
import type { Pin } from "@/components/ChatPanel";

type Props = {
  onSelect: (pin: Pin, name: string, placeId: string) => void;
};

export default function PlaceSearch({ onSelect }: Props) {
  const boxRef = useRef<HTMLDivElement>(null);
  const map = useMap();
  const placesLibrary = useMapsLibrary("places");

  useEffect(() => {
    const box = boxRef.current;
    if (!box || !map || !placesLibrary) return;

    // 구글이 만든 검색창 (자동완성 목록 포함)
    const search = new placesLibrary.PlaceAutocompleteElement({
      includedRegionCodes: ["jp"],
      requestedLanguage: "ko",
    });
    search.placeholder = "역이나 지역 이름으로 위치 옮기기";
    search.style.width = "100%";
    search.style.colorScheme = "light";

    async function handleSelect(
      event: google.maps.places.PlacePredictionSelectEvent,
    ) {
      try {
        const place = event.placePrediction.toPlace();
        await place.fetchFields({ fields: ["displayName", "location"] });
        if (!place.location) return;

        const pin = place.location.toJSON();
        onSelect(pin, place.displayName ?? "선택한 장소", place.id);
        map?.panTo(pin);
        map?.setZoom(15);
      } catch (error) {
        console.error("장소 정보를 가져오지 못했습니다.", error);
      }
    }

    function handleError() {
      console.error("장소 검색이 거부됐습니다. API 키를 확인하세요.");
    }

    search.addEventListener("gmp-select", handleSelect);
    search.addEventListener("gmp-error", handleError);
    box.append(search);

    return () => {
      search.removeEventListener("gmp-select", handleSelect);
      search.removeEventListener("gmp-error", handleError);
      search.remove();
    };
  }, [map, placesLibrary, onSelect]);

  return <div ref={boxRef} className="w-full rounded bg-paper shadow" />;
}
