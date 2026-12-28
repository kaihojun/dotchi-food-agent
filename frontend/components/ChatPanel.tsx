"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useMap } from "@vis.gl/react-google-maps";
import GroupChoice from "@/components/GroupChoice";
import PlaceCard from "@/components/PlaceCard";
import ReplyText from "@/components/ReplyText";
import SavedList from "@/components/SavedList";
import { useSaved } from "@/lib/saved";

const API_URL = "http://127.0.0.1:8000";
const MAX_MESSAGE = 500; // main.py의 제한과 같게 둔다

export type Pin = { lat: number; lng: number };

export type Place = Pin & {
  id: string;
  number: number; // 화면 번호. 답변이 바뀌어도 같은 가게는 같은 번호를 쓴다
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
  site: { url: string; label: string } | null; // 홈페이지, 타베로그 등
  menus: string[]; // 가게 설명에 적힌 메뉴만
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

const WELCOME: Message = {
  role: "dotchi",
  text: "무엇을 먹고 싶으세요?\n- 지도의 핀 주변에서 찾아요\n- \"시부야에서 라멘\"처럼 지역을 말해도 돼요",
};

type Props = {
  pin: Pin;
  radius: number;
  selectedId?: string;
  onPlaces: (places: Place[], reset: boolean) => void;
  onMoved: (pin: Pin, name: string) => void;
  onSelectPlace: (place: Place) => void;
};

export default function ChatPanel({
  pin,
  radius,
  selectedId,
  onPlaces,
  onMoved,
  onSelectPlace,
}: Props) {
  const threadId = useRef("");
  const map = useMap();
  const [messages, setMessages] = useState<Message[]>([WELCOME]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const savedCount = useSaved().length;
  const [showSaved, setShowSaved] = useState(false);
  // 한 번 연 목록은 숨기기만 한다. 열 때마다 구글에 다시 요청하지 않기 위해서다
  const [openedSaved, setOpenedSaved] = useState(false);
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

  // 대화 번호를 비우면 서버도 새 대화로 시작한다. 핀과 저장한 가게는 그대로 둔다
  function startOver() {
    threadId.current = "";
    setMessages([WELCOME]);
    onPlaces([], true);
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

      const data: {
        reply: string;
        places: Place[];
        choices: Choices | null;
        moved: (Pin & { name: string }) | null;
      } = await response.json();
      const origin = data.moved
        ? { lat: data.moved.lat, lng: data.moved.lng }
        : pin;
      addMessage({
        role: "dotchi",
        text: data.reply,
        places: data.places,
        origin,
        choices: data.choices,
      });
      if (data.moved) {
        onMoved(origin, data.moved.name);
        map?.panTo(origin);
      }
      // 다른 곳으로 옮겼거나 새로 찾아 첫 질문을 할 때는 옛 번호를 지운다
      onPlaces(data.places, Boolean(data.moved || data.choices));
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
      <header className="flex items-center justify-between border-b p-4">
        <h1 className="mr-auto text-xl font-bold">Dotchi</h1>
        {!showSaved && messages.length > 1 && (
          <button
            onClick={startOver}
            disabled={loading}
            className="mr-2 rounded bg-gray-100 px-3 py-1 text-sm hover:bg-gray-200 disabled:opacity-50"
          >
            새로 찾기
          </button>
        )}
        <button
          onClick={() => {
            setShowSaved(!showSaved);
            setOpenedSaved(true);
          }}
          className="rounded bg-gray-100 px-3 py-1 text-sm hover:bg-gray-200"
        >
          {showSaved ? "대화로 돌아가기" : `저장한 가게 ${savedCount}`}
        </button>
      </header>

      {openedSaved && (
        <div
          className={`min-h-0 flex-1 overflow-y-auto p-4 ${showSaved ? "" : "hidden"}`}
        >
          <SavedList />
        </div>
      )}

      <div
        className={`flex flex-1 flex-col gap-3 overflow-y-auto p-4 ${showSaved ? "hidden" : ""}`}
      >
        {messages.map((message, index) => (
          <div
            key={index}
            ref={index === messages.length - 1 ? lastRef : undefined}
            className="flex scroll-mt-4 flex-col gap-2"
          >
            {message.places?.map((place) => (
              <PlaceCard
                key={place.id}
                place={place}
                origin={message.origin}
                selected={place.id === selectedId}
                onSelect={onSelectPlace}
              />
            ))}
            {message.role === "user" ? (
              <p className="max-w-[85%] self-end whitespace-pre-wrap rounded-2xl bg-rose-600 px-4 py-2 text-white">
                {message.text}
              </p>
            ) : (
              <ReplyText text={message.text} />
            )}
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

      <form
        onSubmit={handleSubmit}
        className={`flex gap-2 border-t p-4 ${showSaved ? "hidden" : ""}`}
      >
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          maxLength={MAX_MESSAGE}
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
