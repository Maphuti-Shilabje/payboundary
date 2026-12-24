import { Suspense } from "react";
import { TracesWorkbench } from "@/components/TracesWorkbench";

export default function TracesPage() {
  return (
    <Suspense
      fallback={
        <div className="page">
          <div className="empty">Loading assurance dashboard…</div>
        </div>
      }
    >
      <TracesWorkbench />
    </Suspense>
  );
}
