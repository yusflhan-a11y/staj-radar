import { Suspense } from "react";
import { JobExplorer } from "@/components/app/JobExplorer";

export default function IlanlarPage() {
  return (
    <Suspense
      fallback={
        <div className="wrap" style={{ paddingBlock: 64 }}>
          <p className="muted">Staj Radar uygulaması yükleniyor...</p>
        </div>
      }
    >
      <JobExplorer />
    </Suspense>
  );
}
