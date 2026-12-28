import type { Pin, Place } from "@/components/ChatPanel";
import { directionsUrl } from "@/lib/directions";
import { MAX_SAVED, savePlace, useSaved } from "@/lib/saved";

type Props = {
  place: Place;
  origin?: Pin;
  selected: boolean; // 정보창을 연 가게인지
  onSelect: (place: Place) => void;
  highlight?: { title: string; lines: string[] }; // 추천하거나 고른 가게에만 붙는 띠
};

/** 장점과 단점처럼 앞에 기호가 붙는 목록. 기호의 뜻은 화면 낭독기에도 알려준다. */
function Marked({
  items,
  mark,
  label,
  color,
}: {
  items: string[];
  mark: string;
  label: string;
  color: string;
}) {
  return items.map((item, index) => (
    <li key={index} className="flex gap-2">
      <span aria-hidden className={`w-3 shrink-0 text-center font-bold ${color}`}>
        {mark}
      </span>
      <span className="min-w-0">
        <span className="sr-only">{label}: </span>
        {item}
      </span>
    </li>
  ));
}

export default function PlaceCard({
  place,
  origin,
  selected,
  onSelect,
  highlight,
}: Props) {
  const saved = useSaved();
  const isSaved = saved.some((item) => item.id === place.id);
  const isFull = saved.length >= MAX_SAVED;
  const buttonStyle =
    "flex-1 whitespace-nowrap rounded-lg bg-sand px-1 py-2 text-center hover:bg-line";
  const linkStyle = "text-muted underline underline-offset-2 hover:text-ink";

  // 접힌 채로도 무엇이 들어 있는지 알 수 있게 쓴다
  const moreLabel = [
    place.menus.length > 0 && `대표 메뉴 ${place.menus.length}개`,
    place.site?.label,
    "리뷰",
  ]
    .filter(Boolean)
    .join(" · ");

  const summary = [
    place.reviews !== null && `리뷰 ${place.reviews.toLocaleString("ko-KR")}`,
    `${place.distance_m.toLocaleString("ko-KR")}m${place.outside_radius ? " (고른 반경 밖)" : ""}`,
    place.price,
  ].filter(Boolean);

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
            selected ? "bg-shu" : "bg-ink"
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
          {place.hours === "정보 없음" ? "영업시간 정보 없음" : place.hours}
        </p>
        {place.special_days.length > 0 && (
          <ul
            aria-label="평소와 다르게 영업하는 날"
            className="mt-1.5 rounded-lg bg-yuzu px-3 py-2 text-xs leading-5 text-amber-900"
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

      {place.pros.length + place.cons.length > 0 && (
        <ul className="flex flex-col gap-1">
          <Marked items={place.pros} mark="+" label="장점" color="text-matcha" />
          <Marked items={place.cons} mark="−" label="단점" color="text-shu-dark" />
        </ul>
      )}

      {/* 옆 카드와 높이가 달라도 버튼은 같은 줄에 온다 */}
      <div className="mt-auto flex gap-2 border-t border-sand pt-3">
        <button onClick={() => onSelect(place)} className={buttonStyle}>
          정보 보기
        </button>
        {/* 메모까지 지워지지 않게, 삭제는 저장 목록에서만 한다 */}
        <button
          onClick={() => savePlace(place.id)}
          disabled={isSaved || isFull}
          className={`${buttonStyle} disabled:text-muted disabled:hover:bg-sand`}
        >
          {isSaved ? "저장됨" : isFull ? `${MAX_SAVED}곳까지 저장` : "저장"}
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

      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 text-xs">
        <details open={Boolean(highlight)} className="min-w-0 flex-1">
          <summary className="cursor-pointer text-muted hover:text-ink">
            {moreLabel}
          </summary>
          <div className="mt-2 flex flex-col gap-2">
            {place.menus.length > 0 && (
              <ul aria-label="대표 메뉴" className="flex flex-col gap-0.5 text-sm">
                {place.menus.map((menu) => (
                  <li key={menu}>{menu}</li>
                ))}
              </ul>
            )}
            <p className="flex flex-wrap gap-x-4 gap-y-1">
              {place.site ? (
                <a href={place.site.url} target="_blank" rel="noreferrer" className={linkStyle}>
                  {place.site.label} ↗
                </a>
              ) : (
                <span className="text-muted">웹사이트 정보 없음</span>
              )}
              <a href={place.reviews_url} target="_blank" rel="noreferrer" className={linkStyle}>
                리뷰 ↗
              </a>
            </p>
          </div>
        </details>
        {/* 구글 정보를 보여주는 카드에는 출처 링크가 늘 보여야 하므로 접지 않는다 */}
        <a href={place.url} target="_blank" rel="noreferrer" className={linkStyle}>
          Google Maps ↗
        </a>
      </div>
    </article>
  );
}
