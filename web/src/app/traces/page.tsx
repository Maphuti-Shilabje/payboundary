import { Suspense } from "react";
import { TracesWorkbench } from "@/components/TracesWorkbench";

export default function TracesPage() {
  return (
    <Suspense fallback={<div className="empty-state">Loading trace dashboard…</div>}>
      <TracesWorkbench />
    </Suspense>
  );
}
