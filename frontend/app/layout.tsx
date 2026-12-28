import type { Metadata } from "next";
import { Hahmlet, Noto_Sans_KR } from "next/font/google";
import "./globals.css";

// 한글은 글자 묶음별로 필요할 때 받으므로 subsets에는 라틴만 적는다
const body = Noto_Sans_KR({
  variable: "--font-body",
  subsets: ["latin"],
});

const title = Hahmlet({
  variable: "--font-title",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Dotchi | 일본 맛집 비교",
  description: "지도에서 위치를 고르면 AI가 근처 맛집을 비교해 추천합니다.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="ko"
      className={`${body.variable} ${title.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
