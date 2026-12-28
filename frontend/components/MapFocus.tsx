"use client";

import { useEffect } from "react";
import { useMap } from "@vis.gl/react-google-maps";
import type { Place } from "@/components/ChatPanel";

const FOCUS_ZOOM = 16;
const PANEL_WIDTH = 376; // 오른쪽 정보창 너비와 여백 (PlacePanel)

/** 고른 가게가 정보창에 가려지지 않게 지도를 옮긴다. */
export default function MapFocus({ place }: { place: Place | null }) {
  const map = useMap();

  useEffect(() => {
    if (!map || !place) return;
    const zoom = Math.max(map.getZoom() ?? 0, FOCUS_ZOOM);
    const width = map.getDiv().clientWidth;
    // 정보창이 지도를 거의 다 덮는 좁은 화면에서는 가운데에 둔다
    const shift = width > PANEL_WIDTH + 120 ? PANEL_WIDTH / 2 : 0;
    const lngPerPixel = 360 / (256 * 2 ** zoom);
    map.setZoom(zoom);
    map.panTo({ lat: place.lat, lng: place.lng + shift * lngPerPixel });
  }, [map, place]);

  return null;
}
