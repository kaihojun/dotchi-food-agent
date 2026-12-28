import type { QuickReply } from "@/lib/reply";

type Props = {
  label: string;
  replies: QuickReply[];
  onReply: (reply: QuickReply) => void;
};

/** 누르면 그 말을 대신 보내거나 새 채팅을 여는 버튼들 */
export default function QuickReplies({ label, replies, onReply }: Props) {
  if (replies.length === 0) return null;
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {replies.map((reply) => (
        <button
          key={reply.label}
          onClick={() => onReply(reply)}
          className="min-h-10 rounded-full border border-shu px-4 py-1.5 text-left text-sm font-bold text-shu-dark hover:bg-shu-soft"
        >
          {reply.label}
        </button>
      ))}
    </div>
  );
}
