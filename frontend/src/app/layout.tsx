import type { Metadata, Viewport } from "next";
import { Inter, Lora } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin", "vietnamese"],
  variable: "--font-inter",
  display: "swap",
});
const lora = Lora({
  subsets: ["latin", "vietnamese"],
  weight: ["600"],
  variable: "--font-lora",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Luật Lao động — Trợ lý tra cứu",
  description:
    "Hỏi đáp Bộ luật Lao động Việt Nam (VBHN 18/VBHN-VPQH), trả lời có trích dẫn Điều, Khoản.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#F6F5F1",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi" className={`${inter.variable} ${lora.variable}`}>
      <body className="font-sans">{children}</body>
    </html>
  );
}
