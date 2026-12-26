"use client";

import { useRef, useState, type FormEvent } from "react";

const API_URL = "http://127.0.0.1:8000";

export type Pin = { lat: number; lng: number };

export type Place = Pin & {
  id: string;
  name: string;
  rating: number | null;
  distance_m: number;
  url: string;
};

type Message = {
  role: "user" | "dotchi";
  text: string;
  places?: Place[];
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

  function addMessage(message: Message) {
    setMessages((previous) => [...previous, message]);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = input.trim();
    if (!text || loading) return;

    if (!threadId.current) threadId.current = crypto.randomUUID();

    addMessage({ role: "user", text });
    setInput("");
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
        }),
      });
      if (!response.ok) throw new Error(`서버 오류: ${response.status}`);

      const data: { reply: string; places: Place[] } = await response.json();
      addMessage({ role: "dotchi", text: data.reply, places: data.places });
      onPlaces(data.places);
    } catch {
      addMessage({
        role: "dotchi",
        text: "답변을 가져오지 못했어요. 잠시 후 다시 보내주세요.",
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
            className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2 ${
              message.role === "user"
                ? "self-end bg-rose-600 text-white"
                : "self-start bg-gray-100"
            }`}
          >
            <p>{message.text}</p>
            {message.places && message.places.length > 0 && (
              <ol className="mt-3 list-inside list-decimal border-t pt-2 text-sm">
                {message.places.map((place) => (
                  <li key={place.id} className="mt-1">
                    <a
                      href={place.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-blue-700 underline"
                    >
                      {place.name} - Google Maps
                    </a>
                    <button
                      onClick={() => onSelectPlace(place)}
                      className="ml-2 rounded bg-white px-2 py-0.5 shadow"
                    >
                      정보 보기
                    </button>
                  </li>
                ))}
              </ol>
            )}
          </div>
        ))}
        {loading && (
          <p className="self-start text-gray-500">맛집을 비교하고 있어요...</p>
        )}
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
