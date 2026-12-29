"use client";

import {
  useEffect,
  useEffectEvent,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { useMap } from "@vis.gl/react-google-maps";
import CardSlider from "@/components/CardSlider";
import type {
  Choice,
  Choices,
  Hours,
  OtherGroup,
  Pin,
  Place,
} from "@/components/ChatPanel";
import DecisionView from "@/components/DecisionView";
import { Noren } from "@/components/Logo";
import GroupChoice from "@/components/GroupChoice";
import NarrowChoice from "@/components/NarrowChoice";
import PlaceCard from "@/components/PlaceCard";
import QuickReplies from "@/components/QuickReplies";
import ReplyText from "@/components/ReplyText";
import StaleNotice from "@/components/StaleNotice";
import { VisitContext } from "@/components/VisitPicker";
import Waiting from "@/components/Waiting";
import { sameBasis, type Basis, type Searched } from "@/lib/basis";
import type { Chat } from "@/lib/chats";
import { newThreadId } from "@/lib/thread";
import type { Visit } from "@/lib/visit";
import {
  OTHER_PLACE,
  otherGroupReply,
  quickReplies,
  readDecision,
  type QuickReply,
} from "@/lib/reply";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
const MAX_MESSAGE = 500; // main.py의 제한과 같게 둔다
const MAX_CARDS = 4; // agent.py와 같게 둔다. 더 많으면 좁히는 질문이 나온다

type Sent = { text: string; choice?: Choice; round: Place[] };

type Message = {
  role: "user" | "dotchi";
  text: string;
  places?: Place[];
  origin?: Pin; // 이 답변의 거리를 잰 위치
  // 같은 번호를 함께 쓰는 가게들. 이어지는 답변은 같은 배열을 가리킨다
  round?: Place[];
  food?: string | null; // 찾은 음식의 한국어 이름
  choices?: Choices | null; // 첫 질문이나 좁히는 질문의 버튼
  basis?: Basis | null; // 이 답변의 가게를 찾은 조건
  otherGroup?: OtherGroup | null; // 인기와 숨은 중 아직 안 본 쪽
  chosen?: boolean; // 지금 찾은 가게 중에서 한 곳을 정했는지
  failed?: Sent; // 답을 받지 못한 말. 다시 보낼 때 쓴다
};

const WELCOME: Message = {
  role: "dotchi",
  text: "원하는 위치에 핀을 꽂고 채팅을 시작해 주세요.\n- \"핀 꽂기\"로 고른 위치 근처에서 찾아요\n- \"시부야에서 라멘\"처럼 지역을 말해도 돼요",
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

/** 누른 버튼 다음에 카드가 나올 차례인지 본다. */
function leadsToCards(choices?: Choices | null, choice?: Choice) {
  if (!choices || !choice) return false;
  if (!("groups" in choices) || !("group" in choice)) return true;
  const count = choices.groups
    .filter(({ group }) => choice.group === "전체" || choice.group === group)
    .reduce((sum, g) => sum + (choice.open_only ? g.open_count : g.count), 0);
  return count <= MAX_CARDS;
}

/** 채팅에서 일어난 일을 지도에 알린다. 첫 번째 값은 채팅 번호다. */
export type ChatEvents = {
  onStart: (id: number) => void;
  onPlaces: (id: number, round: Place[], shown: Place[]) => void;
  onSearched: (id: number, basis: Basis | null, food: string | null) => void;
  onRestore: (id: number) => void;
  onMoved: (id: number, pin: Pin, name: string) => void;
  // round는 그 가게와 함께 지도에 표시할 가게들이다
  onSelectPlace: (id: number, place: Place, round: Place[]) => void;
  onViewPlace: (id: number, place: Place, round: Place[]) => void; // 넘기거나 추천받아 보고 있는 가게
};

type Props = ChatEvents & {
  chat: Chat;
  hidden: boolean;
  loading: boolean;
  onLoading: (loading: boolean) => void;
  onNewChat?: (firstMessage?: string) => void; // 채팅이 가득 차면 없다
};

/** 채팅 하나. 다른 채팅을 볼 때도 지우지 않고 숨겨서 내용과 카드 위치를 남긴다. */
export default function Conversation({
  chat,
  hidden,
  loading,
  onLoading,
  onNewChat,
  onStart,
  onPlaces,
  onSearched,
  onRestore,
  onMoved,
  onSelectPlace,
  onViewPlace,
}: Props) {
  const { id, pin, pinName, radius } = chat;
  const selectedId = chat.selected?.id;
  // 가게를 찾은 뒤 핀이나 반경이 바뀌었는지
  const isStale = chat.basis !== null && !sameBasis(chat.basis, { pin, radius });
  const threadId = useRef(""); // 서버가 대화를 구분하는 번호
  // 카드의 영업시간이 어느 날의 것인지. 답을 기다리는 동안 바뀔 수 있어 ref에도 둔다
  const [visit, setVisit] = useState<Visit>(null);
  const visitRef = useRef<Visit>(null);
  const saidVisit = useRef<Visit>(null); // 사용자가 글로 말해서 AI가 아는 날
  const [hoursFailed, setHoursFailed] = useState(false);
  const map = useMap();
  const [messages, setMessages] = useState<Message[]>([WELCOME]);
  const [input, setInput] = useState("");
  // 다음에 카드가 나올 차례면 카드 모양 자리를 보여준다
  const [waitingCards, setWaitingCards] = useState(false);
  const lastRef = useRef<HTMLDivElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const lastRound = messages.findLast((message) => message.round)?.round ?? [];

  // 카드가 있거나 카드 자리를 보여줄 때는 그 위쪽부터, 나머지는 맨 아래가 보이게 한다
  // 가는 날을 바꿔 영업시간만 고칠 때는 보던 자리에 그대로 둔다
  const messageCount = messages.length;
  const endsWithCards = Boolean(messages.at(-1)?.places?.length);
  useEffect(() => {
    if (endsWithCards || (loading && waitingCards)) {
      lastRef.current?.scrollIntoView({ block: "start" });
    } else {
      endRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [messageCount, endsWithCards, loading, waitingCards]);

  // 추천이나 선택한 가게, 하나만 나온 가게도 지도가 따라간다. 여러 곳이면 CardSlider가 알린다
  const viewMain = useEffectEvent(() => {
    const last = messages.at(-1);
    if (!last?.places?.length) return;
    const main = readShown(last)?.main.number;
    const place = main
      ? last.places.find((item) => item.number === main)
      : last.places.length === 1 && last.places[0];
    if (place) onViewPlace(id, place, last.round ?? []);
  });
  useEffect(() => viewMain(), [messageCount]);

  /** 카드의 달력에서 날을 고르면 나온 카드를 모두 그날의 영업시간으로 바꾼다. AI를 부르지 않아 요금이 들지 않는다. */
  async function showHours(day: Visit) {
    const previous = visitRef.current;
    visitRef.current = day;
    setVisit(day);
    setHoursFailed(false);
    try {
      const response = await fetch(`${API_URL}/hours`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ thread_id: threadId.current, day }),
      });
      if (!response.ok) throw new Error(`서버 오류: ${response.status}`);
      const hours: Record<string, Hours> = await response.json();
      if (visitRef.current !== day) return; // 그사이 다른 날을 골랐다
      setMessages((current) =>
        current.map((message) => ({
          ...message,
          places: message.places?.map((place) => ({
            ...place,
            ...hours[place.id],
          })),
        })),
      );
    } catch {
      if (visitRef.current !== day) return;
      // 카드와 달력의 날이 어긋나지 않게 되돌린다
      visitRef.current = previous;
      setVisit(previous);
      setHoursFailed(true);
    }
  }

  function addMessage(message: Message) {
    setMessages((previous) => [...previous, message]);
  }

  /** 전에 같은 조건으로 찾은 적이 있으면 그때의 위치 이름을 쓴다. */
  function findName(searched: Searched) {
    return messages.find(
      (message) => message.basis && sameBasis(message.basis, searched),
    )?.basis?.name;
  }

  function handleReply(reply: QuickReply) {
    if (reply.newChat) onNewChat?.(reply.text || undefined);
    else if (reply.group)
      send(reply.text, { group: reply.group, open_only: false });
    else send(reply.text);
  }

  /** 마지막 답변 아래에 보여줄 버튼. 새 채팅을 열 수 없으면 그 버튼은 뺀다. */
  function readReplies(message: Message, isOldBasis: boolean) {
    const replies = message.choices ? [] : quickReplies(message.text);
    // 조건이 바뀌면 옛 후보의 수라서 권하지 않는다
    if (message.otherGroup && !isOldBasis) {
      replies.push(otherGroupReply(message.otherGroup));
    }
    // 지금 찾은 가게 중에서 정하고 더 고를 것이 없을 때만 다른 곳을 권한다
    if (replies.length === 0 && message.chosen) replies.push(OTHER_PLACE);
    return replies.filter((reply) => !reply.newChat || onNewChat);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = input.trim();
    if (!text || loading) return;
    setInput("");
    // 지난 카드를 보면서 "2번"이라고 직접 쓰면 지금 지도에 보이는 2번을 뜻한다
    // 서버에는 1번부터 차례로 알려주므로 번호가 빠진 묶음은 쓰지 않는다
    const isViewed =
      /\d\s*번|번째/.test(text) &&
      chat.places.every((place, index) => place.number === index + 1);
    send(text, undefined, isViewed ? chat.places : lastRound);
  }

  /** round는 말에 나온 번호의 기준이다. retry면 실패한 말과 오류 안내를 지우고 다시 보낸다. */
  async function send(
    text: string,
    choice?: Choice,
    round: Place[] = lastRound,
    retry = false,
  ) {
    if (!threadId.current) threadId.current = newThreadId();

    // 실패하면 버튼을 다시 보여주기 위해 기억해 둔다
    const choices = messages.at(-1)?.choices;

    setMessages((previous) => [
      ...(retry ? previous.slice(0, -2) : previous),
      { role: "user", text },
    ]);
    setWaitingCards(leadsToCards(choices, choice));
    setHoursFailed(false);
    onLoading(true);
    onStart(id);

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
          // 마지막 답변의 번호면 서버가 이미 안다
          viewing: round === lastRound ? [] : round.map((place) => place.id),
        }),
      });
      if (response.status === 429) {
        // 하루 사용량을 다 썼다. 다시 보내도 같으므로 버튼 없이 이유만 알린다
        const { detail }: { detail: string } = await response.json();
        addMessage({ role: "dotchi", text: detail, choices });
        return;
      }
      if (!response.ok) throw new Error(`서버 오류: ${response.status}`);

      const data: {
        reply: string;
        places: Place[];
        choices: Choices | null;
        added: boolean; // 앞에서 본 가게에 이어 붙인 답인지
        other_group: OtherGroup | null;
        chosen: boolean;
        moved: (Pin & { name: string }) | null;
        searched: Searched | null;
        reach: number | null;
        visit: Visit; // 카드의 영업시간이 어느 날의 것인지
        food: string | null; // 찾은 음식의 한국어 이름
      } = await response.json();
      const origin = data.moved
        ? { lat: data.moved.lat, lng: data.moved.lng }
        : pin;
      const basis = data.searched && {
        ...data.searched,
        reach: data.reach ?? data.searched.radius,
        name: findName(data.searched) ?? data.moved?.name ?? pinName,
      };
      // 이미 번호가 있는 가게만 나오면 같은 묶음이다 (agent.py의 number_places와 같게).
      // 다른 곳으로 옮겼거나 새로 찾아 첫 질문을 할 때는 새 묶음으로 바꾼다
      const isNewQuestion =
        data.choices && !("options" in data.choices && data.choices.more);
      const isSameRound =
        !data.moved &&
        !isNewQuestion &&
        data.places.every((next) =>
          round.some(
            (place) => place.id === next.id && place.number === next.number,
          ),
        );
      const nextRound = data.added
        ? [
            ...round,
            ...data.places.filter(
              (next) => !round.some((place) => place.id === next.id),
            ),
          ]
        : isSameRound
          ? round
          : data.places;
      if (data.added) {
        // 먼저 본 카드도 같은 묶음으로 합쳐 번호와 지도가 함께 남게 한다
        setMessages((previous) =>
          previous.map((message) =>
            message.round === round
              ? { ...message, round: nextRound }
              : message,
          ),
        );
      }
      addMessage({
        role: "dotchi",
        text: data.reply,
        places: data.places,
        round: nextRound,
        food: data.food,
        origin,
        choices: data.choices,
        otherGroup: data.other_group,
        chosen: data.chosen,
        basis,
      });
      onSearched(id, basis, data.food);
      // 글로 "1월 2일에 갈 거야"라고 말했으면 달력도 그날로, 아니면 새 카드를 달력의 날로 맞춘다
      const isNewDay = data.visit !== saidVisit.current;
      saidVisit.current = data.visit;
      if (data.visit !== visitRef.current) {
        showHours(isNewDay ? data.visit : visitRef.current);
      }
      if (data.moved) {
        onMoved(id, origin, data.moved.name);
        map?.panTo(origin);
      }
      onPlaces(id, nextRound, data.places);
    } catch {
      addMessage({
        role: "dotchi",
        text: "답변을 가져오지 못했어요. 잠시 후 다시 보내 주세요.",
        choices,
        failed: { text, choice, round },
      });
    } finally {
      onLoading(false);
    }
  }

  // 다른 채팅의 버튼으로 열렸으면 그 말을 바로 보낸다
  const sendFirst = useEffectEvent(send);
  useEffect(() => {
    const first = chat.firstMessage;
    if (!first) return;
    // 개발 중에는 React가 effect를 두 번 실행한다. 앞의 것을 취소해 한 번만 보낸다
    const timer = setTimeout(() => sendFirst(first));
    return () => clearTimeout(timer);
  }, [chat.firstMessage]);

  return (
    <div className={hidden ? "hidden" : "flex min-h-0 flex-1 flex-col"}>
      <div
        className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4"
      >
        <VisitContext value={{ visit, onChange: showHours }}>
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
          const round = message.round ?? [];
          // 지도에 없는 번호는 흐리게, 정보창을 연 가게의 강조도 지도와 같은 묶음에만 한다
          const isOnMap = round === chat.places;
          const shownId = isOnMap ? selectedId : undefined;
          const isOld = Boolean(oldBasis) || round !== lastRound;
          const startsRound =
            messages.find((item) => item.round === round) === message;
          const title = message.places?.length
            ? (isOld || startsRound) && message.basis
            : oldBasis;
          const selectPlace = (place: Place) => onSelectPlace(id, place, round);
          return (
            <div
              key={index}
              ref={isLast ? lastRef : undefined}
              className="flex scroll-mt-4 flex-col gap-2"
            >
              {title && (
                <p className="text-xs font-bold text-muted">
                  {[
                    isOld && "이전 결과",
                    `${title.name} 주변 ${title.radius}m`,
                    message.food,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              )}
              <div
                className={`flex flex-col gap-2 ${oldBasis ? "opacity-50" : ""} ${
                  isOnMap ? "" : "[--color-badge:var(--color-line-strong)]"
                }`}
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
                    selectedId={shownId}
                    onSelect={selectPlace}
                  />
                ) : (
                  <>
                    {message.places && message.places.length > 1 ? (
                      <CardSlider
                        places={message.places}
                        origin={message.origin}
                        selectedId={shownId}
                        onSelect={selectPlace}
                        onView={(place) => {
                          // 다른 곳에서 고른 가게로 저절로 넘어간 것이면 이미 지도에 있다
                          if (!isLast && place.id === shownId) return;
                          onViewPlace(id, place, round);
                        }}
                      />
                    ) : (
                      message.places?.map((place) => (
                        <PlaceCard
                          key={place.id}
                          place={place}
                          origin={message.origin}
                          selected={place.id === shownId}
                          onSelect={selectPlace}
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
                    const { text, choice, round } = message.failed!;
                    send(text, choice, round, true);
                  }}
                  className="self-start rounded-full bg-shu px-4 py-2 text-sm font-bold text-white hover:bg-shu-dark"
                >
                  다시 보내기
                </button>
              )}
              {/* 지난 질문의 버튼은 숨긴다. 조건이 바뀌면 옛 후보의 수라서 함께 숨긴다 */}
              {isLast &&
                message.choices &&
                !oldBasis &&
                ("groups" in message.choices ? (
                  <GroupChoice
                    choices={message.choices}
                    onChoose={(text, choice) => send(text, choice)}
                  />
                ) : (
                  <NarrowChoice
                    choices={message.choices}
                    onChoose={(text, choice) => send(text, choice)}
                  />
                ))}
              {isLast &&
                message.role === "dotchi" &&
                !message.failed && (
                <QuickReplies
                  label="빠른 답변"
                  replies={readReplies(message, Boolean(oldBasis))}
                  onReply={handleReply}
                />
              )}
            </div>
          );
        })}
        </VisitContext>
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
            <QuickReplies label="음식 예시" replies={EXAMPLES} onReply={handleReply} />
          </div>
        )}
        {loading && <Waiting withCards={waitingCards} />}
        <div ref={endRef} />
      </div>

      {hoursFailed && (
        <p role="alert" className="border-t border-line bg-yuzu px-4 py-2 text-sm text-amber-900">
          영업시간을 가져오지 못했어요. 날짜를 다시 골라 주세요.
        </p>
      )}
      {isStale && !loading && (
        <StaleNotice
          pinName={pinName}
          radius={radius}
          onSearch={() => send("바꾼 위치와 반경에서 다시 찾아 주세요")}
          onRestore={() => {
            onRestore(id);
            // 지도도 원래 핀으로 옮긴다
            const basis = messages.findLast((message) => message.basis)?.basis;
            if (basis) map?.panTo(basis.pin);
          }}
        />
      )}

      <form
        onSubmit={handleSubmit}
        className="flex gap-2 border-t border-line bg-paper px-4 pb-2 pt-4 max-md:pt-3"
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
    </div>
  );
}
