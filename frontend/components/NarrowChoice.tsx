import type { Choice, NarrowChoices } from "@/components/ChatPanel";

type Props = {
  choices: NarrowChoices;
  onChoose: (text: string, choice?: Choice) => void;
};

/** "그 밖의 가게"처럼 이미 가게로 끝나면 "가게"를 두 번 붙이지 않는다. */
const askMore = (label: string) =>
  label.endsWith("가게") ? `${label}도 볼래요` : `${label} 가게도 볼래요`;

/** 가게가 많을 때 특징으로 좁히는 버튼. 카드를 본 뒤에는 아직 안 본 선택지를 보여준다. */
export default function NarrowChoice({ choices, onChoose }: Props) {
  const { options, more } = choices;
  return (
    <div
      role="group"
      aria-label={more ? "다른 선택지" : "끌리는 특징"}
      className="flex flex-col gap-2 text-sm"
    >
      {options.map(({ id, label, count }) => (
        <button
          key={id}
          onClick={() =>
            onChoose(more ? askMore(label) : label, { option: id })
          }
          className="rounded-xl border border-shu px-4 py-2 text-left font-bold text-shu-dark hover:bg-shu-soft"
        >
          {label} {count}곳{more && " 보기"}
        </button>
      ))}
      <button
        onClick={() =>
          more
            ? onChoose("이 중에서 골라 주세요")
            : onChoose("상관없어요, 골라 주세요", { option: 0 })
        }
        className="rounded-xl border border-line-strong px-4 py-2 text-left font-bold hover:bg-sand"
      >
        {more ? "이 중에서 골라 주세요" : "상관없어요, 골라 주세요"}
      </button>
    </div>
  );
}
