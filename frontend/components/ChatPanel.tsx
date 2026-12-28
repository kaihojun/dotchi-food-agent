"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import GroupChoice from "@/components/GroupChoice";
import PlaceCard from "@/components/PlaceCard";

const API_URL = "http://127.0.0.1:8000";

export type Pin = { lat: number; lng: number };

export type Place = Pin & {
  id: string;
  name: string;
  rating: number | null;
  reviews: number | null;
  price: string | null;
  kind: string | null;
  distance_m: number;
  outside_radius: boolean; // 사용자가 고른 반경 밖인지
  url: string;
  reviews_url: string;
  hours: string;
  status: string | null; // 영업 중, 영업 종료 등. 모르거나 오늘이 아니면 null
  special_days: string[]; // 7일 안에 평소와 다르게 영업하는 날
  // 아래 세 개는 AI가 쓴 글
  features: string[];
  pros: string[];
  cons: string[];
};

export type Group = {
  group: "인기" | "숨은";
  label: string;
  count: number;
  open_count: number; // 지금 영업 중인 가게 수
};

export type Choices = {
  groups: Group[];
  show_open_only: boolean;
};

export type Choice = { group: Group["group"]; open_only: boolean };

type Message = {
  role: "user" | "dotchi";
  text: string;
  places?: Place[];
  origin?: Pin; // 이 답변의 거리를 잰 위치
  choices?: Choices | null; // 첫 질문의 버튼
};

type Props = {
  pin: Pin;
  radius: number;
  onPlaces: (places: Place[]) => void;
  onSelectPlace: (place: Place) => void;
};

export default function ChatPanel({
  pin,
  radius,
  onPlaces,
  onSelectPlace,
}: Props) {
  const threadId = useRef("");
  const [messages, setMessages] = useState<Message[]>([
    { role: "dotchi", text: "지도에 핀을 찍고, 무엇을 먹고 싶은지 알려주세요!" },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const lastRef = useRef<HTMLDivElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  // 카드가 있는 답변은 첫 카드부터 보이게 하고, 나머지는 맨 아래로 내린다
  useEffect(() => {
    if (messages.at(-1)?.places?.length) {
      lastRef.current?.scrollIntoView({ block: "start" });
    } else {
      endRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [messages, loading]);

  function addMessage(message: Message) {
    setMessages((previous) => [...previous, message]);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = input.trim();
    if (!text || loading) return;
    setInput("");
    send(text);
  }

  async function send(text: string, choice?: Choice) {
    if (!threadId.current) threadId.current = crypto.randomUUID();

    // 실패하면 버튼을 다시 보여주기 위해 기억해 둔다
    const choices = messages.at(-1)?.choices;

    addMessage({ role: "user", text });
    setLoading(true);

    try {
      const response = await fetch(`${API_URL}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          thread_id: threadId.current,
          message: text,
          pin,
          radius,
          choice,
        }),
      });
      if (!response.ok) throw new Error(`서버 오류: ${response.status}`);

      const data: { reply: string; places: Place[]; choices: Choices | null } =
        await response.json();
      addMessage({
        role: "dotchi",
        text: data.reply,
        places: data.places,
        origin: pin,
        choices: data.choices,
      });
      onPlaces(data.places);
    } catch {
      addMessage({
        role: "dotchi",
        text: "답변을 가져오지 못했어요. 잠시 후 다시 보내주세요.",
        choices,
      });
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="flex h-full flex-col bg-white text-black">
      <h1 className="border-b p-4 text-xl font-bold">Dotchi</h1>

      <div className="flex flex-1 flex-col gap-3 overflow-y-auto p-4">
        {messages.map((message, index) => (
          <div
            key={index}
            ref={index === messages.length - 1 ? lastRef : undefined}
            className="flex scroll-mt-4 flex-col gap-2"
          >
            {message.places?.map((place, placeIndex) => (
              <PlaceCard
                key={place.id}
                place={place}
                number={placeIndex + 1}
                origin={message.origin}
                onSelect={onSelectPlace}
              />
            ))}
            <p
              className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2 ${
                message.role === "user"
                  ? "self-end bg-rose-600 text-white"
                  : "self-start bg-gray-100"
              }`}
            >
              {message.text}
            </p>
            {/* 지난 질문의 버튼은 숨긴다 */}
            {message.choices && index === messages.length - 1 && (
              <GroupChoice choices={message.choices} onChoose={send} />
            )}
          </div>
        ))}
        {loading && (
          <p className="self-start text-gray-500">맛집을 비교하고 있어요...</p>
        )}
        <div ref={endRef} />
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2 border-t p-4">
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="예: 아부라소바 먹고 싶어"
          aria-label="메시지"
          className="min-w-0 flex-1 rounded border px-3 py-2"
        />
        <button
          disabled={loading}
          className="rounded bg-rose-600 px-4 py-2 text-white disabled:opacity-50"
        >
          보내기
        </button>
      </form>
    </section>
  );
}
