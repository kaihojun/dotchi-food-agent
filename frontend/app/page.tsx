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
import MapFocus, { centerOn } from "@/components/MapFocus";
import PlaceActions from "@/components/PlaceActions";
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
import { useSaved, useSpots, type SavedPlace } from "@/lib/saved";

const API_KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY ?? "";
const RADIUS_OPTIONS = [300, 500, 1000];
const WIDE_SCREEN = "(min-width: 768px)"; // 테일윈드의 md

/** 추천 카드가 아닌 곳에서 연 장소. 저장한 가게의 위치는 useSpots에 있다 */
type Opened = { id: string; name: string; pin?: Pin };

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
  const spots = useSpots();
  // 지도에 원래 있는 장소, 하트, 저장 목록에서 연 곳
  const [opened, setOpened] = useState<Opened | null>(null);
  const openedPin = opened ? (opened.pin ?? spots[opened.id]) : undefined;

  // 지도에서 크게 보여줄 가게. 따로 연 장소가 있으면 그곳이 먼저다
  const activeId = opened?.id ?? focus?.place.id;

  // 검색으로 고른 장소. 넓은 화면에서만 정보창을 띄운다
  const [searched, setSearched] = useState<Required<Opened> | null>(null);
  // 정보창을 연 장소를 지도에 표시할 자리
  const spot = opened ? { id: opened.id, pin: openedPin } : searched;
  // "핀 꽂기"를 누른 뒤, 지도에서 꽂을 곳을 누르기를 기다리는 중인지
  const [placing, setPlacing] = useState(false);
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
    (nextPin: Pin, name: string) => {
      setSearched(null);
      setOpened(null);
      setPlacing(false);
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

  /** 검색한 장소의 정보를 보여준다. 휴대폰은 정보창을 띄우지 않으므로 핀을 바로 옮긴다. */
  const showSearched = useCallback(
    (nextPin: Pin, name: string, id: string) => {
      if (!matchMedia(WIDE_SCREEN).matches) {
        movePin(nextPin, name);
        return;
      }
      setSearched({ id, name, pin: nextPin });
      setOpened(null);
      setPlacing(false);
      update(currentId, () => ({ selected: null, focus: null }));
    },
    [currentId, movePin, update],
  );

  /** 가게 정보창을 연다. */
  const openInfo = useCallback(
    (id: number, place: Place, round: Place[]) => {
      followInfo.current = true;
      setOpened(null);
      setPlacing(false);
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
    setOpened({ id: place.id, name: place.memo || "저장한 가게" });
    setSearched(null);
    setPlacing(false);
    update(currentId, () => ({ selected: null }));
  }

  function closeInfo() {
    followInfo.current = false;
    update(currentId, () => ({ selected: null }));
  }

  /** 카드를 넘기면 지도가 그 가게와 함께 나온 가게들을 보여준다. 휴대폰은 정보창이 화면을 다 덮으므로 띄우지 않는다. */
  const viewPlace = useCallback(
    (id: number, place: Place, round: Place[]) => {
      setOpened(null);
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
    setSearched(null);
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
    setOpened(null);
    setPlacing(false);
    clearSearch();
  }

  /** 핀을 꽂은 자리는 이름을 모른다. 채팅 탭에서 음식 이름이 잘리지 않게 짧게 쓴다. */
  function placePin(nextPin: Pin, name = "핀 위치") {
    movePin(nextPin, name);
    setSearchKey((key) => key + 1);
  }

  /** 평소에는 구글 지도처럼 누른 장소의 정보만 보여준다. 핀은 "핀 꽂기"로만 옮긴다. */
  function handleClick(event: MapMouseEvent) {
    const { latLng, placeId } = event.detail;
    if (!latLng) return;
    event.stop(); // 구글의 기본 말풍선 대신 우리 정보창을 쓴다
    if (placing) {
      placePin(latLng);
      return;
    }
    if (!placeId) {
      setOpened(null);
      return;
    }
    const place = places.find((item) => item.id === placeId);
    if (place) {
      openInfo(currentId, place, places);
      return;
    }
    setOpened({ id: placeId, name: "지도에서 고른 장소", pin: latLng });
    setSearched(null);
    update(currentId, () => ({ selected: null }));
    centerOn(event.map, latLng, true, 0); // 보던 확대 정도는 그대로 둔다
  }

  return (
    <APIProvider apiKey={API_KEY} language="ko">
      <main className="flex h-dvh flex-col md:flex-row">
        <div
          className={`relative overflow-hidden md:visible md:h-full md:flex-1 md:@container ${
            // 휴대폰에서 가게를 보는 동안에는 카드가 다 보이도록 지도를 줄인다. 핀을 꽂을 때는 다시 키운다
            !mapOpen ? "invisible h-0" : focus && !placing ? "h-1/4" : "h-[45%]"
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
            draggableCursor={placing ? "crosshair" : ""}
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
                  {place.id === opened?.id && <Ripple />}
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
            {/* 저장했거나 추천한 가게는 하트나 번호가 이미 있다 */}
            {spot?.pin &&
              ![...saved, ...places].some((item) => item.id === spot.id) && (
                <AdvancedMarker position={spot.pin} zIndex={200}>
                  <div className="relative h-5 w-5 translate-y-1/2">
                    <Ripple />
                    <div className="relative h-5 w-5 rounded-full border-[3px] border-white bg-shu shadow" />
                  </div>
                </AdvancedMarker>
              )}
            <SavedMarkers
              hiddenIds={places.map((place) => place.id)}
              openedId={opened?.id}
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
          {/* 휴대폰에서 가게를 보는 동안에는 검색창과 기준 위치를 숨기고 한 줄만 남긴다 */}
          <div className="pointer-events-none absolute inset-x-4 top-4 grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 text-sm text-ink *:pointer-events-auto">
            <div className={`max-w-80 ${focus ? "max-md:hidden" : ""}`}>
              <PlaceSearch key={searchKey} onSelect={showSearched} />
            </div>
            <button
              onClick={() => {
                setPlacing(!placing);
                setSearched(null);
              }}
              aria-pressed={placing}
              className={`col-start-2 row-start-1 flex h-12 justify-self-end items-center gap-1.5 whitespace-nowrap rounded-lg px-4 text-base font-bold text-white shadow-lg ${
                placing ? "bg-ink" : "bg-shu hover:bg-shu-dark"
              }`}
            >
              {!placing && (
                <svg viewBox="0 0 24 24" aria-hidden className="h-5 w-5 fill-current">
                  <path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7Zm0 9.5a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5Z" />
                </svg>
              )}
              {placing ? "취소" : "핀 꽂기"}
            </button>
            <div
              className={`col-span-2 row-start-2 flex max-w-80 items-center gap-2 md:@[43rem]:col-span-1 ${
                focus ? "max-md:col-span-1 max-md:row-start-1" : ""
              }`}
            >
              <p
                className={`min-w-0 truncate rounded bg-paper px-3 py-1.5 shadow max-md:py-2.5 ${
                  focus ? "max-md:hidden" : ""
                }`}
              >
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
            {placing && (
              <p
                role="status"
                // 버튼 바로 아래. 지도가 좁으면 범위 버튼 아래로 내려간다
                className="col-span-2 row-start-3 justify-self-end whitespace-nowrap rounded-lg bg-ink px-3 py-2 text-white shadow-lg md:@[43rem]:col-span-1 md:@[43rem]:col-start-2 md:@[43rem]:row-start-2"
              >
                맛집을 찾을 곳을 지도에서 눌러 주세요.
              </p>
            )}
          </div>
          {searched && (
            <PlacePanel
              placeId={searched.id}
              name={searched.name}
              side="left"
              actions={
                <PlaceActions
                  key={searched.id}
                  placeId={searched.id}
                  name={searched.name}
                  pin={searched.pin}
                  onPlacePin={(nextPin) => placePin(nextPin, searched.name)}
                />
              }
              onClose={() => setSearched(null)}
            />
          )}
          {opened && (
            <PlacePanel
              placeId={opened.id}
              name={opened.name}
              side="right"
              origin={pin}
              distance={openedPin && distanceM(pin, openedPin)}
              lowered={placing}
              actions={
                <PlaceActions
                  key={opened.id}
                  placeId={opened.id}
                  pin={openedPin}
                  onPlacePin={(nextPin) => placePin(nextPin)}
                />
              }
              onClose={() => setOpened(null)}
            />
          )}
          {selected && !opened && (
            <PlacePanel
              placeId={selected.id}
              name={selected.name}
              side="right"
              origin={pin}
              distance={distanceM(pin, selected)}
              lowered={placing}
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
            openedSavedId={opened?.id}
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
