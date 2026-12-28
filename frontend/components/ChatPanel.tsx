"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useMap } from "@vis.gl/react-google-maps";
import CardSlider from "@/components/CardSlider";
import DecisionView from "@/components/DecisionView";
import { Noren } from "@/components/Logo";
import GroupChoice from "@/components/GroupChoice";
import PlaceCard from "@/components/PlaceCard";
import QuickReplies from "@/components/QuickReplies";
import ReplyText from "@/components/ReplyText";
import SavedList from "@/components/SavedList";
import StaleNotice from "@/components/StaleNotice";
import Waiting from "@/components/Waiting";
import { sameBasis, type Basis } from "@/lib/basis";
import { quickReplies, readDecision, type QuickReply } from "@/lib/reply";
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

export type Choice = { group: Group["group"] | "전체"; open_only: boolean };

type Sent = { text: string; choice?: Choice };

type Message = {
  role: "user" | "dotchi";
  text: string;
  places?: Place[];
  origin?: Pin; // 이 답변의 거리를 잰 위치
  choices?: Choices | null; // 첫 질문의 버튼
  basis?: Basis | null; // 이 답변의 가게를 찾은 조건
  failed?: Sent; // 답을 받지 못한 말. 다시 보낼 때 쓴다
};

const WELCOME: Message = {
  role: "dotchi",
  text: "무엇을 먹고 싶으세요?\n- 음식을 고르면 근처 맛집을 비교해 드려요\n- \"시부야에서 라멘\"처럼 지역을 말해도 돼요",
};

const EXAMPLES: QuickReply[] = [
  { label: "라멘", text: "라멘 먹고 싶어" },
  { label: "초밥", text: "초밥 먹고 싶어" },
  { label: "돈카츠", text: "돈카츠 먹고 싶어" },
  { label: "야키니쿠", text: "야키니쿠 먹고 싶어" },
  { label: "이자카야", text: "이자카야 찾아줘" },
  { label: "카페", text: "카페 찾아줘" },
];

/** 추천이나 선택이 담긴 답을 나눈다. 그 가게의 카드가 없으면 글 그대로 보여준다. */
function readShown(message: Message) {
  if (message.role === "user") return null;
  const decision = readDecision(message.text);
  const hasCard = message.places?.some(
    (place) => place.number === decision?.main.number,
  );
  return hasCard ? decision : null;
}

type Props = {
  pin: Pin;
  pinName: string;
  radius: number;
  mapOpen: boolean; // 휴대폰에서 지도를 펼쳤는지
  onToggleMap: () => void;
  selectedId?: string;
  isStale: boolean; // 지도의 가게를 찾은 뒤 핀이나 반경이 바뀌었는지
  onPlaces: (places: Place[], reset: boolean) => void;
  onSearched: (basis: Basis | null) => void;
  onRestore: () => void;
  onMoved: (pin: Pin, name: string) => void;
  onSelectPlace: (place: Place) => void;
  onViewPlace: (place: Place) => void; // 넘기거나 추천받아 보고 있는 가게
};

export default function ChatPanel({
  pin,
  pinName,
  radius,
  mapOpen,
  onToggleMap,
  selectedId,
  isStale,
  onPlaces,
  onSearched,
  onRestore,
  onMoved,
  onSelectPlace,
  onViewPlace,
}: Props) {
  const threadId = useRef("");
  const map = useMap();
  const [messages, setMessages] = useState<Message[]>([WELCOME]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  // 인기, 숨은 버튼을 누르면 다음에는 카드가 나온다
  const [waitingCards, setWaitingCards] = useState(false);
  const savedCount = useSaved().length;
  const [showSaved, setShowSaved] = useState(false);
  // 한 번 연 목록은 숨기기만 한다. 열 때마다 구글에 다시 요청하지 않기 위해서다
  const [openedSaved, setOpenedSaved] = useState(false);
  const lastRef = useRef<HTMLDivElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  // 카드가 있거나 카드 자리를 보여줄 때는 그 위쪽부터, 나머지는 맨 아래가 보이게 한다
  useEffect(() => {
    if (messages.at(-1)?.places?.length || (loading && waitingCards)) {
      lastRef.current?.scrollIntoView({ block: "start" });
    } else {
      endRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [messages, loading, waitingCards]);

  // 추천이나 선택한 가게, 하나만 나온 가게도 지도가 따라간다. 여러 곳이면 CardSlider가 알린다
  useEffect(() => {
    const last = messages.at(-1);
    if (!last?.places?.length) return;
    const main = readShown(last)?.main.number;
    const place = main
      ? last.places.find((item) => item.number === main)
      : last.places.length === 1 && last.places[0];
    if (place) onViewPlace(place);
  }, [messages, onViewPlace]);

  function addMessage(message: Message) {
    setMessages((previous) => [...previous, message]);
  }

  /** 전에 같은 조건으로 찾은 적이 있으면 그때의 위치 이름을 쓴다. */
  function findName(searched: Omit<Basis, "name">) {
    return messages.find(
      (message) => message.basis && sameBasis(message.basis, searched),
    )?.basis?.name;
  }

  // 대화 번호를 비우면 서버도 새 대화로 시작한다. 핀과 저장한 가게는 그대로 둔다
  function startOver() {
    threadId.current = "";
    setMessages([WELCOME]);
    onPlaces([], true);
    onSearched(null);
    // 마지막으로 본 가게에 가 있던 지도를 기준 핀으로 되돌린다
    map?.panTo(pin);
    map?.setZoom(15);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = input.trim();
    if (!text || loading) return;
    setInput("");
    send(text);
  }

  /** retry면 실패한 말과 오류 안내를 지우고 같은 말을 다시 보낸다. */
  async function send(text: string, choice?: Choice, retry = false) {
    if (!threadId.current) threadId.current = crypto.randomUUID();

    // 실패하면 버튼을 다시 보여주기 위해 기억해 둔다
    const choices = messages.at(-1)?.choices;

    setMessages((previous) => [
      ...(retry ? previous.slice(0, -2) : previous),
      { role: "user", text },
    ]);
    setWaitingCards(Boolean(choice));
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
        searched: Omit<Basis, "name"> | null;
      } = await response.json();
      const origin = data.moved
        ? { lat: data.moved.lat, lng: data.moved.lng }
        : pin;
      const basis = data.searched && {
        ...data.searched,
        name: findName(data.searched) ?? data.moved?.name ?? pinName,
      };
      addMessage({
        role: "dotchi",
        text: data.reply,
        places: data.places,
        origin,
        choices: data.choices,
        basis,
      });
      onSearched(basis);
      if (data.moved) {
        onMoved(origin, data.moved.name);
        map?.panTo(origin);
      }
      // 다른 곳으로 옮겼거나 새로 찾아 첫 질문을 할 때는 옛 번호를 지운다
      onPlaces(data.places, Boolean(data.moved || data.choices));
    } catch {
      addMessage({
        role: "dotchi",
        text: "답변을 가져오지 못했어요. 잠시 후 다시 보내 주세요.",
        choices,
        failed: { text, choice },
      });
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="flex h-full flex-col bg-cream text-ink">
      <header className="flex items-center gap-2 whitespace-nowrap bg-shu px-4 py-3 text-white">
        <h1 className="mr-auto flex items-center gap-2 font-display text-xl font-bold">
          <Noren className="h-5 w-6 shrink-0" />
          Dotchi
        </h1>
        <button
          onClick={onToggleMap}
          aria-expanded={mapOpen}
          className="rounded bg-shu-dark px-3 py-1.5 text-sm hover:bg-ink md:hidden"
        >
          {mapOpen ? "지도 접기" : "지도 보기"}
        </button>
        {!showSaved && messages.length > 1 && (
          <button
            onClick={startOver}
            disabled={loading}
            className="rounded bg-shu-dark px-3 py-1.5 text-sm hover:bg-ink disabled:opacity-50"
          >
            새로 찾기
          </button>
        )}
        <button
          onClick={() => {
            setShowSaved(!showSaved);
            setOpenedSaved(true);
          }}
          className="rounded bg-shu-dark px-3 py-1.5 text-sm hover:bg-ink"
        >
          {showSaved ? (
            "대화로 돌아가기"
          ) : (
            <>
              저장<span className="max-md:sr-only">한 가게</span> {savedCount}
            </>
          )}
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
        {messages.map((message, index) => {
          const isLast = index === messages.length - 1;
          const decision = readShown(message);
          // 지금의 핀, 반경과 다른 조건으로 찾은 가게는 흐리게 보여준다
          const oldBasis =
            (message.places?.length || message.choices) &&
            message.basis &&
            !sameBasis(message.basis, { pin, radius })
              ? message.basis
              : null;
          return (
            <div
              key={index}
              ref={isLast ? lastRef : undefined}
              className="flex scroll-mt-4 flex-col gap-2"
            >
              {oldBasis && (
                <p className="text-xs font-bold text-muted">
                  이전 결과 · {oldBasis.name} 주변 {oldBasis.radius}m
                </p>
              )}
              <div
                className={`flex flex-col gap-2 ${oldBasis ? "opacity-50" : ""}`}
              >
                {message.role === "user" ? (
                  <p className="max-w-[85%] self-end whitespace-pre-wrap rounded-2xl bg-ink px-4 py-2 text-white">
                    {message.text}
                  </p>
                ) : decision ? (
                  <DecisionView
                    decision={decision}
                    places={message.places ?? []}
                    origin={message.origin}
                    selectedId={selectedId}
                    onSelect={onSelectPlace}
                  />
                ) : (
                  <>
                    {message.places && message.places.length > 1 ? (
                      <CardSlider
                        places={message.places}
                        origin={message.origin}
                        selectedId={selectedId}
                        onSelect={onSelectPlace}
                        // 지난 카드를 넘길 때는 지도의 번호와 다른 가게일 수 있다
                        onView={isLast ? onViewPlace : undefined}
                      />
                    ) : (
                      message.places?.map((place) => (
                        <PlaceCard
                          key={place.id}
                          place={place}
                          origin={message.origin}
                          selected={place.id === selectedId}
                          onSelect={onSelectPlace}
                        />
                      ))
                    )}
                    <ReplyText text={message.text} />
                  </>
                )}
              </div>
              {isLast && message.failed && (
                <button
                  onClick={() => {
                    const { text, choice } = message.failed!;
                    send(text, choice, true);
                  }}
                  className="self-start rounded-full bg-shu px-4 py-2 text-sm font-bold text-white hover:bg-shu-dark"
                >
                  다시 보내기
                </button>
              )}
              {/* 지난 질문의 버튼은 숨긴다. 조건이 바뀌면 옛 후보의 수라서 함께 숨긴다 */}
              {isLast && message.choices && !oldBasis && (
                <GroupChoice choices={message.choices} onChoose={send} />
              )}
              {isLast && message.role === "dotchi" && !message.choices && (
                <QuickReplies
                  label="빠른 답변"
                  replies={quickReplies(message.text)}
                  onReply={send}
                />
              )}
            </div>
          );
        })}
        {messages.length === 1 && (
          <div className="flex flex-col gap-2">
            {/* 휴대폰은 대화창이 짧아서 음식 버튼이 바로 보이도록 이름 소개를 뺀다 */}
            <div className="hidden flex-col items-center gap-3 py-10 text-center md:flex">
              <Noren className="h-16 w-20 text-shu" />
              <p className="font-display text-2xl font-bold">오늘은 어느 쪽?</p>
              <p className="text-sm text-muted">
                돗치(どっち)는 일본어로 &lsquo;어느 쪽&rsquo;이라는 뜻이에요.
                <br />
                고민되는 맛집을 나란히 비교해 드려요.
              </p>
            </div>
            <p className="text-sm text-muted">
              {pinName} 주변 {radius}m에서 찾기
            </p>
            <QuickReplies label="음식 예시" replies={EXAMPLES} onReply={send} />
          </div>
        )}
        {loading && <Waiting withCards={waitingCards} />}
        <div ref={endRef} />
      </div>

      {isStale && !loading && !showSaved && (
        <StaleNotice
          pinName={pinName}
          radius={radius}
          onSearch={() => send("바꾼 위치와 반경에서 다시 찾아 주세요")}
          onRestore={() => {
            onRestore();
            // 지도도 원래 핀으로 옮긴다
            const basis = messages.findLast((message) => message.basis)?.basis;
            if (basis) map?.panTo(basis.pin);
          }}
        />
      )}

      <form
        onSubmit={handleSubmit}
        className={`flex gap-2 border-t border-line bg-paper p-4 ${showSaved ? "hidden" : ""}`}
      >
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          maxLength={MAX_MESSAGE}
          placeholder="예: 아부라소바 먹고 싶어"
          aria-label="메시지"
          className="min-w-0 flex-1 rounded border border-line-strong px-3 py-2"
        />
        <button
          disabled={loading}
          className="rounded bg-shu px-4 py-2 text-white disabled:opacity-50"
        >
          보내기
        </button>
      </form>
    </section>
  );
}
