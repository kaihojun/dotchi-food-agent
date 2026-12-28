"use client";

import { useState } from "react";
import type { Choice, Choices } from "@/components/ChatPanel";

type Props = {
  choices: Choices;
  onChoose: (text: string, choice: Choice) => void;
};

export default function GroupChoice({ choices, onChoose }: Props) {
  // 문 닫은 가게도 함께 보는 것이 기본이다. 사용자가 직접 켤 때만 거른다
  const [openOnly, setOpenOnly] = useState(false);
  const openCounts = choices.groups
    .map((group) => `${group.group} ${group.open_count}곳`)
    .join(", ");

  return (
    <div className="flex flex-col gap-2 text-sm">
      {choices.groups.map((group) => {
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
            className="rounded-xl border border-rose-600 px-4 py-2 text-left font-bold text-rose-700 hover:bg-rose-50 disabled:border-gray-200 disabled:text-gray-500 disabled:hover:bg-white"
          >
            {group.label} {count}곳
          </button>
        );
      })}
      {choices.show_open_only && (
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            checked={openOnly}
            onChange={(event) => setOpenOnly(event.target.checked)}
            className="mt-1 accent-rose-600"
          />
          <span>
            지금 영업 중인 곳만 보기 ({openCounts})
            {openOnly && (
              <span className="block text-gray-500">
                영업시간을 알 수 없는 가게도 빠져요.
              </span>
            )}
          </span>
        </label>
      )}
    </div>
  );
}
