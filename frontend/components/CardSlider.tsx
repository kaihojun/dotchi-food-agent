"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import type { Pin, Place } from "@/components/ChatPanel";
import PlaceCard from "@/components/PlaceCard";

const SETTLE_MS = 300;

type Props = {
  places: Place[];
  origin?: Pin;
  selectedId?: string;
  onSelect: (place: Place) => void;
  onView: (place: Place) => void; // 넘기기를 멈추고 보고 있는 가게
};

/** 비교할 카드를 한 장씩 옆으로 넘겨 본다. */
export default function CardSlider({
  places,
  origin,
  selectedId,
  onSelect,
  onView,
}: Props) {
  const listRef = useRef<HTMLUListElement>(null);
  const [index, setIndex] = useState(0);
  const count = places.length;
  // 가는 날을 바꾸면 같은 가게의 영업시간만 바뀐다. 그때는 카드를 넘기거나 지도를 옮기지 않는다
  const ids = places.map((place) => place.id).join(" ");

  // 카드가 멈춘 뒤에 알린다. 빠르게 지나친 가게의 정보까지 구글에 요청하지 않기 위해서다
  const reportView = useEffectEvent(() => onView(places[index]));
  useEffect(() => {
    const timer = setTimeout(() => reportView(), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [index, ids]);

  // 지도의 번호를 눌러 가게를 고르면 그 카드로 넘긴다
  useEffect(() => {
    const target = ids.split(" ").indexOf(selectedId ?? "");
    if (target >= 0) showCard(listRef.current, target);
  }, [selectedId, ids]);

  function handleScroll() {
    const list = listRef.current;
    if (!list || list.clientWidth === 0) return;
    const next = Math.round(list.scrollLeft / list.clientWidth);
    setIndex(Math.min(Math.max(next, 0), count - 1));
  }

  const arrow =
    "flex h-9 w-9 items-center justify-center rounded-full border border-line-strong bg-paper text-xl leading-none hover:bg-sand disabled:opacity-40 disabled:hover:bg-paper max-md:h-10 max-md:w-10";

  return (
    <div className="-mx-4">
      {/* 카드가 길어도 다른 가게가 더 있는지 바로 보이게 위에 둔다 */}
      <div className="mb-1 flex items-center justify-center gap-4 text-sm">
        <button
          onClick={() => showCard(listRef.current, index - 1)}
          disabled={index === 0}
          aria-label="이전 가게"
          className={arrow}
        >
          ‹
        </button>
        <p
          aria-live="polite"
          aria-label="보고 있는 카드"
          className="min-w-10 text-center tabular-nums"
        >
          {index + 1} / {count}
        </p>
        <button
          onClick={() => showCard(listRef.current, index + 1)}
          disabled={index === count - 1}
          aria-label="다음 가게"
          className={arrow}
        >
          ›
        </button>
      </div>
      <ul
        ref={listRef}
        onScroll={handleScroll}
        aria-label={`비교할 가게 ${count}곳`}
        className="relative flex snap-x snap-mandatory overflow-x-auto py-1 [scrollbar-width:none]"
      >
        {places.map((place, order) => (
          <li
            key={place.id}
            inert={order !== index} // 화면 밖의 카드는 Tab 키로 가지 않게 한다
            className="flex w-full shrink-0 snap-center px-4"
          >
            <PlaceCard
              place={place}
              origin={origin}
              selected={place.id === selectedId}
              onSelect={onSelect}
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

function showCard(list: HTMLUListElement | null, index: number) {
  if (!list) return;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  list.scrollTo({
    left: index * list.clientWidth,
    behavior: reduced ? "auto" : "smooth",
  });
}
