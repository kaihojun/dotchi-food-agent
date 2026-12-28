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
import MapFocus, { type Focus } from "@/components/MapFocus";
import PlacePanel from "@/components/PlacePanel";
import PlaceSearch from "@/components/PlaceSearch";
import { sameBasis, type Basis } from "@/lib/basis";
import { distanceM } from "@/lib/directions";

const API_KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY ?? "";
const RADIUS_OPTIONS = [300, 500, 1000];
const WIDE_SCREEN = "(min-width: 768px)"; // 테일윈드의 md
const SHINJUKU = { lat: 35.6896, lng: 139.7006 };

export default function Home() {
  const [pin, setPin] = useState<Pin>(SHINJUKU);
  const [pinName, setPinName] = useState("신주쿠역");
  const [radius, setRadius] = useState(500);
  const [places, setPlaces] = useState<Place[]>([]);
  const [selected, setSelected] = useState<Place | null>(null);
  // 지금 보고 있는 가게. 지도에서 가운데에 두고 번호를 강조한다
  const [focus, setFocus] = useState<Focus | null>(null);
  // 카드를 넘길 때 정보창도 띄울지. 직접 닫으면 다시 열 때까지 띄우지 않는다
  const followInfo = useRef(true);
  // 지금 보이는 가게를 찾은 조건. 핀이나 반경이 달라지면 옛 결과로 본다
  const [basis, setBasis] = useState<Basis | null>(null);
  const isStale = basis !== null && !sameBasis(basis, { pin, radius });

  // 검색으로 고른 장소의 ID (지도를 눌러 고른 위치면 null)
  const [searchedId, setSearchedId] = useState<string | null>(null);
  // 숫자가 바뀌면 검색창을 새로 만들어 비운다
  const [searchKey, setSearchKey] = useState(0);
  // 휴대폰에서만 쓴다. 넓은 화면에서는 지도가 늘 보인다
  const [mapOpen, setMapOpen] = useState(true);

  const movePin = useCallback((nextPin: Pin, name: string, id?: string) => {
    setPin(nextPin);
    setPinName(name);
    setSearchedId(id ?? null);
    setSelected(null); // 추천받은 가게의 번호는 지도에 그대로 둔다
    setFocus(null);
  }, []);

  /** 가게 정보창을 연다. */
  const openInfo = useCallback((place: Place) => {
    followInfo.current = true;
    setSelected(place);
    setFocus({ place, withPanel: true });
  }, []);

  function closeInfo() {
    followInfo.current = false;
    setSelected(null);
  }

  /** 카드를 넘기면 지도가 따라간다. 휴대폰은 정보창이 화면을 다 덮으므로 띄우지 않는다. */
  const viewPlace = useCallback((place: Place) => {
    const withPanel = followInfo.current && matchMedia(WIDE_SCREEN).matches;
    setSelected(withPanel ? place : null);
    setFocus({ place, withPanel });
  }, []);

  // AI가 말을 듣고 핀을 옮긴 경우. 지도에서 고른 것처럼 검색창도 비운다
  function handleMoved(nextPin: Pin, name: string) {
    movePin(nextPin, name);
    setSearchKey((key) => key + 1);
  }

  /** reset이면 지도의 번호를 새로 바꾼다. 아니면 이미 있는 가게 이야기일 때 그대로 둔다. */
  function showPlaces(nextPlaces: Place[], reset: boolean) {
    // 휴대폰에서는 카드가 처음 나올 때 지도를 접어 대화를 넓게 보여준다
    if (places.length === 0 && nextPlaces.length > 0) setMapOpen(false);
    setPlaces((current) => {
      const known = nextPlaces.every((next) =>
        current.some((place) => place.id === next.id),
      );
      return !reset && known ? current : nextPlaces;
    });
    // 같은 가게가 다시 나오면 정보창을 그대로 둬서 구글에 다시 요청하지 않는다
    setSelected((current) =>
      nextPlaces.some((place) => place.id === current?.id) ? current : null,
    );
    setFocus(null);
  }

  /** 새로 찾은 것이 아니면 처음 찾았을 때의 이름을 그대로 둔다. */
  function handleSearched(next: Basis | null) {
    setBasis((current) =>
      current && next && sameBasis(current, next) ? current : next,
    );
  }

  function restoreBasis() {
    if (!basis) return;
    handleMoved(basis.pin, basis.name);
    setRadius(basis.radius);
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
            defaultCenter={SHINJUKU}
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
                onClick={() => openInfo(place)}
                title={`${place.name} (${distanceM(pin, place)}m)`}
                zIndex={
                  place.id === focus?.place.id ? 100 : places.length - index
                }
              >
                <div
                  className={`flex items-center justify-center rounded-full border-2 border-white font-bold text-white shadow ${
                    isStale ? "opacity-50" : ""
                  } ${
                    place.id === focus?.place.id
                      ? "h-11 w-11 bg-shu text-lg"
                      : "h-8 w-8 bg-ink"
                  }`}
                >
                  {place.number}
                </div>
              </AdvancedMarker>
            ))}
            <Circle
              center={pin}
              radius={radius}
              clickable={false}
              strokeColor="#cc3a1d"
              strokeWeight={2}
              fillColor="#cc3a1d"
              fillOpacity={0.12}
            />
          </Map>
          <MapFocus focus={focus} />
          <div className="absolute left-4 top-4 w-80 max-w-[calc(100%-2rem)] text-sm text-ink">
            <div className={`mb-2 ${focus ? "max-md:hidden" : ""}`}>
              <PlaceSearch key={searchKey} onSelect={movePin} />
            </div>
            <div className="flex items-center gap-2">
              <p className="min-w-0 truncate rounded bg-paper px-3 py-1.5 shadow">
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
                    onClick={() => setRadius(meters)}
                    aria-pressed={radius === meters}
                    className={`px-2.5 py-1.5 ${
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
          {selected && (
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
            pin={pin}
            pinName={pinName}
            radius={radius}
            mapOpen={mapOpen}
            onToggleMap={() => setMapOpen(!mapOpen)}
            isStale={isStale}
            onPlaces={showPlaces}
            onSearched={handleSearched}
            onRestore={restoreBasis}
            onMoved={handleMoved}
            selectedId={selected?.id}
            onSelectPlace={openInfo}
            onViewPlace={viewPlace}
          />
        </aside>
      </main>
    </APIProvider>
  );
}
