"use client";

import { ArrowUpRight, Bookmark, Globe } from "lucide-react";
import { useEffect, useState } from "react";
import { safeHttpUrl } from "@/lib/api";
import { getJobPlatforms } from "@/lib/jobFilters";
import { ApplicationStatus, JobSummary } from "@/types/job";

interface JobCardProps {
  job: JobSummary;
  selectedDepartment?: string;
  savedStatus?: ApplicationStatus;
  onOpenDetail: (job: JobSummary) => void;
  onToggleSave: (job: JobSummary) => void;
}

function getInitials(name: string): string {
  const parts = String(name || "?").trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0] ?? ""}${parts[1][0] ?? ""}`.toLocaleUpperCase("tr-TR");
  }
  return String(parts[0] ?? "?").slice(0, 2).toLocaleUpperCase("tr-TR");
}

function daysRemaining(deadline: string | null): number | null {
  if (!deadline || deadline === "Bilinmiyor") return null;
  const match = deadline.match(/^(\d{2})\.(\d{2})\.(\d{4})$/);
  if (!match) return null;
  const target = new Date(Number(match[3]), Number(match[2]) - 1, Number(match[1]));
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Math.ceil((target.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
}

const STATUS_LABELS: Record<ApplicationStatus, string> = {
  saved: "Kaydedildi",
  applied: "Başvuruldu",
  interview: "Mülakat",
};

export function JobCard({
  job,
  selectedDepartment,
  savedStatus,
  onOpenDetail,
  onToggleSave,
}: JobCardProps) {
  const [logoBroken, setLogoBroken] = useState(false);
  const logoUrl = safeHttpUrl(job.company_logo_url);
  const applyHref = safeHttpUrl(job.job_url);
  const platforms = getJobPlatforms(job);

  useEffect(() => {
    setLogoBroken(false);
  }, [logoUrl]);
  const facts = [job.location, job.work_model, job.job_type].filter(
    (v) => Boolean(v) && v !== "Bilinmiyor"
  );
  const remaining = job.is_active ? daysRemaining(job.application_deadline) : null;
  const isUrgent = remaining !== null && remaining >= 0 && remaining <= 3;
  const departmentLabel = job.department_category
    ? selectedDepartment && job.department_category !== selectedDepartment
      ? job.department_category === "Genel / Çok Disiplinli"
        ? `${selectedDepartment} · Çok Disiplinli`
        : `${job.department_category} (+${selectedDepartment})`
      : job.department_category
    : null;

  return (
    <article
      className="job-card"
      style={!job.is_active ? { opacity: 0.85 } : undefined}
    >
      <div className="job-card__head">
        <div className="job-card__brand">
          <div className="job-logo">
            {logoUrl !== "#" && !logoBroken ? (
              <img
                src={logoUrl}
                alt={`${job.company_name} logosu`}
                loading="lazy"
                onError={() => setLogoBroken(true)}
              />
            ) : (
              <span className="job-logo__initials" aria-hidden="true">
                {getInitials(job.company_name)}
              </span>
            )}
          </div>

          <div style={{ minWidth: 0, flex: 1 }}>
            <p className="job-card__company">{job.company_name}</p>
            <h2
              className="job-card__title"
              onClick={() => onOpenDetail(job)}
            >
              {job.title}
            </h2>
          </div>
        </div>

        <button
          type="button"
          className="icon-btn"
          style={{
            width: 36,
            height: 36,
            borderColor: savedStatus ? "var(--accent)" : undefined,
            background: savedStatus ? "var(--accent-soft)" : undefined,
            color: savedStatus ? "var(--accent)" : undefined,
            flexShrink: 0,
          }}
          aria-label={savedStatus ? "Kaydedilenlerden çıkar" : "İlanı kaydet"}
          title={savedStatus ? "Kaydedilenlerden çıkar" : "İlanı kaydet"}
          onClick={() => onToggleSave(job)}
        >
          <Bookmark size={16} fill={savedStatus ? "currentColor" : "none"} />
        </button>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
        {!job.is_active && <span className="badge badge--danger">Süresi Doldu</span>}
        {departmentLabel && <span className="badge badge--accent">{departmentLabel}</span>}
        {savedStatus && (
          <span className="badge badge--success">{STATUS_LABELS[savedStatus]}</span>
        )}
      </div>

      {facts.length > 0 && (
        <p className="muted" style={{ fontSize: 12.5, fontWeight: 500 }}>
          {facts.join(" · ")}
        </p>
      )}

      <p className="job-card__summary">
        {job.short_summary && job.short_summary !== "Bilinmiyor"
          ? job.short_summary
          : "İlanın tam açıklamasını görmek için Detaylar butonuna tıklayın."}
      </p>

      {platforms.length > 0 && (
        <div className="job-card__source-row">
          <Globe size={12} aria-hidden="true" />
          <span>Kaynak:</span>
          <span className="job-card__source-name">{platforms.join(" + ")}</span>
        </div>
      )}

      <div className="job-card__footer">
        <span
          className={`job-card__deadline mono ${
            isUrgent ? "job-card__deadline--urgent" : "muted"
          }`}
        >
          Son: {job.application_deadline || "Bilinmiyor"}
        </span>

        <div className="job-card__actions">
          <button
            type="button"
            className="btn btn-secondary"
            style={{ minHeight: 34, padding: "0 12px", fontSize: 13 }}
            onClick={() => onOpenDetail(job)}
          >
            Detaylar
          </button>
          <a
            href={applyHref}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-primary"
            style={{ minHeight: 34, padding: "0 12px", fontSize: 13 }}
          >
            <span>Başvur</span>
            <ArrowUpRight size={14} />
          </a>
        </div>
      </div>
    </article>
  );
}
