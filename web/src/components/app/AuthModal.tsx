"use client";

import { AlertCircle, CheckCircle2, LogOut, RefreshCw, User, X } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import {
  GRADE_LEVEL_OPTIONS,
  isValidTurkishPhone,
  loginAccount,
  registerAccount,
  type AuthResponse,
  type AuthUser,
} from "@/lib/auth";

export type SyncStatus = "idle" | "syncing" | "synced" | "error";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  user: AuthUser | null;
  syncStatus: SyncStatus;
  syncError: string | null;
  lastSyncedAt: string | null;
  onAuthSuccess: (auth: AuthResponse) => Promise<void>;
  onSyncNow: () => Promise<void>;
  onLogout: () => Promise<void>;
}

type AuthMode = "login" | "register";

function formatSyncTime(iso: string | null): string | null {
  if (!iso) return null;
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return null;
  try {
    return parsed.toLocaleTimeString("tr-TR", {
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return null;
  }
}

export function AuthModal({
  open,
  onClose,
  user,
  syncStatus,
  syncError,
  lastSyncedAt,
  onAuthSuccess,
  onSyncNow,
  onLogout,
}: AuthModalProps) {
  const [mode, setMode] = useState<AuthMode>("login");
  const [displayName, setDisplayName] = useState<string>("");
  const [phone, setPhone] = useState<string>("");
  const [email, setEmail] = useState<string>("");
  const [university, setUniversity] = useState<string>("");
  const [department, setDepartment] = useState<string>("");
  const [gradeLevel, setGradeLevel] = useState<string>("");
  const [city, setCity] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [loggingOut, setLoggingOut] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const resetRegisterDrafts = () => {
    setDisplayName("");
    setPhone("");
    setUniversity("");
    setDepartment("");
    setGradeLevel("");
    setCity("");
    setPassword("");
  };

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) {
      setError(null);
      resetRegisterDrafts();
    }
  }, [open]);

  if (!open) return null;

  const handleModeChange = (nextMode: AuthMode) => {
    setMode(nextMode);
    setError(null);
  };

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);

    const trimmedEmail = email.trim();

    if (mode === "register") {
      const trimmedDisplayName = displayName.trim();
      const trimmedPhone = phone.trim();
      const trimmedUniversity = university.trim();
      const trimmedDepartment = department.trim();
      const trimmedGradeLevel = gradeLevel.trim();
      const trimmedCity = city.trim();

      if (!trimmedDisplayName) {
        setError("Lütfen ad ve soyadınızı girin.");
        return;
      }
      if (!trimmedPhone || !isValidTurkishPhone(trimmedPhone)) {
        setError("Lütfen geçerli bir Türkiye cep telefonu numarası girin (ör. 05XX XXX XX XX).");
        return;
      }
      if (!trimmedEmail) {
        setError("Lütfen e-posta adresinizi girin.");
        return;
      }
      if (!trimmedUniversity) {
        setError("Lütfen üniversitenizi girin.");
        return;
      }
      if (!trimmedDepartment) {
        setError("Lütfen bölümünüzü girin.");
        return;
      }
      if (!trimmedGradeLevel) {
        setError("Lütfen sınıf veya durumunuzu seçin.");
        return;
      }
      if (!trimmedCity) {
        setError("Lütfen şehrinizi girin.");
        return;
      }
      if (password.length < 6) {
        setError("Şifre en az 6 karakter olmalıdır.");
        return;
      }

      setSubmitting(true);
      try {
        const auth = await registerAccount({
          display_name: trimmedDisplayName,
          email: trimmedEmail,
          phone: trimmedPhone,
          university: trimmedUniversity,
          department: trimmedDepartment,
          grade_level: trimmedGradeLevel,
          city: trimmedCity,
          password,
        });
        await onAuthSuccess(auth);
        resetRegisterDrafts();
        setEmail("");
        onClose();
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "İşlem sırasında bir hata oluştu. Lütfen tekrar deneyin."
        );
      } finally {
        setSubmitting(false);
      }
      return;
    }

    if (!trimmedEmail) {
      setError("Lütfen e-posta adresinizi girin.");
      return;
    }
    if (password.length < 6) {
      setError("Şifre en az 6 karakter olmalıdır.");
      return;
    }

    setSubmitting(true);
    try {
      const auth = await loginAccount({
        email: trimmedEmail,
        password,
      });
      await onAuthSuccess(auth);
      resetRegisterDrafts();
      setEmail("");
      onClose();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "İşlem sırasında bir hata oluştu. Lütfen tekrar deneyin."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogoutClick = async () => {
    if (loggingOut) return;
    setLoggingOut(true);
    try {
      await onLogout();
    } finally {
      setLoggingOut(false);
    }
  };

  const syncedTimeLabel = formatSyncTime(lastSyncedAt);

  return (
    <div
      className="drawer-backdrop auth-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="auth-modal">
        <div className="auth-modal__head">
          <h2 id="auth-modal-title" className="auth-modal__title">
            {user ? "Hesabım" : mode === "login" ? "Giriş Yap" : "Kayıt Ol"}
          </h2>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Kapat"
          >
            <X size={18} />
          </button>
        </div>

        {user ? (
          <div className="auth-modal__body">
            <div className="auth-modal__profile">
              <div className="auth-modal__avatar" aria-hidden="true">
                {user.display_name?.trim()
                  ? user.display_name.trim()[0].toUpperCase()
                  : user.email[0]?.toUpperCase() || <User size={18} />}
              </div>
              <div className="auth-modal__profile-info">
                {user.display_name?.trim() && (
                  <p className="auth-modal__name">{user.display_name.trim()}</p>
                )}
                <p className="auth-modal__email muted">{user.email}</p>
              </div>
            </div>

            {(user.phone ||
              user.university ||
              user.department ||
              user.grade_level ||
              user.city) && (
              <dl className="auth-modal__details">
                {user.phone && (
                  <div className="auth-modal__detail-item">
                    <dt className="auth-modal__detail-label">Telefon</dt>
                    <dd className="auth-modal__detail-value mono">{user.phone}</dd>
                  </div>
                )}
                {user.university && (
                  <div className="auth-modal__detail-item">
                    <dt className="auth-modal__detail-label">Üniversite</dt>
                    <dd className="auth-modal__detail-value">{user.university}</dd>
                  </div>
                )}
                {user.department && (
                  <div className="auth-modal__detail-item">
                    <dt className="auth-modal__detail-label">Bölüm</dt>
                    <dd className="auth-modal__detail-value">{user.department}</dd>
                  </div>
                )}
                {user.grade_level && (
                  <div className="auth-modal__detail-item">
                    <dt className="auth-modal__detail-label">Sınıf / Durum</dt>
                    <dd className="auth-modal__detail-value">{user.grade_level}</dd>
                  </div>
                )}
                {user.city && (
                  <div className="auth-modal__detail-item">
                    <dt className="auth-modal__detail-label">Şehir</dt>
                    <dd className="auth-modal__detail-value">{user.city}</dd>
                  </div>
                )}
              </dl>
            )}

            <div
              className={`auth-modal__sync-row ${
                syncStatus === "error"
                  ? "auth-modal__sync-row--error"
                  : syncStatus === "synced"
                  ? "auth-modal__sync-row--synced"
                  : ""
              }`}
              role="status"
              aria-live="polite"
            >
              {syncStatus === "syncing" ? (
                <>
                  <RefreshCw size={16} className="auth-spin" aria-hidden="true" />
                  <span>Eşitleniyor...</span>
                </>
              ) : syncStatus === "error" ? (
                <>
                  <AlertCircle size={16} aria-hidden="true" />
                  <span>{syncError || "Eşitleme sırasında bir hata oluştu."}</span>
                </>
              ) : (
                <>
                  <CheckCircle2 size={16} aria-hidden="true" />
                  <span>
                    Eşitlendi
                    {syncedTimeLabel ? ` · ${syncedTimeLabel}` : ""}
                  </span>
                </>
              )}
            </div>

            <p className="auth-modal__helper muted">
              Kaydettiğin ilanlar, başvuruların, notların ve filtrelerin tüm cihazlarında eşitlenir.
            </p>

            <div className="auth-modal__actions">
              <button
                type="button"
                className="btn btn-secondary"
                disabled={syncStatus === "syncing" || loggingOut}
                onClick={() => void onSyncNow()}
              >
                <RefreshCw
                  size={15}
                  className={syncStatus === "syncing" ? "auth-spin" : undefined}
                />
                <span>Şimdi Eşitle</span>
              </button>
              <button
                type="button"
                className="btn btn-primary"
                disabled={loggingOut}
                onClick={() => void handleLogoutClick()}
              >
                <LogOut size={15} />
                <span>{loggingOut ? "Çıkış yapılıyor..." : "Çıkış Yap"}</span>
              </button>
            </div>
          </div>
        ) : (
          <form className="auth-modal__body" onSubmit={handleSubmit}>
            <div
              className="segmented-tabs auth-modal__tabs"
              role="tablist"
              aria-label="Hesap işlemi"
            >
              <button
                type="button"
                role="tab"
                aria-selected={mode === "login"}
                className={`segmented-tab ${
                  mode === "login" ? "segmented-tab--active" : ""
                }`}
                onClick={() => handleModeChange("login")}
              >
                Giriş Yap
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "register"}
                className={`segmented-tab ${
                  mode === "register" ? "segmented-tab--active" : ""
                }`}
                onClick={() => handleModeChange("register")}
              >
                Kayıt Ol
              </button>
            </div>

            <p className="auth-modal__helper muted">
              Kaydettiğin ilanlar, başvuruların, notların ve filtrelerin tüm cihazlarında eşitlenir.
            </p>

            {mode === "register" ? (
              <div className="auth-modal__grid">
                <div className="filter-field">
                  <label htmlFor="auth-display-name" className="filter-label">
                    Ad Soyad
                  </label>
                  <input
                    id="auth-display-name"
                    type="text"
                    required
                    className="input-control"
                    autoComplete="name"
                    placeholder="Ör. Deniz Yılmaz"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                  />
                </div>

                <div className="filter-field">
                  <label htmlFor="auth-phone" className="filter-label">
                    Telefon Numarası
                  </label>
                  <input
                    id="auth-phone"
                    type="tel"
                    required
                    className="input-control"
                    autoComplete="tel"
                    placeholder="05XX XXX XX XX"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                  />
                  <span className="auth-modal__field-hint">
                    İleride SMS bildirimleri için kullanılacaktır.
                  </span>
                </div>

                <div className="filter-field">
                  <label htmlFor="auth-email" className="filter-label">
                    E-posta
                  </label>
                  <input
                    id="auth-email"
                    type="email"
                    required
                    className="input-control"
                    autoComplete="email"
                    placeholder="ornek@universite.edu.tr"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>

                <div className="filter-field">
                  <label htmlFor="auth-university" className="filter-label">
                    Üniversite
                  </label>
                  <input
                    id="auth-university"
                    type="text"
                    required
                    className="input-control"
                    autoComplete="organization"
                    placeholder="Ör. İstanbul Teknik Üniversitesi"
                    value={university}
                    onChange={(e) => setUniversity(e.target.value)}
                  />
                </div>

                <div className="filter-field">
                  <label htmlFor="auth-department" className="filter-label">
                    Bölüm
                  </label>
                  <input
                    id="auth-department"
                    type="text"
                    required
                    className="input-control"
                    placeholder="Ör. Bilgisayar Mühendisliği"
                    value={department}
                    onChange={(e) => setDepartment(e.target.value)}
                  />
                </div>

                <div className="filter-field">
                  <label htmlFor="auth-grade-level" className="filter-label">
                    Sınıf / Durum
                  </label>
                  <select
                    id="auth-grade-level"
                    required
                    className="input-control"
                    value={gradeLevel}
                    onChange={(e) => setGradeLevel(e.target.value)}
                  >
                    <option value="">Seçiniz...</option>
                    {GRADE_LEVEL_OPTIONS.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="filter-field">
                  <label htmlFor="auth-city" className="filter-label">
                    Şehir
                  </label>
                  <input
                    id="auth-city"
                    type="text"
                    required
                    className="input-control"
                    autoComplete="address-level1"
                    placeholder="Ör. İstanbul"
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                  />
                </div>

                <div className="filter-field">
                  <label htmlFor="auth-password" className="filter-label">
                    Şifre
                  </label>
                  <input
                    id="auth-password"
                    type="password"
                    required
                    minLength={6}
                    className="input-control"
                    autoComplete="new-password"
                    placeholder="En az 6 karakter"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </div>
              </div>
            ) : (
              <>
                <div className="filter-field">
                  <label htmlFor="auth-email" className="filter-label">
                    E-posta
                  </label>
                  <input
                    id="auth-email"
                    type="email"
                    required
                    className="input-control"
                    autoComplete="email"
                    placeholder="ornek@universite.edu.tr"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>

                <div className="filter-field">
                  <label htmlFor="auth-password" className="filter-label">
                    Şifre
                  </label>
                  <input
                    id="auth-password"
                    type="password"
                    required
                    minLength={6}
                    className="input-control"
                    autoComplete="current-password"
                    placeholder="En az 6 karakter"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </div>
              </>
            )}

            {error && (
              <div className="auth-modal__error" role="alert">
                <AlertCircle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              className="btn btn-primary auth-modal__submit"
              disabled={submitting}
            >
              {submitting
                ? mode === "login"
                  ? "Giriş yapılıyor..."
                  : "Hesap oluşturuluyor..."
                : mode === "login"
                ? "Giriş Yap"
                : "Kayıt Ol"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
