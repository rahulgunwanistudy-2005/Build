import { Suspense } from "react";
import { PackView } from "@/components/pack-view";

async function Resolved({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <PackView id={id} />;
}

export default function LessonPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<div className="notebook min-h-dvh" />}>
      <Resolved params={params} />
    </Suspense>
  );
}
