type Props = {
  pinName: string;
  radius: number;
  onSearch: () => void;
  onRestore: () => void;
};

/** 핀이나 반경이 바뀌어 지금 보이는 추천이 옛 조건의 것일 때 알린다. */
export default function StaleNotice({
  pinName,
  radius,
  onSearch,
  onRestore,
}: Props) {
  return (
    <div
      role="status"
      className="flex flex-wrap items-center gap-2 border-t border-amber-200 bg-yuzu px-4 py-3 text-sm text-amber-900"
    >
      <p className="w-full md:w-auto md:flex-1">
        <span className="font-bold">조건이 바뀌었어요.</span> {pinName} 주변{" "}
        {radius}m에서 다시 찾을까요?
      </p>
      <button
        onClick={onRestore}
        className="flex-1 rounded-lg border border-amber-300 bg-paper px-3 py-1.5 hover:bg-amber-100 md:flex-none"
      >
        되돌리기
      </button>
      <button
        onClick={onSearch}
        className="flex-1 rounded-lg bg-shu px-3 py-1.5 font-bold text-white hover:bg-shu-dark md:flex-none"
      >
        다시 찾기
      </button>
    </div>
  );
}
