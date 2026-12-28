"use client";

import { useCallback, useRef, useState } from "react";
import {
  AdvancedMarker,
  APIProvider,
  Circle,
  Map,
  type MapMouseEvent,
} from "@vis.gl/react-google-maps";
import ChatPanel, { type Pin, type Place } from "@/components/ChatPanel";
import MapFocus from "@/components/MapFocus";
import PlacePanel from "@/components/PlacePanel";
import PlaceSearch from "@/components/PlaceSearch";
import ReachCircle from "@/components/ReachCircle";
import SavedMarkers, { Heart, Ripple } from "@/components/SavedMarkers";
import { sameBasis, type Basis } from "@/lib/basis";
import {
  addChat,
  closeChat,
  newChat,
  type Chat,
  type ChatBook,
} from "@/lib/chats";
import { distanceM } from "@/lib/directions";
import { useSaved, type SavedPlace } from "@/lib/saved";

const API_KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY ?? "";
const RADIUS_OPTIONS = [300, 500, 1000];
const WIDE_SCREEN = "(min-width: 768px)"; // 테일윈드의 md

export default function Home() {
  const [{ chats, currentId }, setBook] = useState<ChatBook>({
    chats: [newChat(1)],
    currentId: 1,
  });
  // 지도는 하나만 두고, 보고 있는 채팅의 핀과 가게를 보여준다
  const chat = chats.find((item) => item.id === currentId) ?? chats[0];
  const { pin, pinName, radius, places, selected, focus, basis } = chat;
  const isStale = basis !== null && !sameBasis(basis, { pin, radius });
  // 카드를 넘길 때 정보창도 띄울지. 직접 닫으면 다시 열 때까지 띄우지 않는다
  const followInfo = useRef(true);

  const saved = useSaved();
  // 지도의 하트나 저장 목록에서 연 가게
  const [openedSaved, setOpenedSaved] = useState<SavedPlace | null>(null);

  // 지도에서 크게 보여줄 가게. 저장한 가게를 열었으면 그 가게가 먼저다
  const activeId = openedSaved?.id ?? focus?.place.id;

  // 검색으로 고른 장소의 ID (지도를 눌러 고른 위치면 null)
  const [searchedId, setSearchedId] = useState<string | null>(null);
  // 숫자가 바뀌면 검색창을 새로 만들어 비운다
  const [searchKey, setSearchKey] = useState(0);
  // 휴대폰에서만 쓴다. 넓은 화면에서는 지도가 늘 보인다
  const [mapOpen, setMapOpen] = useState(true);

  const update = useCallback(
    (id: number, change: (chat: Chat) => Partial<Chat>) =>
      setBook((book) => ({
        ...book,
        chats: book.chats.map((item) =>
          item.id === id ? { ...item, ...change(item) } : item,
        ),
      })),
    [],
  );

  const movePin = useCallback(
    (nextPin: Pin, name: string, placeId?: string) => {
      setSearchedId(placeId ?? null);
      // 추천받은 가게의 번호는 지도에 그대로 둔다
      update(currentId, () => ({
        pin: nextPin,
        pinName: name,
        selected: null,
        focus: null,
      }));
    },
    [currentId, update],
  );

  /** 가게 정보창을 연다. */
  const openInfo = useCallback(
    (id: number, place: Place, round: Place[]) => {
      followInfo.current = true;
      setOpenedSaved(null);
      update(id, () => ({
        places: round,
        selected: place,
        focus: { place, withPanel: true },
      }));
    },
    [update],
  );

  /** 지도의 하트나 저장 목록의 가게를 누르면 추천 가게의 정보창 자리에 그 가게를 보여준다. */
  function openSaved(place: SavedPlace) {
    setOpenedSaved(place);
    update(currentId, () => ({ selected: null }));
  }

  function closeInfo() {
    followInfo.current = false;
    update(currentId, () => ({ selected: null }));
  }

  /** 카드를 넘기면 지도가 그 가게와 함께 나온 가게들을 보여준다. 휴대폰은 정보창이 화면을 다 덮으므로 띄우지 않는다. */
  const viewPlace = useCallback(
    (id: number, place: Place, round: Place[]) => {
      setOpenedSaved(null);
      const withPanel = followInfo.current && matchMedia(WIDE_SCREEN).matches;
      update(id, () => ({
        places: round,
        selected: withPanel ? place : null,
        focus: { place, withPanel },
      }));
    },
    [update],
  );

  // AI가 말을 듣고 핀을 옮긴 경우. 지도에서 고른 것처럼 검색창도 비운다
  function handleMoved(id: number, nextPin: Pin, name: string) {
    update(id, () => ({
      pin: nextPin,
      pinName: name,
      selected: null,
      focus: null,
    }));
    clearSearch();
  }

  function clearSearch() {
    setSearchedId(null);
    setSearchKey((key) => key + 1);
  }

  /** 새 답변의 가게를 지도에 표시한다. shown은 round 가운데 이번 답변에 나온 가게다. */
  function showPlaces(id: number, round: Place[], shown: Place[]) {
    // 휴대폰에서는 카드가 처음 나올 때 지도를 접어 대화를 넓게 보여준다
    if (places.length === 0 && round.length > 0) setMapOpen(false);
    update(id, (current) => {
      // 같은 가게가 다시 나오면 정보창을 그대로 둬서 구글에 다시 요청하지 않는다
      const isSame = shown.some((place) => place.id === current.selected?.id);
      return {
        places: round,
        selected: isSame ? current.selected : null,
        focus: null,
      };
    });
  }

  /** 새로 찾은 것이 아니면 처음 찾았을 때의 이름을 그대로 둔다. */
  function handleSearched(id: number, next: Basis | null, food: string | null) {
    update(id, (current) => ({
      basis:
        current.basis && next && sameBasis(current.basis, next)
          ? { ...current.basis, reach: next.reach }
          : next,
      // 탭 이름은 처음 찾은 것으로 정하고 바꾸지 않는다
      label:
        current.label ?? (next && [next.name, food].filter(Boolean).join(" · ")),
    }));
  }

  function restoreBasis(id: number) {
    if (!basis) return;
    handleMoved(id, basis.pin, basis.name);
    update(id, () => ({ radius: basis.radius }));
  }

  /** 채팅을 바꾼다. 지도는 MapFocus가 그 채팅의 자리로 옮긴다. */
  function changeChat(change: (book: ChatBook) => ChatBook) {
    setBook(change);
    setOpenedSaved(null);
    clearSearch();
  }

  function handleClick(event: MapMouseEvent) {
    if (event.detail.latLng) {
      movePin(event.detail.latLng, "지도에서 고른 위치");
      setSearchKey((key) => key + 1);
    }
  }

  return (
    <APIProvider apiKey={API_KEY} language="ko">
      <main className="flex h-dvh flex-col md:flex-row">
        <div
          className={`relative overflow-hidden md:visible md:h-full md:flex-1 md:@container ${
            // 휴대폰에서 가게를 보는 동안에는 카드가 다 보이도록 지도를 줄인다
            !mapOpen ? "invisible h-0" : focus ? "h-1/4" : "h-[45%]"
          }`}
        >
          <Map
            mapId="DEMO_MAP_ID"
            defaultCenter={pin}
            defaultZoom={15}
            mapTypeControl={false}
            streetViewControl={false}
            fullscreenControl={false}
            onClick={handleClick}
          >
            <AdvancedMarker position={pin} />
            {places.map((place, index) => (
              <AdvancedMarker
                key={place.id}
                position={place}
                onClick={() => openInfo(currentId, place, places)}
                title={`${place.name} (${distanceM(pin, place)}m)`}
                zIndex={
                  place.id === activeId ? 100 : places.length - index
                }
              >
                <div
                  className={`group relative flex items-center justify-center rounded-full border-2 border-white font-bold text-white shadow ${
                    isStale ? "opacity-50" : ""
                  } ${
                    place.id === activeId
                      ? "h-11 w-11 bg-shu text-lg"
                      : "h-8 w-8 bg-ink"
                  }`}
                >
                  {place.id === openedSaved?.id && <Ripple />}
                  <span className="relative">{place.number}</span>
                  {saved.some((item) => item.id === place.id) && (
                    <Heart className="absolute -right-2.5 -top-2.5 h-5 w-5" />
                  )}
                  {/* 가까운 가게끼리 이름이 겹치지 않게, 보고 있거나 마우스를 올린 가게만 이름을 보여준다 */}
                  <span
                    className={`absolute left-1/2 top-full mt-0.5 max-w-32 -translate-x-1/2 truncate rounded bg-paper px-1.5 py-0.5 text-xs shadow ${
                      place.id === activeId
                        ? "text-shu-dark"
                        : "hidden text-ink group-hover:block"
                    }`}
                  >
                    {place.name}
                  </span>
                </div>
              </AdvancedMarker>
            ))}
            <SavedMarkers
              hiddenIds={places.map((place) => place.id)}
              openedId={openedSaved?.id}
              onOpen={openSaved}
            />
            <Circle
              center={pin}
              radius={radius}
              clickable={false}
              strokeColor="#cc3a1d"
              strokeWeight={2}
              fillColor="#cc3a1d"
              fillOpacity={0.12}
            />
            {basis && !isStale && basis.reach > radius && (
              <ReachCircle center={pin} radius={basis.reach} />
            )}
          </Map>
          <MapFocus chatId={currentId} pin={pin} focus={focus} />
          <div className="absolute left-4 top-4 w-80 max-w-[calc(100%-2rem)] text-sm text-ink">
            <div className={`mb-2 ${focus ? "max-md:hidden" : ""}`}>
              <PlaceSearch key={searchKey} onSelect={movePin} />
            </div>
            <div className="flex items-center gap-2">
              <p className="min-w-0 truncate rounded bg-paper px-3 py-1.5 shadow max-md:py-2.5">
                기준: {pinName}
              </p>
              <div
                role="group"
                aria-label="검색 반경"
                className="flex shrink-0 overflow-hidden rounded bg-paper shadow"
              >
                {RADIUS_OPTIONS.map((meters) => (
                  <button
                    key={meters}
                    onClick={() =>
                      update(currentId, () => ({ radius: meters }))
                    }
                    aria-pressed={radius === meters}
                    className={`px-2.5 py-1.5 max-md:min-h-10 ${
                      radius === meters
                        ? "bg-shu text-white"
                        : "hover:bg-sand"
                    }`}
                  >
                    {meters}m
                  </button>
                ))}
              </div>
            </div>
          </div>
          {searchedId && (
            <PlacePanel
              placeId={searchedId}
              name={pinName}
              side="left"
              onClose={() => setSearchedId(null)}
            />
          )}
          {openedSaved && (
            <PlacePanel
              placeId={openedSaved.id}
              name={openedSaved.memo || "저장한 가게"}
              side="right"
              origin={pin}
              onClose={() => setOpenedSaved(null)}
            />
          )}
          {selected && !openedSaved && (
            <PlacePanel
              placeId={selected.id}
              name={selected.name}
              side="right"
              origin={pin}
              distance={distanceM(pin, selected)}
              onClose={closeInfo}
            />
          )}
        </div>
        <aside className="min-h-0 flex-1 md:h-full md:w-[45%] md:max-w-[640px] md:flex-none">
          <ChatPanel
            chats={chats}
            currentId={currentId}
            mapOpen={mapOpen}
            onToggleMap={() => setMapOpen(!mapOpen)}
            onOpenChat={(id) =>
              changeChat((book) => ({ ...book, currentId: id }))
            }
            onAddChat={(firstMessage) =>
              changeChat((book) => addChat(book, firstMessage))
            }
            onCloseChat={(id) => changeChat((book) => closeChat(book, id))}
            openedSavedId={openedSaved?.id}
            onOpenSaved={openSaved}
            onStart={(id) => update(id, () => ({ started: true }))}
            onPlaces={showPlaces}
            onSearched={handleSearched}
            onRestore={restoreBasis}
            onMoved={handleMoved}
            onSelectPlace={openInfo}
            onViewPlace={viewPlace}
          />
        </aside>
      </main>
    </APIProvider>
  );
}
