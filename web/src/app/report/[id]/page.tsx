import { Suspense } from "react";
import { ReportView } from "@/features/report/report-view";

async function Resolved({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ReportView id={id} />;
}

export default function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<div className="notebook min-h-dvh" />}>
      <Resolved params={params} />
    </Suspense>
  );
}
