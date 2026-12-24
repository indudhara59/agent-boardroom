import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Agent Boardroom",
  description: "A voice meeting room where you lead a team of six AI agents.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="antialiased">
      <body className="min-h-dvh">{children}</body>
    </html>
  );
}
