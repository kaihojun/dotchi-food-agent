/** 돗치의 답을 줄마다 모양을 나눠 보여준다. 정해진 모양이 아닌 줄은 그대로 쓴다. */
export default function ReplyText({ text }: { text: string }) {
  const lines = text.split("\n").filter((line) => line.trim());

  return (
    <div className="flex max-w-[90%] flex-col gap-1.5 self-start rounded-2xl bg-gray-100 px-4 py-3">
      {lines.map((line, index) => {
        // "(1) 토핑을 골라 먹는 재미" → 카드, 지도와 같은 번호 표시
        const numbered = line.match(/^\((\d+)\)\s*(.+)$/);
        if (numbered) {
          return (
            <p key={index} className="flex items-start gap-2">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-black text-xs font-bold text-white">
                {numbered[1]}
              </span>
              <span className="min-w-0">{numbered[2]}</span>
            </p>
          );
        }
        if (line.startsWith("- ")) {
          return (
            <p key={index} className="flex gap-2 pl-1">
              <span aria-hidden>•</span>
              <span className="min-w-0">{line.slice(2)}</span>
            </p>
          );
        }
        const isTitle = /^(추천|다른 후보|선택):/.test(line);
        // 마지막 줄의 질문은 위의 내용과 떨어뜨려 눈에 띄게 한다
        const isQuestion = index > 0 && index === lines.length - 1;
        const style = isTitle
          ? "mt-1 font-bold first:mt-0"
          : isQuestion
            ? "mt-1.5"
            : "";
        return (
          <p key={index} className={style}>
            {line}
          </p>
        );
      })}
    </div>
  );
}
