import type { Pin, Place } from "@/components/ChatPanel";
import type { Focus } from "@/components/MapFocus";
import type { Basis } from "@/lib/basis";

export const MAX_CHATS = 5;
const SHINJUKU = { lat: 35.6896, lng: 139.7006 };

/** 채팅마다 따로 기억하는 지도의 모습. 대화 내용은 Conversation이 기억한다. */
export type Chat = {
  id: number; // 탭에 보이는 번호. 서버의 대화 번호와는 다르다
  label: string | null; // 처음 찾은 곳과 음식. 아직 찾지 않았으면 null
  started: boolean; // 말을 한 번이라도 보냈는지
  firstMessage: string | null; // 채팅이 열리면 바로 보낼 말
  pin: Pin;
  pinName: string;
  radius: number;
  places: Place[];
  selected: Place | null; // 정보창을 연 가게
  // 지금 보고 있는 가게. 지도에서 가운데에 두고 번호를 강조한다
  focus: Focus | null;
  // 지금 보이는 가게를 찾은 조건. 핀이나 반경이 달라지면 옛 결과로 본다
  basis: Basis | null;
};

export type ChatBook = { chats: Chat[]; currentId: number };

/** 새 채팅. 보던 채팅이 있으면 그 핀과 반경에서 시작한다. */
export function newChat(
  id: number,
  from?: Chat,
  firstMessage: string | null = null,
): Chat {
  return {
    id,
    label: null,
    started: false,
    firstMessage,
    pin: from?.pin ?? SHINJUKU,
    pinName: from?.pinName ?? "신주쿠역",
    radius: from?.radius ?? 500,
    places: [],
    selected: null,
    focus: null,
    basis: null,
  };
}

const nextId = (chats: Chat[]) => Math.max(...chats.map((chat) => chat.id)) + 1;

/** 아직 말을 보내지 않은 채팅 */
const findEmpty = (chats: Chat[]) => chats.find((chat) => !chat.started);

/** 새로 만들 자리가 있거나, 대신 열 빈 채팅이 있는지 */
export const canAddChat = (chats: Chat[]) =>
  chats.length < MAX_CHATS || findEmpty(chats) !== undefined;

/** 새 채팅을 연다. 빈 채팅이 있으면 또 만들지 않고 그 채팅을 쓴다. */
export function addChat(
  { chats, currentId }: ChatBook,
  firstMessage: string | null = null,
): ChatBook {
  if (!canAddChat(chats)) return { chats, currentId };
  const current = chats.find((chat) => chat.id === currentId);
  const empty = findEmpty(chats);
  if (empty) {
    const fresh = newChat(empty.id, current, firstMessage);
    return {
      chats: chats.map((chat) => (chat === empty ? fresh : chat)),
      currentId: empty.id,
    };
  }
  const id = nextId(chats);
  return {
    chats: [...chats, newChat(id, current, firstMessage)],
    currentId: id,
  };
}

/** 보던 채팅을 닫으면 옆 채팅을 연다. 하나 남은 것을 닫으면 새 채팅이 열린다. */
export function closeChat({ chats, currentId }: ChatBook, id: number): ChatBook {
  const index = chats.findIndex((chat) => chat.id === id);
  if (index < 0) return { chats, currentId };
  const rest = chats.filter((chat) => chat.id !== id);
  if (rest.length === 0) {
    const fresh = newChat(nextId(chats), chats[index]);
    return { chats: [fresh], currentId: fresh.id };
  }
  const neighbor = rest[Math.min(index, rest.length - 1)];
  return { chats: rest, currentId: id === currentId ? neighbor.id : currentId };
}
