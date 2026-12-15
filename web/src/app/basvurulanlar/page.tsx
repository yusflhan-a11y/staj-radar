import { Suspense } from "react";
import { JobExplorer } from "@/components/app/JobExplorer";

export default function BasvurulanlarPage() {
  return (
    <Suspense
      fallback={
        <div className="wrap" style={{ paddingBlock: 64 }}>
          <p className="muted">Başvurulan ilanlar yükleniyor...</p>
        </div>
      }
    >
      <JobExplorer initialTab="applied" />
    </Suspense>
  );
}
