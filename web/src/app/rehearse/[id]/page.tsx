import { Suspense } from "react";
import { Room } from "@/features/room/room";

async function Resolved({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Room lessonId={id} />;
}

export default function RehearsePage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<div className="board min-h-dvh" />}>
      <Resolved params={params} />
    </Suspense>
  );
}
