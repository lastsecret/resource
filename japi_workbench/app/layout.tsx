import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "JAPI Workbench",
  description: "Java API 測例重播與 A/B 回應比對",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="zh-Hant"><body>{children}</body></html>;
}
