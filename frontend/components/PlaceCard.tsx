import type { Pin, Place } from "@/components/ChatPanel";
import { directionsUrl } from "@/lib/directions";

const NO_INFO = "정보 없음";

type Props = {
  place: Place;
  number: number;
  origin?: Pin;
  onSelect: (place: Place) => void;
};

function Row({ label, items }: { label: string; items: string[] }) {
  return (
    <div className="flex gap-2">
      <dt className="w-14 shrink-0 text-gray-500">{label}</dt>
      <dd className="min-w-0 flex-1">
        {items.length === 0 ? (
          <span className="text-gray-500">{NO_INFO}</span>
        ) : (
          items.map((item, index) => <p key={index}>{item}</p>)
        )}
      </dd>
    </div>
  );
}

export default function PlaceCard({ place, number, origin, onSelect }: Props) {
  const linkStyle = "rounded bg-gray-100 px-3 py-1 hover:bg-gray-200";

  return (
    <article
      aria-label={`${number}번 ${place.name}`}
      className="rounded-xl border border-gray-200 bg-white p-3 text-sm shadow-sm"
    >
      <div className="flex items-start gap-2">
        {/* 지도의 번호 표시와 같은 모양 */}
        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-black text-xs font-bold text-white">
          {number}
        </span>
        <h2 className="min-w-0 flex-1 text-base font-bold">{place.name}</h2>
        {place.kind && (
          <span className="shrink-0 rounded-full bg-rose-50 px-2 py-0.5 text-xs text-rose-700">
            {place.kind}
          </span>
        )}
      </div>

      <p className="mt-1">
        {place.rating === null ? "별점 정보 없음" : `★ ${place.rating.toFixed(1)}`}
        {" · "}
        {place.reviews === null
          ? "리뷰 수 정보 없음"
          : `리뷰 ${place.reviews.toLocaleString("ko-KR")}개`}
        {" · "}
        {place.distance_m.toLocaleString("ko-KR")}m
        {place.outside_radius && " (고른 반경 밖)"}
        {place.status && (
          <span
            className={
              place.status === "영업 중"
                ? "font-bold text-green-700"
                : "font-bold text-gray-600"
            }
          >
            {" · "}
            {place.status}
          </span>
        )}
      </p>

      <dl className="mt-2 flex flex-col gap-1 border-t border-gray-200 pt-2">
        <Row
          label="영업시간"
          items={place.hours === NO_INFO ? [] : [place.hours]}
        />
        {place.special_days.length > 0 && (
          <Row label="특별 영업" items={place.special_days} />
        )}
        <Row label="금액" items={place.price ? [place.price] : []} />
        <Row label="특징" items={place.features} />
        <Row label="장점" items={place.pros} />
        <Row label="단점" items={place.cons} />
      </dl>

      <div className="mt-3 flex flex-wrap gap-2">
        <button onClick={() => onSelect(place)} className={linkStyle}>
          정보 보기
        </button>
        <a
          href={place.reviews_url}
          target="_blank"
          rel="noreferrer"
          className={linkStyle}
        >
          리뷰 보기
        </a>
        <a
          href={directionsUrl(place.id, place.name, origin)}
          target="_blank"
          rel="noreferrer"
          className="rounded bg-rose-600 px-3 py-1 text-white"
        >
          길찾기
        </a>
      </div>
      <a
        href={place.url}
        target="_blank"
        rel="noreferrer"
        className="mt-2 inline-block text-xs text-blue-700 underline"
      >
        Google Maps에서 보기
      </a>
    </article>
  );
}
