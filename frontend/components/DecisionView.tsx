"use client";

import { useState } from "react";
import type { Pin, Place } from "@/components/ChatPanel";
import GoogleMapsName from "@/components/GoogleMapsName";
import PlaceCard from "@/components/PlaceCard";
import ReplyText from "@/components/ReplyText";
import type { Decision } from "@/lib/reply";

type Props = {
  decision: Decision;
  places: Place[];
  origin?: Pin;
  selectedId?: string;
  onSelect: (place: Place) => void;
};

/** 추천한 가게는 크게, 다른 후보는 작게 보여준다. */
export default function DecisionView({
  decision,
  places,
  origin,
  selectedId,
  onSelect,
}: Props) {
  const main = places.find((place) => place.number === decision.main.number);
  const others = places.filter((place) => place !== main);

  return (
    <>
      {decision.intro && <ReplyText text={decision.intro} />}
      {main && (
        <PlaceCard
          place={main}
          origin={origin}
          selected={main.id === selectedId}
          onSelect={onSelect}
          highlight={{
            title: decision.kind === "추천" ? "돗치의 추천" : "선택한 가게",
            lines: decision.main.reasons,
          }}
        />
      )}
      {others.length > 0 && (
        <h2 className="mt-1 text-xs font-bold text-muted">다른 후보</h2>
      )}
      {others.map((place) => (
        <OtherPlace
          key={place.id}
          place={place}
          reasons={
            decision.others.find((pick) => pick.number === place.number)
              ?.reasons ?? []
          }
          origin={origin}
          selected={place.id === selectedId}
          onSelect={onSelect}
        />
      ))}
      {decision.outro && <ReplyText text={decision.outro} />}
    </>
  );
}

type OtherProps = {
  place: Place;
  reasons: string[];
  origin?: Pin;
  selected: boolean;
  onSelect: (place: Place) => void;
};

/** 한두 줄로 줄인 카드. "자세히"를 누르면 전체 카드로 바뀐다. */
function OtherPlace({ place, reasons, origin, selected, onSelect }: OtherProps) {
  const [open, setOpen] = useState(false);

  if (open) {
    return (
      <PlaceCard
        place={place}
        origin={origin}
        selected={selected}
        onSelect={onSelect}
      />
    );
  }
  return (
    <article
      aria-label={`${place.number}번 ${place.name}`}
      className="flex items-start gap-2 rounded-2xl border border-line bg-paper p-3 text-sm"
    >
      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-badge text-xs font-bold text-white">
        {place.number}
      </span>
      <div className="min-w-0 flex-1">
        <h3 className="font-bold leading-6">{place.name}</h3>
        <p className="text-muted">
          {place.rating !== null && `★ ${place.rating.toFixed(1)} · `}
          {place.distance_m.toLocaleString("ko-KR")}m
        </p>
        {reasons.map((reason) => (
          <p key={reason}>{reason}</p>
        ))}
        {/* 구글 별점을 보여주므로 출처 링크를 함께 둔다 */}
        <a
          href={place.url}
          target="_blank"
          rel="noreferrer"
          className="mt-1 inline-block text-xs text-muted underline underline-offset-2 hover:text-ink"
        >
          <GoogleMapsName /> ↗
        </a>
      </div>
      <button
        onClick={() => setOpen(true)}
        aria-label={`${place.name} 자세히`}
        className="shrink-0 rounded-lg bg-sand px-3 py-1.5 hover:bg-line"
      >
        자세히
      </button>
    </article>
  );
}
