"use client";

import { ArrowUpRight, MapPin, Briefcase, Clock } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { SAMPLE_JOBS } from "@/lib/sampleData";

const SHOWCASE_DEPTS = [
  "Tümü",
  "Bilgisayar & Yazılım",
  "Finans & Ekonomi & İşletme",
  "Endüstri & Operasyon",
  "Pazarlama & Satış",
  "Genel / Çok Disiplinli",
];

export function AppShowcase() {
  const activeJobs = useMemo(() => SAMPLE_JOBS.filter((j) => j.is_active), []);
  const [deptFilter, setDeptFilter] = useState("Tümü");
  const [selectedId, setSelectedId] = useState<number>(activeJobs[0]?.id ?? 101);

  const filteredList = useMemo(() => {
    if (deptFilter === "Tümü") return activeJobs.slice(0, 6);
    return activeJobs.filter((j) => j.department_category === deptFilter);
  }, [activeJobs, deptFilter]);

  const activeJob = useMemo(() => {
    return (
      filteredList.find((j) => j.id === selectedId) ??
      filteredList[0] ??
      activeJobs[0]
    );
  }, [filteredList, selectedId, activeJobs]);

  return (
    <div className="app-showcase" role="region" aria-label="Staj Radar uygulama penceresi">
      <aside className="app-showcase__side" aria-label="Bölüm listesi">
        <span className="app-showcase__side-label">Bölümler</span>
        {SHOWCASE_DEPTS.map((dept) => {
          const isSelected = deptFilter === dept;
          return (
            <button
              key={dept}
              type="button"
              onClick={() => {
                setDeptFilter(dept);
                const first =
                  dept === "Tümü"
                    ? activeJobs[0]
                    : activeJobs.find((j) => j.department_category === dept);
                if (first) setSelectedId(first.id);
              }}
              className={`app-showcase__nav-btn ${
                isSelected ? "app-showcase__nav-btn--active" : ""
              }`}
            >
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {dept}
              </span>
            </button>
          );
        })}
      </aside>

      <div className="app-showcase__list" role="listbox" aria-label="İlan satırları">
        {filteredList.map((job) => {
          const isSelected = activeJob?.id === job.id;
          return (
            <button
              key={job.id}
              type="button"
              role="option"
              aria-selected={isSelected}
              onClick={() => setSelectedId(job.id)}
              className={`showcase-item ${isSelected ? "showcase-item--active" : ""}`}
            >
              <div className="showcase-item__top">
                <span>{job.company_name}</span>
                <span className="mono">{job.application_deadline}</span>
              </div>
              <span className="showcase-item__title">{job.title}</span>
              <span style={{ fontSize: 12.5, color: "var(--muted)" }}>
                {job.location} · {job.work_model}
              </span>
            </button>
          );
        })}
      </div>

      {activeJob && (
        <div className="app-showcase__detail">
          <div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
              <span className="badge badge--accent">{activeJob.department_category}</span>
              <span className="mono muted" style={{ fontSize: 12 }}>
                Kaynak: {activeJob.source_platform}
              </span>
            </div>

            <h3
              style={{
                marginTop: 14,
                fontFamily: "var(--font-display)",
                fontSize: 22,
                fontWeight: 500,
                lineHeight: 1.25,
              }}
            >
              {activeJob.title}
            </h3>
            <p className="muted" style={{ marginTop: 4, fontSize: 14.5, fontWeight: 500 }}>
              {activeJob.company_name}
            </p>

            <div className="showcase-meta-grid">
              <div className="showcase-meta-box">
                <span>Şehir</span>
                <strong style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <MapPin size={13} /> {activeJob.location}
                </strong>
              </div>
              <div className="showcase-meta-box">
                <span>Çalışma Şekli</span>
                <strong style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <Briefcase size={13} /> {activeJob.work_model}
                </strong>
              </div>
              <div className="showcase-meta-box">
                <span>İlan Türü</span>
                <strong>{activeJob.job_type}</strong>
              </div>
              <div className="showcase-meta-box">
                <span>Son Başvuru</span>
                <strong className="mono" style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <Clock size={13} /> {activeJob.application_deadline}
                </strong>
              </div>
            </div>

            <p style={{ marginTop: 16, fontSize: 14.5, color: "var(--muted)", lineHeight: 1.6 }}>
              {activeJob.full_description?.split("\n")[0] || activeJob.short_summary}
            </p>
          </div>

          <div
            style={{
              paddingTop: 16,
              borderTop: "1px solid var(--line)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
              flexWrap: "wrap",
            }}
          >
            <span className="muted" style={{ fontSize: 13 }}>
              Kaynak departman: {activeJob.source_department || "Belirtilmemiş"}
            </span>
            <Link href="/ilanlar" className="btn btn-primary">
              <span>Canlı ilanda incele</span>
              <ArrowUpRight size={16} />
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
