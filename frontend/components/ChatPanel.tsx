"use client";

import { useRef, useState } from "react";
import ChatTabs from "@/components/ChatTabs";
import Conversation, { type ChatEvents } from "@/components/Conversation";
import { Noren } from "@/components/Logo";
import SavedList from "@/components/SavedList";
import ServiceNotice from "@/components/ServiceNotice";
import { canAddChat, type Chat } from "@/lib/chats";
import { useSaved, type SavedPlace } from "@/lib/saved";

export type Pin = { lat: number; lng: number };

/** 가는 날의 영업시간. 코드가 계산하므로 날을 바꾸면 이것만 새로 받는다 */
export type Hours = {
  hours: string;
  status: string | null; // 영업 중, 영업 종료 등. 모르거나 오늘이 아니면 null
  special_days: string[]; // 7일 안에 평소와 다르게 영업하는 날
  closed: boolean; // 가는 날 쉬는지
};

export type Place = Pin & Hours & {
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
  open_count: number; // 오늘이면 지금 영업 중인 가게, 다른 날이면 그날 여는 가게의 수
};

/** 첫 질문의 버튼 */
export type GroupChoices = {
  groups: Group[];
  open_label: string; // "지금 영업 중인 곳만"이나 "1월 2일(토)에 여는 곳만"
};

/** 좁히는 질문의 버튼. more는 카드를 본 뒤 아직 안 본 선택지를 보여줄 때다 */
export type NarrowChoices = {
  options: { id: number; label: string; count: number }[];
  more: boolean;
};

/** 인기와 숨은 중 아직 안 본 쪽 */
export type OtherGroup = { group: Group["group"]; label: string; count: number };

export type Choices = GroupChoices | NarrowChoices;

export type Choice =
  | { group: Group["group"] | "전체"; open_only: boolean }
  | { option: number }; // 선택지의 id. 0은 "골라 주세요"

type Props = ChatEvents & {
  chats: Chat[];
  currentId: number;
  mapOpen: boolean; // 휴대폰에서 지도를 펼쳤는지
  onToggleMap: () => void;
  onOpenChat: (id: number) => void;
  onAddChat: (firstMessage?: string) => void;
  onCloseChat: (id: number) => void;
  openedSavedId?: string;
  onOpenSaved: (place: SavedPlace) => void;
};

export default function ChatPanel({
  chats,
  currentId,
  mapOpen,
  onToggleMap,
  onOpenChat,
  onAddChat,
  onCloseChat,
  openedSavedId,
  onOpenSaved,
  ...events
}: Props) {
  const [loading, setLoading] = useState(false);
  const savedCount = useSaved().length;
  const [showSaved, setShowSaved] = useState(false);
  // 한 번 연 목록은 숨기기만 한다. 열 때마다 구글에 다시 요청하지 않기 위해서다
  const [openedSaved, setOpenedSaved] = useState(false);
  const foldedMap = useRef(false); // 목록을 열면서 지도를 접었는지

  /** 휴대폰에서는 목록이 넓게 보이도록 지도를 접고, 대화로 돌아가면 다시 편다. 넓은 화면의 지도는 늘 보인다. */
  function toggleSaved() {
    if (!showSaved) foldedMap.current = mapOpen;
    // 목록을 보는 동안 직접 지도를 폈으면 그대로 둔다
    if (showSaved ? foldedMap.current && !mapOpen : mapOpen) onToggleMap();
    setShowSaved(!showSaved);
    setOpenedSaved(true);
  }

  return (
    <section className="flex h-full flex-col bg-cream text-ink">
      <header className="flex items-center gap-2 whitespace-nowrap bg-shu px-4 py-3 text-white max-md:py-2">
        <h1 className="mr-auto flex items-center gap-2 font-display text-xl font-bold">
          <Noren className="h-5 w-6 shrink-0" />
          Dotchi
        </h1>
        <button
          onClick={onToggleMap}
          aria-expanded={mapOpen}
          className="rounded bg-shu-dark min-h-10 px-3 py-1.5 text-sm hover:bg-ink md:hidden"
        >
          {mapOpen ? "지도 접기" : "지도 보기"}
        </button>
        <button
          onClick={toggleSaved}
          className="rounded bg-shu-dark px-3 py-1.5 text-sm hover:bg-ink max-md:min-h-10"
        >
          {showSaved ? (
            "대화로 돌아가기"
          ) : (
            <>
              저장<span className="max-md:sr-only">한 곳</span> {savedCount}
            </>
          )}
        </button>
      </header>

      {openedSaved && (
        <div
          className={`min-h-0 flex-1 overflow-y-auto p-4 ${showSaved ? "" : "hidden"}`}
        >
          <SavedList
            openedId={openedSavedId}
            onOpen={onOpenSaved}
            onFind={toggleSaved}
          />
        </div>
      )}

      <div
        className={showSaved ? "hidden" : "flex min-h-0 flex-1 flex-col"}
      >
        {/* 첫 화면은 좁은 휴대폰에서도 음식 버튼이 보이도록 탭을 아직 띄우지 않는다 */}
        {(chats.length > 1 || chats[0].started) && (
          <ChatTabs
            chats={chats}
            currentId={currentId}
            disabled={loading}
            onOpen={onOpenChat}
            onAdd={() => onAddChat()}
            onClose={onCloseChat}
          />
        )}
        {chats.map((chat) => (
          <Conversation
            key={chat.id}
            chat={chat}
            hidden={chat.id !== currentId}
            loading={loading && chat.id === currentId}
            onLoading={setLoading}
            onNewChat={canAddChat(chats) ? onAddChat : undefined}
            {...events}
          />
        ))}
      </div>

      <ServiceNotice started={chats.some((chat) => chat.started)} />
    </section>
  );
}
