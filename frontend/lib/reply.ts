import type { OtherGroup } from "@/components/ChatPanel";

/** 돗치의 답을 화면 모양에 맞게 나눈다. 답의 모양은 agent.py의 [답변 모양]과 같게 둔다. */

export type Pick = { number: number; reasons: string[] };

export type Decision = {
  kind: "추천" | "선택";
  intro: string; // 가게 앞에 나온 말
  main: Pick;
  others: Pick[];
  outro: string; // 맨 끝의 질문
};

export type QuickReply = {
  group?: OtherGroup["group"]; // 아직 안 본 그룹을 보는 버튼
  label: string;
  text: string; // 대신 보낼 말
  newChat?: boolean; // 새 채팅을 열어서 보낸다. text가 비어 있으면 열기만 한다
};

/** 가게를 정한 뒤에 보여준다. */
export const OTHER_PLACE: QuickReply = {
  label: "새 채팅에서 다른 곳 찾기",
  text: "",
  newChat: true,
};

/** 인기와 숨은 중 하나만 봤을 때 다른 쪽을 보여준다. */
export const otherGroupReply = (other: OtherGroup): QuickReply => ({
  label: `${other.label} ${other.count}곳도 보기`,
  text: `${other.label}도 볼래요`,
  group: other.group,
});

const lines = (text: string) =>
  text.split("\n").map((line) => line.trim()).filter(Boolean);

/** 추천이나 선택이 담긴 답이면 나눠서 돌려준다. 모양이 다르면 null이고, 그때는 글 그대로 보여준다. */
export function readDecision(text: string): Decision | null {
  const intro: string[] = [];
  const outro: string[] = [];
  const picks: (Pick & { title: string })[] = [];

  for (const line of lines(text)) {
    const title = line.match(/^(추천|선택|다른 후보):.*\((\d+)\)$/);
    if (title) {
      picks.push({ title: title[1], number: Number(title[2]), reasons: [] });
    } else if (picks.length === 0) {
      intro.push(line);
    } else if (line.startsWith("- ") && outro.length === 0) {
      picks[picks.length - 1].reasons.push(line.slice(2));
    } else {
      outro.push(line);
    }
  }

  const [main, ...others] = picks;
  if (!main || main.title === "다른 후보") return null;
  if (others.some((pick) => pick.title !== "다른 후보")) return null;
  return {
    kind: main.title as Decision["kind"],
    intro: intro.join("\n"),
    main,
    others,
    outro: outro.join("\n"),
  };
}

/** 마지막 질문에 눌러서 답할 수 있는 말을 고른다. 없으면 빈 목록이다. */
export function quickReplies(text: string): QuickReply[] {
  const all = lines(text);
  if (!all.at(-1)?.includes("?")) return [];

  const decision = readDecision(text);
  if (decision?.kind === "추천") {
    return [
      { label: "이 가게로 할게요", text: `${decision.main.number}번으로 할게요` },
      { label: "다른 곳 보기", text: "다른 곳도 보여주세요" },
    ];
  }
  // 가게가 없어서 "반경을 600m로 넓힐까요, 아니면 다른 음식을 찾을까요?"라고 묻는 질문
  const last = all[all.length - 1];
  if (/반경/.test(last) && /넓/.test(last)) {
    const next = last.match(/([\d,.]+\s?k?m)\s?(?:로|까지)/)?.[1];
    return [
      {
        label: next ? `${next}로 넓히기` : "반경 넓히기",
        text: next ? `반경을 ${next}로 넓혀서 찾아 주세요` : "반경을 넓혀서 찾아 주세요",
      },
      { label: "다른 음식 찾기", text: "다른 음식을 찾고 싶어요" },
    ];
  }
  // agent.py의 ASK_CAFE
  if (/카페.*찾아볼까요\?$/.test(last)) {
    return [
      { label: "여기서 이어서 찾기", text: "네, 찾아 주세요" },
      {
        label: "새 채팅에서 찾기",
        // 새 채팅의 AI는 앞 대화를 모르므로 무엇을 찾는지까지 쓴다
        text: "근처 카페나 디저트 가게 찾아 주세요",
        newChat: true,
      },
      { label: "괜찮아요", text: "아니요, 괜찮아요" },
    ];
  }
  // 그 밖에 예, 아니요로 답하는 질문
  if (/찾아볼까요\?$/.test(text.trim())) {
    return [
      { label: "네, 찾아 주세요", text: "네, 찾아 주세요" },
      { label: "괜찮아요", text: "아니요, 괜찮아요" },
    ];
  }

  // "(1) 담백한 국물"이 나란히 있는 비교 질문. 번호를 보내면 가게를 고른 것이 되므로
  // 취향만 보낸다
  const points = all.flatMap((line) => line.match(/^\(\d+\)\s*(.+)$/)?.[1] ?? []);
  if (points.length < 2) return [];
  return [
    ...points.map((point) => ({ label: point, text: point })),
    { label: "골라 주세요", text: "다 좋아요. 하나 골라 주세요" },
  ];
}
