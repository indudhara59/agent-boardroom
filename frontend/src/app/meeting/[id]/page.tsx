import type { Metadata } from "next";
import { MeetingRoom } from "@/components/meeting-room";

export const metadata: Metadata = { title: "Meeting | Agent Boardroom" };

export default async function MeetingPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <MeetingRoom meetingId={id} />;
}
