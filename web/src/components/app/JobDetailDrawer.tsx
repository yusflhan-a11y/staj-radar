"use client";

import { ArrowUpRight, Bookmark, Check, CheckCircle2, Copy, X } from "lucide-react";
import { useEffect, useState } from "react";
import { safeHttpUrl } from "@/lib/api";
import { ApplicationStatus, JobDetail, JobSummary } from "@/types/job";

interface JobDetailDrawerProps {
  job: JobSummary | null;
  detail: JobDetail | null;
  loading: boolean;
  error: string | null;
  savedStatus?: ApplicationStatus;
  isApplied?: boolean;
  onClose: () => void;
  onToggleSave: (job: JobSummary) => void;
  onToggleApplied?: (job: JobSummary) => void;
  onChangeStatus: (job: JobSummary, status: ApplicationStatus) => void;
}

const STATUS_OPTIONS: { value: ApplicationStatus; label: string }[] = [
  { value: "saved", label: "Kaydedildi" },
  { value: "applied", label: "Başvuruldu" },
  { value: "interview", label: "Mülakat" },
];

export function JobDetailDrawer({
  job,
  detail,
  loading,
  error,
  savedStatus,
  isApplied = false,
  onClose,
  onToggleSave,
  onToggleApplied,
  onChangeStatus,
}: JobDetailDrawerProps) {
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!job) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = "";
    };
  }, [job, onClose]);

  if (!job) return null;

  const activeData = detail || job;
  const applyHref = safeHttpUrl(activeData.job_url);
  const validAlternates = (activeData.alternate_sources ?? [])
    .map((alt) => ({
      platform: alt.platform,
      href: safeHttpUrl(alt.url),
    }))
    .filter((alt) => alt.href !== "#");

  const handleCopy = async () => {
    if (applyHref === "#") return;
    try {
      await navigator.clipboard.writeText(applyHref);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard unavailable
    }
  };

  return (
    <div
      className="drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="drawer-job-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="drawer-panel">
        <div className="drawer-head">
          <div style={{ minWidth: 0 }}>
            <p className="muted" style={{ fontSize: 13.5, fontWeight: 500 }}>
              {activeData.company_name}
            </p>
            <h2
              id="drawer-job-title"
              style={{
                marginTop: 4,
                fontFamily: "var(--font-display)",
                fontSize: 22,
                fontWeight: 500,
                lineHeight: 1.25,
              }}
            >
              {activeData.title}
            </h2>
          </div>

          <button
            type="button"
            className="icon-btn drawer-head__close"
            onClick={onClose}
            aria-label="Detay penceresini kapat"
          >
            <X size={18} />
          </button>
        </div>

        <div className="drawer-body">
          {/* Application Tracking Bar */}
          <div
            style={{
              padding: 14,
              borderRadius: "var(--r-md)",
              background: "var(--surface-alt)",
              border: "1px solid var(--line)",
              display: "flex",
              flexDirection: "column",
              gap: 10,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
              <span className="filter-label">Başvuru Takibi</span>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ minHeight: 32, padding: "0 10px", fontSize: 12.5 }}
                  onClick={() => onToggleSave(activeData)}
                >
                  <Bookmark size={14} fill={savedStatus ? "currentColor" : "none"} />
                  <span>{savedStatus ? "Kayıttan çıkar" : "Kaydet"}</span>
                </button>
                {onToggleApplied && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{
                      minHeight: 32,
                      padding: "0 10px",
                      fontSize: 12.5,
                      borderColor: isApplied ? "var(--success-border)" : undefined,
                      background: isApplied ? "var(--success-bg)" : undefined,
                      color: isApplied ? "var(--success-ink)" : undefined,
                    }}
                    onClick={() => onToggleApplied(activeData)}
                  >
                    <CheckCircle2 size={14} />
                    <span>{isApplied ? "Başvuruldu" : "Başvurdum"}</span>
                  </button>
                )}
              </div>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {STATUS_OPTIONS.map((opt) => {
                const isSelected = savedStatus === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => onChangeStatus(activeData, opt.value)}
                    className={`preview-pill ${isSelected ? "preview-pill--active" : ""}`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Metadata Grid */}
          <div className="showcase-meta-grid" style={{ marginTop: 0 }}>
            <div className="showcase-meta-box">
              <span>Bölüm Kategorisi</span>
              <strong>{activeData.department_category || "Bilinmiyor"}</strong>
            </div>
            <div className="showcase-meta-box">
              <span>Kaynak Departman</span>
              <strong>{detail?.source_department || "Bilinmiyor"}</strong>
            </div>
            <div className="showcase-meta-box">
              <span>Şehir / Lokasyon</span>
              <strong>{activeData.location || "Bilinmiyor"}</strong>
            </div>
            <div className="showcase-meta-box">
              <span>Çalışma Şekli</span>
              <strong>{activeData.work_model || "Bilinmiyor"}</strong>
            </div>
            <div className="showcase-meta-box">
              <span>İlan Türü</span>
              <strong>{activeData.job_type || "Bilinmiyor"}</strong>
            </div>
            <div className="showcase-meta-box">
              <span>Son Başvuru</span>
              <strong className="mono">{activeData.application_deadline || "Bilinmiyor"}</strong>
            </div>
            <div className="showcase-meta-box">
              <span>Yayınlanma Tarihi</span>
              <strong className="mono">{activeData.published_at || "Bilinmiyor"}</strong>
            </div>
            <div className="showcase-meta-box">
              <span>Durum</span>
              <strong>{activeData.is_active ? "Aktif (Açık)" : "Süresi Doldu"}</strong>
            </div>
          </div>

          {/* Full Description */}
          <div>
            <h3
              style={{
                fontFamily: "var(--font-display)",
                fontSize: 17,
                fontWeight: 500,
                marginBottom: 10,
              }}
            >
              İlan Açıklaması
            </h3>
            {loading ? (
              <p className="muted">Tam ilan metni yükleniyor...</p>
            ) : error ? (
              <p style={{ color: "var(--danger-ink)", fontSize: 14 }}>{error}</p>
            ) : (
              <div
                style={{
                  fontSize: 14.5,
                  lineHeight: 1.65,
                  color: "var(--ink)",
                  whiteSpace: "pre-line",
                }}
              >
                {detail?.full_description && detail.full_description !== "Bilinmiyor"
                  ? detail.full_description
                  : activeData.short_summary || "İlan açıklaması bulunamadı."}
              </div>
            )}
          </div>

          {validAlternates.length > 0 && (
            <div>
              <h3
                style={{
                  fontFamily: "var(--font-display)",
                  fontSize: 15,
                  fontWeight: 500,
                  marginBottom: 8,
                }}
              >
                Alternatif Platform Kaynakları
              </h3>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {validAlternates.map((alt) => (
                  <a
                    key={`${alt.platform}-${alt.href}`}
                    href={alt.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-secondary"
                    style={{ minHeight: 34, padding: "0 12px", fontSize: 13 }}
                  >
                    <span>{alt.platform} üzerinde aç</span>
                    <ArrowUpRight size={14} />
                  </a>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="drawer-foot">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span className="muted" style={{ fontSize: 13 }}>
              Kaynak: {activeData.source_platform}
            </span>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ minHeight: 36, padding: "0 12px", fontSize: 13 }}
              onClick={handleCopy}
            >
              {copied ? <Check size={14} /> : <Copy size={14} />}
              <span>{copied ? "Kopyalandı" : "Linki kopyala"}</span>
            </button>
          </div>

          <a
            href={applyHref}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-coral"
          >
            <span>Orijinal İlanda Başvur</span>
            <ArrowUpRight size={16} />
          </a>
        </div>
      </div>
    </div>
  );
}
