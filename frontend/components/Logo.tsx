/** 두 폭의 노렌. 돗치(どっち)는 "어느 쪽"이라는 뜻이라, 두 폭이 비교하는 두 가게를 나타낸다. */
export function Noren({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 28 24" fill="currentColor" aria-hidden className={className}>
      <rect x="0" y="1" width="28" height="3" rx="1.5" />
      <path d="M2.5 6h10.7v16.5q-5.3-2-10.7 0zM14.8 6h10.7v16.5q-5.3-2-10.7 0z" />
    </svg>
  );
}
