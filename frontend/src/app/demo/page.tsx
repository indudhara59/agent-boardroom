import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ReplayRoom } from "@/components/replay-room";
import { recording } from "@/demo";

export const metadata: Metadata = {
  title: "Recorded meeting | Agent Boardroom",
};

export default function DemoPage() {
  if (!recording) notFound();
  return <ReplayRoom recording={recording} />;
}
