"use client";

import { useEffect, useRef, useState } from "react";
import { useMapsLibrary } from "@vis.gl/react-google-maps";
import FakeGooglePlace from "@/components/FakeGooglePlace";
import { fakePlace } from "@/lib/fake";

type Props = {
  placeId: string;
  compact?: boolean; // 저장 목록의 카드에 쓰는 작은 모양
};

/** 구글이 만든 가게 정보. 다른 가게로 바꿀 때는 key를 바꿔 새로 만든다. */
export default function GooglePlace({ placeId, compact = false }: Props) {
  const fake = fakePlace(placeId);
  if (fake) return <FakeGooglePlace place={fake} compact={compact} />;
  return <RealGooglePlace placeId={placeId} compact={compact} />;
}

function RealGooglePlace({ placeId, compact }: Required<Props>) {
  const boxRef = useRef<HTMLDivElement>(null);
  const placesLibrary = useMapsLibrary("places");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const box = boxRef.current;
    if (!box || !placesLibrary) return;

    const details = compact
      ? new placesLibrary.PlaceDetailsCompactElement({
          // 휴대폰에서는 낮은 모양을 써서 카드 한 장이 화면을 다 차지하지 않게 한다. 좁으면 구글이 사진을 뺀다
          orientation: matchMedia("(min-width: 48rem)").matches
            ? "VERTICAL"
            : "HORIZONTAL",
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
      <p role="alert" className="p-4 text-sm text-muted">
        구글에서 가게 정보를 불러오지 못했어요. 가게가 없어졌거나 하루 사용
        한도를 넘었을 수 있어요.
      </p>
    );
  }
  return <div ref={boxRef} />;
}
