"use client";

import { ArrowUpRight, Bookmark, CheckCircle2, EyeOff, Globe, StickyNote } from "lucide-react";
import { useEffect, useState } from "react";
import { safeHttpUrl } from "@/lib/api";
import { getJobPlatforms } from "@/lib/jobFilters";
import { ApplicationStatus, isNewJob, JobSummary } from "@/types/job";

interface JobCardProps {
  job: JobSummary;
  selectedDepartment?: string;
  savedStatus?: ApplicationStatus;
  isApplied?: boolean;
  hasNote?: boolean;
  onOpenDetail: (job: JobSummary) => void;
  onToggleSave: (job: JobSummary) => void;
  onToggleApplied?: (job: JobSummary) => void;
  onHide?: (job: JobSummary) => void;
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

const DEPT_BADGE_CLASSES = [
  "badge--accent",
  "badge--violet",
  "badge--teal",
  "badge--amber",
  "badge--coral",
];

function getDepartmentBadgeClass(category: string | null | undefined): string {
  if (!category) return "badge--accent";
  let hash = 0;
  for (let i = 0; i < category.length; i += 1) {
    hash = (hash * 31 + category.charCodeAt(i)) >>> 0;
  }
  return DEPT_BADGE_CLASSES[hash % DEPT_BADGE_CLASSES.length];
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
  isApplied = false,
  hasNote = false,
  onOpenDetail,
  onToggleSave,
  onToggleApplied,
  onHide,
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

  const isSaved = Boolean(savedStatus);
  const deptBadgeClass = getDepartmentBadgeClass(job.department_category);
  const candidateLevel = job.candidate_level?.trim();
  const showCandidateLevel =
    Boolean(candidateLevel) &&
    candidateLevel !== "Bilinmiyor" &&
    candidateLevel !== job.job_type?.trim();

  return (
    <article
      className={`job-card${!job.is_active ? " job-card--expired" : ""}`}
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
            {facts.length > 0 && (
              <p className="muted" style={{ marginTop: 4, fontSize: 12.5, fontWeight: 500 }}>
                {facts.join(" · ")}
              </p>
            )}
          </div>
        </div>

        <div className="job-card__icon-stack">
          <button
            type="button"
            className={`job-card__mini-icon ${isSaved ? "job-card__mini-icon--saved" : ""}`}
            aria-label={isSaved ? "Kaydedilenlerden çıkar" : "İlanı kaydet"}
            data-tooltip={isSaved ? "Kaydedilenlerden çıkar" : "Kaydet"}
            aria-pressed={isSaved}
            onClick={() => onToggleSave(job)}
          >
            <Bookmark size={15} fill={isSaved ? "currentColor" : "none"} />
          </button>

          {onToggleApplied && (
            <button
              type="button"
              className={`job-card__mini-icon ${isApplied ? "job-card__mini-icon--applied" : ""}`}
              aria-label={
                isApplied ? "Başvurulanlardan çıkar" : "Başvuruldu olarak işaretle"
              }
              data-tooltip={
                isApplied ? "Başvurulanlardan çıkar" : "Başvuruldu işaretle"
              }
              aria-pressed={isApplied}
              onClick={() => onToggleApplied(job)}
            >
              <CheckCircle2 size={15} />
            </button>
          )}

          {onHide && (
            <button
              type="button"
              className="job-card__mini-icon job-card__mini-icon--hide"
              aria-label="İlanı gizle"
              data-tooltip="İlgilenmiyorum (Gizle)"
              onClick={() => onHide(job)}
            >
              <EyeOff size={15} />
            </button>
          )}
        </div>
      </div>

      <div className="job-card__badges">
        {isNewJob(job) && <span className="badge badge--new">Yeni</span>}
        {!job.is_active && <span className="badge badge--danger">Süresi Doldu</span>}
        {departmentLabel && <span className={`badge ${deptBadgeClass}`}>{departmentLabel}</span>}
        {showCandidateLevel && (
          <span
            className="badge"
            style={{
              background: "var(--surface-alt)",
              color: "var(--muted)",
              border: "1px solid var(--line)",
            }}
          >
            {candidateLevel}
          </span>
        )}
        {(isApplied || savedStatus === "applied" || savedStatus === "interview") && (
          <span className="badge badge--success">
            {savedStatus === "interview" ? STATUS_LABELS.interview : STATUS_LABELS.applied}
          </span>
        )}
        {savedStatus === "saved" && !isApplied && (
          <span className="badge badge--accent">{STATUS_LABELS.saved}</span>
        )}
        {hasNote && (
          <span className="badge badge--note">
            <StickyNote size={11} aria-hidden="true" style={{ marginRight: 4 }} />
            Notlu
          </span>
        )}
      </div>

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
