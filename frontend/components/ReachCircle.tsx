import { Polyline } from "@vis.gl/react-google-maps";
import type { Pin } from "@/components/ChatPanel";

const STEPS = 72;
const METERS_PER_DEGREE = 111_320;

type Props = { center: Pin; radius: number };

/** AI가 스스로 넓혀서 찾은 범위. 구글 지도의 원은 점선을 못 그려서 선으로 이어 그린다. */
export default function ReachCircle({ center, radius }: Props) {
  const lat = radius / METERS_PER_DEGREE;
  const lng = lat / Math.cos((center.lat * Math.PI) / 180);
  const path = Array.from({ length: STEPS + 1 }, (_, step) => {
    const angle = (step / STEPS) * 2 * Math.PI;
    return {
      lat: center.lat + lat * Math.sin(angle),
      lng: center.lng + lng * Math.cos(angle),
    };
  });

  return (
    <Polyline
      path={path}
      clickable={false}
      strokeOpacity={0}
      icons={[
        {
          icon: {
            path: "M 0,-1 0,1",
            strokeColor: "#cc3a1d",
            strokeOpacity: 0.8,
            scale: 2.5,
          },
          offset: "0",
          repeat: "14px",
        },
      ]}
    />
  );
}
