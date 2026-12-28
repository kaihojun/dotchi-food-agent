"use client";

import { useEffect, useRef } from "react";
import { useMap } from "@vis.gl/react-google-maps";
import type { Pin, Place } from "@/components/ChatPanel";

const PIN_ZOOM = 15;
const FOCUS_ZOOM = 16;
export const SAVED_ZOOM = 17; // 저장한 가게는 하나만 보므로 더 가까이 본다
const PANEL_WIDTH = 376; // 오른쪽 정보창 너비와 여백 (PlacePanel)

/** 지도에서 가운데에 보여줄 가게. withPanel이면 정보창이 덮는 자리를 비워 둔다. */
export type Focus = { place: Place; withPanel: boolean };

/** 오른쪽 정보창이 덮는 자리를 빼고 가운데에 오게 지도를 옮긴다. */
export function centerOn(
  map: google.maps.Map,
  pin: Pin,
  withPanel: boolean,
  minZoom = FOCUS_ZOOM,
) {
  const zoom = Math.max(map.getZoom() ?? 0, minZoom);
  const width = map.getDiv().clientWidth;
  // 정보창이 지도를 거의 다 덮는 좁은 화면에서는 가운데에 둔다
  const shift = withPanel && width > PANEL_WIDTH + 120 ? PANEL_WIDTH / 2 : 0;
  const lngPerPixel = 360 / (256 * 2 ** zoom);
  map.setZoom(zoom);
  map.panTo({ lat: pin.lat, lng: pin.lng + shift * lngPerPixel });
}

/** 보고 있는 가게가 정보창에 가려지지 않게 지도를 옮긴다. */
export default function MapFocus({
  chatId,
  pin,
  focus,
}: {
  chatId: number;
  pin: Pin;
  focus: Focus | null;
}) {
  const map = useMap();
  const shownChat = useRef(chatId);

  // 채팅을 바꾸면 그 채팅의 핀으로 간다. 보던 가게가 있으면 아래에서 그 가게로 옮긴다
  useEffect(() => {
    if (!map || shownChat.current === chatId) return;
    shownChat.current = chatId;
    map.setZoom(PIN_ZOOM);
    map.panTo(pin);
  }, [map, chatId, pin]);

  useEffect(() => {
    if (map && focus) centerOn(map, focus.place, focus.withPanel);
  }, [map, focus]);

  return null;
}
