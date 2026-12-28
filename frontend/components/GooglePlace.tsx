"use client";

import { useEffect, useRef, useState } from "react";
import { useMapsLibrary } from "@vis.gl/react-google-maps";

type Props = {
  placeId: string;
  compact?: boolean; // 목록에 쓰는 작은 모양
};

/** 구글이 만든 가게 정보. 다른 가게로 바꿀 때는 key를 바꿔 새로 만든다. */
export default function GooglePlace({ placeId, compact = false }: Props) {
  const boxRef = useRef<HTMLDivElement>(null);
  const placesLibrary = useMapsLibrary("places");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const box = boxRef.current;
    if (!box || !placesLibrary) return;

    const details = compact
      ? new placesLibrary.PlaceDetailsCompactElement({
          orientation: "HORIZONTAL",
        })
      : new placesLibrary.PlaceDetailsElement();
    details.style.width = "100%";
    details.style.colorScheme = "light";
    details.append(
      new placesLibrary.PlaceDetailsPlaceRequestElement({ place: placeId }),
      compact
        ? new placesLibrary.PlaceStandardContentElement()
        : new placesLibrary.PlaceAllContentElement(),
    );

    const handleError = () => setFailed(true);
    details.addEventListener("gmp-error", handleError);
    box.append(details);

    return () => {
      details.removeEventListener("gmp-error", handleError);
      details.remove();
    };
  }, [placesLibrary, placeId, compact]);

  if (failed) {
    return (
      <p role="alert" className="p-4 text-sm text-gray-600">
        구글에서 가게 정보를 불러오지 못했어요. 가게가 없어졌거나 하루 사용
        한도를 넘었을 수 있어요.
      </p>
    );
  }
  return <div ref={boxRef} />;
}
