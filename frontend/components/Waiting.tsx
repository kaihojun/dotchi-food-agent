"use client";

import { useEffect, useState } from "react";

// 실제 진행 단계는 알 수 없으므로 "검색 중"처럼 짐작한 단계는 쓰지 않고, 시간만 알려준다
const NOTES = [
  { after: 0, text: "답변을 준비하고 있어요" },
  { after: 5, text: "가게를 꼼꼼히 비교하느라 조금 걸려요" },
  { after: 12, text: "길면 20초쯤 걸려요. 조금만 기다려 주세요" },
];

/** 답을 기다리는 동안 보여준다. 카드가 나올 차례면 카드 모양 자리도 함께 보여준다. */
export default function Waiting({ withCards }: { withCards: boolean }) {
  const [step, setStep] = useState(0);

  useEffect(() => {
    const timers = NOTES.slice(1).map((note, index) =>
      setTimeout(() => setStep(index + 1), note.after * 1000),
    );
    return () => timers.forEach(clearTimeout);
  }, []);

  return (
    <div className="flex flex-col gap-2">
      <p
        role="status"
        className="flex items-center gap-3 self-start rounded-2xl bg-sand px-4 py-3 text-muted"
      >
        <span aria-hidden className="flex gap-1">
          {[0, 150, 300].map((delay) => (
            <span
              key={delay}
              style={{ animationDelay: `${delay}ms` }}
              className="h-2 w-2 animate-bounce rounded-full bg-shu motion-reduce:animate-none"
            />
          ))}
        </span>
        {NOTES[step].text}
      </p>
      {withCards &&
        [0, 1].map((index) => (
          <div
            key={index}
            aria-hidden
            className="flex animate-pulse flex-col gap-3 rounded-2xl border border-line p-4 motion-reduce:animate-none"
          >
            <div className="h-5 w-1/2 rounded bg-line" />
            <div className="h-4 w-2/3 rounded bg-sand" />
            <div className="h-4 w-1/3 rounded bg-sand" />
            <div className="h-9 rounded-lg bg-sand" />
          </div>
        ))}
    </div>
  );
}
