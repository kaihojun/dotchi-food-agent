import {
  useEffectEvent,
  useId,
  useLayoutEffect,
  useRef,
  type ReactNode,
} from "react";

type Props = {
  title: ReactNode;
  closeOnOutside?: boolean; // 바깥을 눌러도 닫을지
  onClose: () => void;
  children: ReactNode;
};

/** 화면 가운데에 뜨는 팝업. 열려 있는 동안 뒤 화면은 누를 수 없고, Esc로 닫힌다. */
export default function Popup({
  title,
  closeOnOutside = false,
  onClose,
  children,
}: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const pressedOutside = useRef(false);
  const titleId = useId();
  const reportClose = useEffectEvent(onClose);

  // 화면에서 빠지기 전에 닫아야 브라우저가 팝업을 연 버튼으로 포커스를 돌려준다
  useLayoutEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    // 닫힘 알림은 조금 늦게 온다. 그사이 다시 열렸으면(개발 모드의 React) 무시한다
    const handleClose = () => {
      if (!dialog.open) reportClose();
    };
    dialog.addEventListener("close", handleClose);
    dialog.showModal();
    return () => {
      dialog.removeEventListener("close", handleClose);
      dialog.close();
    };
  }, []);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      // 메모를 끌어서 고르다 바깥에서 손을 떼도 닫히지 않게, 누른 곳도 바깥인지 본다
      onPointerDown={(event) => {
        pressedOutside.current = event.target === event.currentTarget;
      }}
      onClick={(event) => {
        if (
          closeOnOutside &&
          pressedOutside.current &&
          event.target === event.currentTarget
        ) {
          onClose();
        }
      }}
      className="m-auto max-h-[calc(100dvh-2rem)] w-[min(26rem,calc(100%-2rem))] overflow-y-auto overscroll-contain rounded-2xl bg-paper text-sm text-ink shadow-xl backdrop:bg-ink/50"
    >
      <div className="p-5">
        <div className="mb-4 flex items-start gap-3">
          <h2 id={titleId} className="min-w-0 flex-1 text-lg font-bold leading-7">
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="닫기"
            className="h-9 w-9 shrink-0 rounded-lg bg-sand hover:bg-line"
          >
            ✕
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
