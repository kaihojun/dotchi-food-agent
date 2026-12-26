"use client";

import { useState } from "react";
import {
  AdvancedMarker,
  APIProvider,
  Circle,
  Map,
  type MapMouseEvent,
} from "@vis.gl/react-google-maps";
import ChatPanel, { type Pin, type Place } from "@/components/ChatPanel";

const API_KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY ?? "";
const RADIUS_OPTIONS = [300, 500, 1000];
const SHINJUKU = { lat: 35.6896, lng: 139.7006 };

export default function Home() {
  const [pin, setPin] = useState<Pin>(SHINJUKU);
  const [radius, setRadius] = useState(500);
  const [places, setPlaces] = useState<Place[]>([]);

  function handleClick(event: MapMouseEvent) {
    if (event.detail.latLng) {
      setPin(event.detail.latLng);
      setPlaces([]);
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
            onClick={handleClick}
          >
            <AdvancedMarker position={pin} />
            {places.map((place) => (
              <AdvancedMarker key={place.id} position={place}>
                <div className="rounded-full bg-black px-3 py-1 text-sm font-bold text-white shadow">
                  {place.name}
                  {place.rating !== null && ` ★${place.rating}`}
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
        <ChatPanel pin={pin} radius={radius} onPlaces={setPlaces} />
      </aside>
    </main>
  );
}
