import GoogleMapsName from "@/components/GoogleMapsName";

const LINKS = [
  { label: "이용약관", url: "https://maps.google.com/help/terms_maps/" },
  { label: "개인정보처리방침", url: "https://policies.google.com/privacy" },
];

/** 구글 약관에서 요구하는 안내. 무엇을 어디로 보내는지는 첫 말을 보내기 전까지 함께 보여준다. */
export default function ServiceNotice({ started }: { started: boolean }) {
  return (
    <footer className="bg-paper px-4 pb-2 text-xs leading-5 text-muted">
      {!started && (
        <p>입력한 내용과 고른 위치는 Google과 Claude(AI)에 전달돼요.</p>
      )}
      <p>
        <GoogleMapsName /> 사용
        {LINKS.map((link) => (
          <span key={link.label}>
            {" · "}
            <a
              href={link.url}
              target="_blank"
              rel="noreferrer"
              aria-label={`Google ${link.label}`}
              className="whitespace-nowrap underline underline-offset-2 hover:text-ink"
            >
              {link.label}
            </a>
          </span>
        ))}
      </p>
    </footer>
  );
}
