"use client";

import { useState } from "react";
import type { Choice, GroupChoices } from "@/components/ChatPanel";

type Props = {
  choices: GroupChoices;
  onChoose: (text: string, choice: Choice) => void;
};

export default function GroupChoice({ choices, onChoose }: Props) {
  // 문 닫은 가게도 함께 보는 것이 기본이다. 사용자가 직접 켤 때만 거른다
  const [openOnly, setOpenOnly] = useState(false);
  const total = {
    group: "전체" as const,
    label: "둘 다 상관없어요",
    count: choices.groups.reduce((sum, group) => sum + group.count, 0),
    open_count: choices.groups.reduce((sum, group) => sum + group.open_count, 0),
  };
  const openCounts = choices.groups
    .map((group) => `${group.group} ${group.open_count}곳`)
    .join(", ");

  return (
    <div className="flex flex-col gap-2 text-sm">
      {/* 켜면 버튼의 수가 바뀌므로 버튼보다 먼저 보이게 한다 */}
      {choices.show_open_only && (
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            checked={openOnly}
            onChange={(event) => setOpenOnly(event.target.checked)}
            className="mt-1 accent-shu"
          />
          <span>
            지금 영업 중인 곳만 보기 ({openCounts})
            {openOnly && (
              <span className="block text-muted">
                영업시간을 알 수 없는 가게도 빠져요.
              </span>
            )}
          </span>
        </label>
      )}
      {[...choices.groups, total].map((group) => {
        const count = openOnly ? group.open_count : group.count;
        return (
          <button
            key={group.group}
            disabled={count === 0}
            onClick={() =>
              onChoose(
                openOnly ? `${group.label}, 지금 영업 중인 곳만` : group.label,
                { group: group.group, open_only: openOnly },
              )
            }
            className="rounded-xl border border-shu px-4 py-2 text-left font-bold text-shu-dark hover:bg-shu-soft disabled:border-line disabled:text-muted disabled:hover:bg-paper"
          >
            {group.label} {count}곳
          </button>
        );
      })}
    </div>
  );
}
