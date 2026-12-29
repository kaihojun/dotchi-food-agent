import { useContext, useState } from "react";
import type { Pin, Place } from "@/components/ChatPanel";
import GoogleMapsName from "@/components/GoogleMapsName";
import SaveNote from "@/components/SaveNote";
import VisitPicker, { VisitContext } from "@/components/VisitPicker";
import { directionsUrl } from "@/lib/directions";
import { MAX_SAVED, removePlace, savePlace, useSaved } from "@/lib/saved";

type Props = {
  place: Place;
  origin?: Pin;
  selected: boolean; // 정보창을 연 가게인지
  onSelect: (place: Place) => void;
  highlight?: { title: string; lines: string[] }; // 추천하거나 고른 가게에만 붙는 띠
};

/** 장점이나 단점을 제목과 색이 있는 칸에 모은다. 없으면 칸도 만들지 않는다. */
function Points({
  title,
  items,
  mark,
  box,
  color,
}: {
  title: string;
  items: string[];
  mark: string;
  box: string;
  color: string;
}) {
  if (items.length === 0) return null;
  return (
    <section aria-label={title} className={`rounded-lg px-3 py-2.5 ${box}`}>
      <h3 className={`mb-1 text-xs font-bold ${color}`}>
        <span aria-hidden>{mark} </span>
        {title}
      </h3>
      <ul className="flex flex-col gap-1 leading-5">
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

/** "塩そば (소금 소바)"에서 읽을 수 있는 한국어를 앞에 크게, 주문할 때 볼 일본어를 뒤에 둔다. */
function Menu({ name }: { name: string }) {
  const [, japanese, korean] = name.match(/^(.+) \(([^()]*[가-힣][^()]*)\)$/) ?? [];
  return (
    <li className="flex flex-wrap items-baseline gap-x-2">
      <span className="font-bold">{korean ?? name}</span>
      {japanese && (
        <span lang="ja" className="text-xs text-muted">
          {japanese}
        </span>
      )}
    </li>
  );
}

export default function PlaceCard({
  place,
  origin,
  selected,
  onSelect,
  highlight,
}: Props) {
  const saved = useSaved();
  const { visit } = useContext(VisitContext);
  const savedPlace = saved.find((item) => item.id === place.id);
  const isSaved = savedPlace !== undefined;
  const [noting, setNoting] = useState(false); // 날짜와 메모를 고르는 중인지
  const isFull = saved.length >= MAX_SAVED;
  const buttonStyle =
    "flex-1 whitespace-nowrap rounded-lg bg-sand px-1 py-2 text-center hover:bg-line max-md:py-2.5";

  // 받은 링크만 보여준다. 없는 웹사이트도 정보창에는 있을 수 있어 "없음"이라고 쓰지 않는다
  const links = [
    ...(place.site ? [place.site] : []),
    { label: "리뷰", url: place.reviews_url },
    // 구글 정보를 보여주는 카드에는 출처 링크가 늘 있어야 한다
    { label: "Google Maps", url: place.url },
  ];

  const summary = [
    place.reviews !== null && `리뷰 ${place.reviews.toLocaleString("ko-KR")}`,
    `${place.distance_m.toLocaleString("ko-KR")}m${place.outside_radius ? " (고른 반경 밖)" : ""}`,
    place.price,
  ].filter(Boolean);

  const hours = (
    <p>
      {place.status && (
        <span
          className={`font-bold ${
            place.status === "영업 중" ? "text-matcha" : "text-muted"
          }`}
        >
          {place.status} ·{" "}
        </span>
      )}
      <span className={place.closed ? "font-bold text-shu-dark" : ""}>
        {place.hours === "정보 없음" ? "영업시간 정보 없음" : place.hours}
      </span>
    </p>
  );

  return (
    <article
      aria-label={`${place.number}번 ${place.name}`}
      // relative가 없으면 sr-only 글자가 스크롤 영역을 벗어나 페이지가 길어진다
      className={`relative flex w-full flex-col gap-3 rounded-2xl border bg-paper p-4 text-sm shadow-sm ${
        selected || highlight
          ? "border-shu ring-1 ring-shu"
          : "border-line"
      }`}
    >
      {highlight && (
        <div className="-mx-4 -mt-4 rounded-t-2xl bg-shu px-4 py-3 text-white">
          <p className="font-display text-base font-bold">{highlight.title}</p>
          {highlight.lines.length > 0 && (
            <ul className="mt-1 flex flex-col gap-0.5">
              {highlight.lines.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {/* 카드가 좁으면 종류 표시는 이름 아래로 내려간다 */}
      <div className="flex flex-wrap items-start gap-2">
        {/* 지도의 번호 표시와 같은 모양 */}
        <span
          className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white ${
            selected ? "bg-shu" : "bg-badge"
          }`}
        >
          {place.number}
        </span>
        <h2 className="min-w-0 flex-1 basis-40 text-base font-bold leading-6">
          {place.name}
        </h2>
        {place.kind && (
          <span className="shrink-0 rounded-full bg-shu-soft px-2 py-0.5 text-xs text-shu-dark">
            {place.kind}
          </span>
        )}
      </div>

      <div>
        <p className="mb-1 text-muted">
          <span className="font-bold text-ink">
            {place.rating === null ? "별점 없음" : `★ ${place.rating.toFixed(1)}`}
          </span>
          {summary.map((text, index) => (
            <span key={index}> · {text}</span>
          ))}
        </p>
        {/* 영업시간을 모르는 가게는 다른 날도 알 수 없다 */}
        {place.hours === "정보 없음" ? hours : <VisitPicker hours={hours} />}
        {place.special_days.length > 0 && (
          <ul
            aria-label="평소와 다르게 영업하는 날"
            className="mt-2 rounded-lg bg-yuzu px-3 py-2 text-xs leading-5 text-amber-900"
          >
            {place.special_days.map((day) => (
              <li key={day}>{day}</li>
            ))}
          </ul>
        )}
      </div>

      {place.features.length > 0 && (
        <ul aria-label="특징" className="flex flex-wrap gap-1.5">
          {place.features.map((feature, index) => (
            <li key={index} className="rounded-md bg-sand px-2 py-1 text-xs">
              {feature}
            </li>
          ))}
        </ul>
      )}

      {place.menus.length > 0 && (
        <section aria-label="대표 메뉴" className="border-t border-line pt-3">
          <h3 className="mb-1.5 text-xs font-bold text-muted">대표 메뉴</h3>
          <ul className="flex flex-col gap-1">
            {place.menus.map((menu) => (
              <Menu key={menu} name={menu} />
            ))}
          </ul>
        </section>
      )}

      {place.pros.length + place.cons.length > 0 && (
        // 카드가 좁거나 한쪽만 있으면 한 줄을 다 쓴다
        <div className="grid grid-cols-[repeat(auto-fit,minmax(8rem,1fr))] gap-2">
          <Points
            title="장점"
            items={place.pros}
            mark="+"
            box="bg-matcha-soft"
            color="text-matcha"
          />
          <Points
            title="단점"
            items={place.cons}
            mark="−"
            box="bg-shu-soft"
            color="text-shu-dark"
          />
        </div>
      )}

      {/* 옆 카드와 높이가 달라도 버튼은 같은 줄에 온다 */}
      <div className="mt-auto flex gap-2 border-t border-sand pt-3">
        <button onClick={() => onSelect(place)} className={buttonStyle}>
          정보 보기
        </button>
        <button
          onClick={() => {
            if (isSaved) removePlace(place.id);
            else savePlace(place.id, place, visit);
            setNoting(!isSaved);
          }}
          disabled={!isSaved && isFull}
          className={`${buttonStyle} disabled:text-muted disabled:hover:bg-sand`}
        >
          {isSaved || !isFull ? (
            <>
              {/* 지도의 하트와 같은 표시. 저장하면 채워진다 */}
              <span aria-hidden className="mr-1 text-base leading-none text-shu">
                {isSaved ? "♥" : "♡"}
              </span>
              {isSaved ? "저장됨" : "저장"}
            </>
          ) : (
            `${MAX_SAVED}곳까지 저장`
          )}
        </button>
        <a
          href={directionsUrl(place.id, place.name, origin)}
          target="_blank"
          rel="noreferrer"
          // 빨간 버튼은 추천하거나 고른 가게에만 써서 눈길이 흩어지지 않게 한다
          className={
            highlight
              ? "flex-1 whitespace-nowrap rounded-lg bg-shu px-1 py-2 text-center text-white hover:bg-shu-dark"
              : buttonStyle
          }
        >
          길찾기
        </a>
      </div>

      {savedPlace && (
        <SaveNote
          place={place}
          saved={savedPlace}
          open={noting}
          onOpen={setNoting}
        />
      )}

      <ul aria-label="링크" className="-my-1.5 flex flex-wrap gap-x-5 max-md:-my-3">
        {links.map((link) => (
          <li key={link.label}>
            <a
              href={link.url}
              target="_blank"
              rel="noreferrer"
              className={`inline-block whitespace-nowrap py-1.5 text-xs underline underline-offset-4 hover:text-ink max-md:py-3 ${
                link.label === "Google Maps" ? "text-[#1f1f1f]" : "font-bold text-shu-dark"
              }`}
            >
              {link.label === "Google Maps" ? <GoogleMapsName /> : link.label} ↗
            </a>
          </li>
        ))}
      </ul>
    </article>
  );
}
