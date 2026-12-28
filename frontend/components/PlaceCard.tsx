import type { Pin, Place } from "@/components/ChatPanel";
import { directionsUrl } from "@/lib/directions";
import { MAX_SAVED, savePlace, useSaved } from "@/lib/saved";

type Props = {
  place: Place;
  origin?: Pin;
  selected: boolean; // 정보창을 연 가게인지
  onSelect: (place: Place) => void;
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

export default function PlaceCard({ place, origin, selected, onSelect }: Props) {
  const saved = useSaved();
  const isSaved = saved.some((item) => item.id === place.id);
  const isFull = saved.length >= MAX_SAVED;
  const buttonStyle =
    "flex-1 rounded-lg bg-gray-100 px-3 py-2 text-center hover:bg-gray-200";
  const linkStyle = "text-gray-600 underline underline-offset-2 hover:text-black";

  const summary = [
    place.reviews !== null && `리뷰 ${place.reviews.toLocaleString("ko-KR")}`,
    `${place.distance_m.toLocaleString("ko-KR")}m${place.outside_radius ? " (고른 반경 밖)" : ""}`,
    place.price,
  ].filter(Boolean);

  return (
    <article
      aria-label={`${place.number}번 ${place.name}`}
      // relative가 없으면 sr-only 글자가 스크롤 영역을 벗어나 페이지가 길어진다
      className={`relative flex flex-col gap-3 rounded-2xl border bg-white p-4 text-sm shadow-sm ${
        selected ? "border-rose-600 ring-1 ring-rose-600" : "border-gray-200"
      }`}
    >
      <div className="flex items-start gap-2">
        {/* 지도의 번호 표시와 같은 모양 */}
        <span
          className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white ${
            selected ? "bg-rose-600" : "bg-black"
          }`}
        >
          {place.number}
        </span>
        <h2 className="min-w-0 flex-1 text-base font-bold leading-6">
          {place.name}
        </h2>
        {place.kind && (
          <span className="shrink-0 rounded-full bg-rose-50 px-2 py-0.5 text-xs text-rose-700">
            {place.kind}
          </span>
        )}
      </div>

      <div>
        <p className="mb-1 text-gray-600">
          <span className="font-bold text-black">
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
                place.status === "영업 중" ? "text-green-700" : "text-gray-600"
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
            className="mt-1.5 rounded-lg bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-900"
          >
            {place.special_days.map((day) => (
              <li key={day}>{day}</li>
            ))}
          </ul>
        )}
      </div>

      {place.menus.length > 0 && (
        <div>
          <h3 className="text-xs font-bold text-gray-500">대표 메뉴</h3>
          <ul className="mt-1 flex flex-col gap-0.5">
            {place.menus.map((menu) => (
              <li key={menu}>{menu}</li>
            ))}
          </ul>
        </div>
      )}

      {place.features.length > 0 && (
        <ul aria-label="특징" className="flex flex-wrap gap-1.5">
          {place.features.map((feature, index) => (
            <li key={index} className="rounded-md bg-gray-100 px-2 py-1 text-xs">
              {feature}
            </li>
          ))}
        </ul>
      )}

      {place.pros.length + place.cons.length > 0 && (
        <ul className="flex flex-col gap-1">
          <Marked items={place.pros} mark="+" label="장점" color="text-green-700" />
          <Marked items={place.cons} mark="−" label="단점" color="text-rose-700" />
        </ul>
      )}

      <div className="flex gap-2 border-t border-gray-100 pt-3">
        <button onClick={() => onSelect(place)} className={buttonStyle}>
          정보 보기
        </button>
        {/* 메모까지 지워지지 않게, 삭제는 저장 목록에서만 한다 */}
        <button
          onClick={() => savePlace(place.id)}
          disabled={isSaved || isFull}
          className={`${buttonStyle} disabled:text-gray-500 disabled:hover:bg-gray-100`}
        >
          {isSaved ? "저장됨" : isFull ? `${MAX_SAVED}곳까지 저장` : "저장"}
        </button>
        <a
          href={directionsUrl(place.id, place.name, origin)}
          target="_blank"
          rel="noreferrer"
          className="flex-1 rounded-lg bg-rose-600 px-3 py-2 text-center text-white hover:bg-rose-700"
        >
          길찾기
        </a>
      </div>

      <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {place.site ? (
          <a href={place.site.url} target="_blank" rel="noreferrer" className={linkStyle}>
            {place.site.label} ↗
          </a>
        ) : (
          <span className="text-gray-500">웹사이트 정보 없음</span>
        )}
        <a href={place.reviews_url} target="_blank" rel="noreferrer" className={linkStyle}>
          리뷰 ↗
        </a>
        <a href={place.url} target="_blank" rel="noreferrer" className={linkStyle}>
          Google Maps ↗
        </a>
      </p>
    </article>
  );
}
