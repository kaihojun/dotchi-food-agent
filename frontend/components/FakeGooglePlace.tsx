import type { FakePlace } from "@/lib/fake";

type Props = {
  place: FakePlace;
  compact: boolean;
};

const REVIEWS = [
  ["가짜 손님 1", "국물이 진하고 친절했어요."],
  ["가짜 손님 2", "점심에는 20분쯤 기다렸어요."],
  ["가짜 손님 3", "혼자 가기 좋은 곳이에요."],
];

/** 가짜 서버로 시험할 때 구글 정보 대신 보여주는 칸. 구글에 요청하지 않는다. 크기와 배치만 구글과 비슷하게 맞춘다. */
export default function FakeGooglePlace({ place, compact }: Props) {
  return (
    <div className="bg-white text-sm">
      {/* 휴대폰의 작은 칸에는 구글도 사진을 넣지 않는다 */}
      <div
        className={`flex items-center justify-center bg-linear-to-br from-amber-200 via-orange-300 to-red-400 ${
          compact ? "h-40 max-md:hidden" : "h-52"
        }`}
      >
        <span className="rounded-full bg-white/85 px-3 py-1 text-xs font-bold">
          가짜 사진
        </span>
      </div>
      <div className="flex flex-col gap-1 p-4">
        <p className="text-base">{place.name}</p>
        <p className="text-muted">
          {place.rating.toFixed(1)} <span className="text-amber-500">★</span> (
          {place.reviews.toLocaleString("ko-KR")})
        </p>
        <p className="text-muted">{place.kind} · ¥1,000~2,000</p>
        <p className="text-muted">영업시간은 카드에서 확인</p>
        <p className="mt-3 text-xs text-muted">가짜 정보 · 구글에 요청하지 않음</p>
      </div>
      {!compact && (
        <ul className="border-t border-line">
          {REVIEWS.map(([name, text]) => (
            <li key={name} className="border-b border-line p-4">
              <p className="font-bold">{name}</p>
              <p className="mt-1">{text}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
