"use client";

import { useCallback, useState } from "react";
import {
  AdvancedMarker,
  APIProvider,
  Circle,
  Map,
  type MapMouseEvent,
} from "@vis.gl/react-google-maps";
import ChatPanel, { type Pin, type Place } from "@/components/ChatPanel";
import PlacePanel from "@/components/PlacePanel";
import PlaceSearch from "@/components/PlaceSearch";

const API_KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY ?? "";
const RADIUS_OPTIONS = [300, 500, 1000];
const SHINJUKU = { lat: 35.6896, lng: 139.7006 };

export default function Home() {
  const [pin, setPin] = useState<Pin>(SHINJUKU);
  const [pinName, setPinName] = useState("신주쿠역");
  const [radius, setRadius] = useState(500);
  const [places, setPlaces] = useState<Place[]>([]);
  const [selected, setSelected] = useState<Place | null>(null);

  // 검색으로 고른 장소의 ID (지도를 눌러 고른 위치면 null)
  const [searchedId, setSearchedId] = useState<string | null>(null);
  // 숫자가 바뀌면 검색창을 새로 만들어 비운다
  const [searchKey, setSearchKey] = useState(0);

  const movePin = useCallback((nextPin: Pin, name: string, id?: string) => {
    setPin(nextPin);
    setPinName(name);
    setSearchedId(id ?? null);
    setPlaces([]);
    setSelected(null);
  }, []);

  function showPlaces(nextPlaces: Place[]) {
    setPlaces(nextPlaces);
    setSelected(null);
  }

  function handleClick(event: MapMouseEvent) {
    if (event.detail.latLng) {
      movePin(event.detail.latLng, "지도에서 고른 위치");
      setSearchKey((key) => key + 1);
    }
  }

  return (
    <main className="flex h-screen flex-col md:flex-row">
      <div className="relative min-h-0 flex-1">
        <APIProvider apiKey={API_KEY} language="ko">
          <Map
            mapId="DEMO_MAP_ID"
            defaultCenter={SHINJUKU}
            defaultZoom={15}
            mapTypeControl={false}
            onClick={handleClick}
          >
            <AdvancedMarker position={pin} />
            {places.map((place, index) => (
              <AdvancedMarker
                key={place.id}
                position={place}
                onClick={() => setSelected(place)}
                title={`${place.name} (${place.distance_m}m)`}
                zIndex={places.length - index}
              >
                <div className="flex h-8 w-8 items-center justify-center rounded-full border-2 border-white bg-black font-bold text-white shadow">
                  {index + 1}
                </div>
              </AdvancedMarker>
            ))}
            <Circle
              center={pin}
              radius={radius}
              clickable={false}
              strokeColor="#e11d48"
              strokeWeight={2}
              fillColor="#e11d48"
              fillOpacity={0.12}
            />
          </Map>
          <div className="absolute left-4 top-4 w-80 max-w-[calc(100%-6rem)] text-black">
            <PlaceSearch key={searchKey} onSelect={movePin} />
            <p className="mt-2 inline-block rounded bg-white px-3 py-1 text-sm shadow">
              기준: {pinName}
            </p>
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
              distance={selected.distance_m}
              onClose={() => setSelected(null)}
            />
          )}
        </APIProvider>
        <div className="absolute bottom-8 left-4 flex gap-2 rounded bg-white p-3 text-black shadow">
          {RADIUS_OPTIONS.map((meters) => (
            <button
              key={meters}
              onClick={() => setRadius(meters)}
              className={`rounded px-3 py-1 ${
                radius === meters ? "bg-rose-600 text-white" : "bg-gray-100"
              }`}
            >
              {meters}m
            </button>
          ))}
        </div>
      </div>
      <aside className="h-1/2 md:h-full md:w-96">
        <ChatPanel
          pin={pin}
          radius={radius}
          onPlaces={showPlaces}
          onSelectPlace={setSelected}
        />
      </aside>
    </main>
  );
}
