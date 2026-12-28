"use client";

import { useEffect, useRef } from "react";
import { canAddChat, MAX_CHATS, type Chat } from "@/lib/chats";

type Props = {
  chats: Chat[];
  currentId: number;
  disabled: boolean; // 답을 기다리는 동안에는 채팅을 바꾸지 않는다
  onOpen: (id: number) => void;
  onAdd: () => void;
  onClose: (id: number) => void;
};

/** 채팅을 오가는 탭. 좁은 화면에서는 옆으로 밀어서 본다. */
export default function ChatTabs({
  chats,
  currentId,
  disabled,
  onOpen,
  onAdd,
  onClose,
}: Props) {
  const currentRef = useRef<HTMLLIElement>(null);
  const isFull = !canAddChat(chats);
  // 빈 채팅을 여러 개 만들지 않게 한다
  const isEmpty = !chats.find((chat) => chat.id === currentId)?.started;

  useEffect(() => {
    currentRef.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [currentId]);

  return (
    <nav
      aria-label="채팅 목록"
      className="flex shrink-0 items-center gap-2 border-b border-line bg-paper px-4 py-2 text-sm"
    >
      <ul className="flex min-w-0 gap-2 overflow-x-auto [scrollbar-width:none]">
        {chats.map((chat) => {
          const isCurrent = chat.id === currentId;
          const name = chat.label ?? "새 채팅";
          return (
            <li
              key={chat.id}
              ref={isCurrent ? currentRef : undefined}
              className={`flex shrink-0 items-center rounded-lg ${
                isCurrent ? "bg-ink text-white" : "bg-sand hover:bg-line"
              } ${disabled ? "opacity-60" : ""}`}
            >
              <button
                onClick={() => onOpen(chat.id)}
                disabled={disabled}
                aria-current={isCurrent ? "true" : undefined}
                title={name}
                className="flex max-w-44 items-center gap-1.5 px-3 py-2 max-md:min-h-10"
              >
                <span className="font-bold">{chat.id}</span>
                <span className="truncate">{name}</span>
              </button>
              {isCurrent && (chats.length > 1 || chat.started) && (
                <button
                  onClick={() => onClose(chat.id)}
                  disabled={disabled}
                  aria-label={`채팅 ${chat.id} 닫기`}
                  className="rounded-r-lg py-2 pl-1 pr-3 max-md:min-h-10 max-md:pl-3 max-md:pr-4 hover:text-yuzu"
                >
                  ×
                </button>
              )}
            </li>
          );
        })}
      </ul>
      <button
        onClick={onAdd}
        disabled={disabled || isFull || isEmpty}
        className="shrink-0 whitespace-nowrap rounded-lg border border-shu px-3 py-1.5 font-bold max-md:min-h-10 text-shu-dark hover:bg-shu-soft disabled:border-line-strong disabled:text-muted disabled:hover:bg-paper"
      >
        {isFull ? `채팅은 ${MAX_CHATS}개까지` : "+ 새 채팅"}
      </button>
    </nav>
  );
}
