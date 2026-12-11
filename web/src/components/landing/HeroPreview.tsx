"use client";

import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { SAMPLE_JOBS } from "@/lib/sampleData";

const PREVIEW_DEPTS = [
  "Tümü",
  "Bilgisayar & Yazılım",
  "Endüstri & Operasyon",
  "Finans & Ekonomi & İşletme",
  "Elektrik & Elektronik",
];

function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0] ?? "")
    .join("")
    .toLocaleUpperCase("tr-TR");
}

export function HeroPreview() {
  const [selectedDept, setSelectedDept] = useState<string>("Tümü");

  const visibleJobs = useMemo(() => {
    const active = SAMPLE_JOBS.filter((j) => j.is_active);
    if (selectedDept === "Tümü") return active.slice(0, 4);
    return active.filter((j) => j.department_category === selectedDept).slice(0, 4);
  }, [selectedDept]);

  return (
    <div className="preview-window" role="region" aria-label="Canlı ilan listesi önizlemesi">
      <div className="preview-window__bar">
        <div className="preview-dots" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
        <span className="preview-window__url">staj-radar / aktif-ilanlar</span>
        <Link
          href="/ilanlar"
          className="mono"
          style={{ fontSize: 12, color: "var(--accent)", display: "inline-flex", alignItems: "center", gap: 4 }}
        >
          Tam ekran <ArrowUpRight size={13} />
        </Link>
      </div>

      <div className="preview-window__body">
        <div className="preview-pills" role="group" aria-label="Önizleme bölüm seçimi">
          {PREVIEW_DEPTS.map((dept) => (
            <button
              key={dept}
              type="button"
              onClick={() => setSelectedDept(dept)}
              className={`preview-pill ${selectedDept === dept ? "preview-pill--active" : ""}`}
            >
              {dept}
            </button>
          ))}
        </div>

        <div className="preview-list">
          {visibleJobs.map((job) => (
            <Link
              key={job.id}
              href={`/ilanlar?department=${encodeURIComponent(job.department_category || "")}`}
              className="preview-row"
            >
              <div className="preview-row__left">
                <div className="mini-avatar" aria-hidden="true">
                  {initials(job.company_name)}
                </div>
                <div style={{ minWidth: 0 }}>
                  <p className="preview-row__title">{job.title}</p>
                  <p className="preview-row__meta">
                    {job.company_name} · {job.location} · {job.work_model}
                  </p>
                </div>
              </div>
              <span className="preview-badge">Son {job.application_deadline}</span>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
