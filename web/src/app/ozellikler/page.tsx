import type { Metadata } from "next";
import { CheckCircle2, Clock, Filter, Layers } from "lucide-react";
import { LandingFooter } from "@/components/landing/LandingFooter";
import { LandingNav } from "@/components/landing/LandingNav";

export const metadata: Metadata = {
  title: "Özellikler — Staj Radar",
  description:
    "Çoklu bölüm eşleştirme, modüler API hattı, 30 gün kapananlar arşivi ve gelişmiş şehir/çalışma şekli filtreleri.",
};

export default function OzelliklerPage() {
  return (
    <>
      <a className="skip-link" href="#ust">
        İçeriğe geç
      </a>

      <LandingNav />

      <main id="ust">
        <section className="landing-section landing-section--alt" aria-labelledby="feat-h">
          <div className="wrap">
            <div className="section-head-split">
              <h1 id="feat-h" className="section-h2">
                İlanları toplar, temizler ve bölümüne ayırır
              </h1>
              <p className="section-desc">
                Arka planda çalışan veri hattı HTML kalıntılarını ve mükerrer kayıtları temizler, eksik alanları işaretler.
              </p>
            </div>

            <div className="features-grid">
              <article className="feature-card">
                <div>
                  <h2 className="feature-card__title">Çoklu bölüm eşleştirme</h2>
                  <p className="feature-card__desc">
                    İlan başlığı ve tam açıklama metni taranarak uygun olan tüm bölümler aynı anda eşleştirilir.
                  </p>
                </div>
                <div className="feature-panel" aria-hidden="true">
                  <div
                    style={{
                      background: "var(--surface)",
                      border: "1px solid var(--line)",
                      borderRadius: "var(--r-sm)",
                      padding: "12px 14px",
                      display: "flex",
                      flexDirection: "column",
                      gap: 8,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                      <strong>Genel Yetenek Programı</strong>
                      <span className="muted mono">Beta Corp</span>
                    </div>
                    <p className="muted" style={{ fontSize: 12.5 }}>
                      “Elektrik, Bilgisayar ve Finans öğrencileri başvurabilir.”
                    </p>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                      <span className="badge badge--accent">Bilgisayar & Yazılım</span>
                      <span className="badge badge--accent">Elektrik & Elektronik</span>
                      <span className="badge badge--accent">Finans & Ekonomi</span>
                    </div>
                  </div>
                </div>
              </article>

              <article className="feature-card">
                <div>
                  <h2 className="feature-card__title">Modüler toplama ve API hattı</h2>
                  <p className="feature-card__desc">
                    Platform tarayıcıları veriyi Pydantic doğrulamasından geçirip FastAPI üzerinden web ve mobile sunar.
                  </p>
                </div>
                <div className="feature-panel" aria-hidden="true">
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                    <span className="badge" style={{ background: "var(--surface)", border: "1px solid var(--line)" }}>
                      Youthall + Toptalent + Kariyer.net
                    </span>
                    <span className="muted">→</span>
                    <span className="badge" style={{ background: "var(--surface)", border: "1px solid var(--line)" }}>
                      ETL & Tekilleştirme
                    </span>
                    <span className="muted">→</span>
                    <span className="badge badge--accent">FastAPI /jobs</span>
                  </div>
                  <div
                    style={{
                      marginTop: 4,
                      background: "var(--surface)",
                      border: "1px solid var(--line)",
                      borderRadius: "var(--r-sm)",
                      padding: "10px 12px",
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: 12.5,
                    }}
                  >
                    <span className="mono">GET /categories</span>
                    <span style={{ color: "var(--accent)", fontWeight: 600 }}>200 OK · JSON</span>
                  </div>
                </div>
              </article>

              <article className="feature-card">
                <div>
                  <h2 className="feature-card__title">Akıllı tempo nöbetçi ve 30 gün arşiv</h2>
                  <p className="feature-card__desc">
                    Gündüz 5 dakikada bir, gece 30 dakikada bir yeni ilanları yakalar; kapananları 30 gün saklar.
                  </p>
                </div>
                <div className="feature-panel" aria-hidden="true">
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    <div
                      style={{
                        background: "var(--surface)",
                        border: "1px solid var(--line)",
                        borderRadius: "var(--r-sm)",
                        padding: "10px 12px",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        fontSize: 13,
                      }}
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                        <Clock size={14} color="var(--accent)" /> Gündüz tarama aralığı
                      </span>
                      <span className="mono" style={{ fontWeight: 600 }}>5 dk</span>
                    </div>
                    <div
                      style={{
                        background: "var(--surface)",
                        border: "1px solid var(--line)",
                        borderRadius: "var(--r-sm)",
                        padding: "10px 12px",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        fontSize: 13,
                      }}
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                        <Layers size={14} color="var(--accent)" /> Kapananlar arşivi
                      </span>
                      <span className="mono" style={{ fontWeight: 600 }}>30 gün</span>
                    </div>
                  </div>
                </div>
              </article>

              <article className="feature-card">
                <div>
                  <h2 className="feature-card__title">Şehir, çalışma şekli ve ilan türü</h2>
                  <p className="feature-card__desc">
                    İlan kartında kısaltılmış iller dahil tüm şehir listesini arar; uzaktan ve hibrit seçenekleri ayırır.
                  </p>
                </div>
                <div className="feature-panel" aria-hidden="true">
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    <span className="badge" style={{ background: "var(--surface)", border: "1px solid var(--line)", padding: "6px 12px" }}>
                      <Filter size={12} style={{ marginRight: 5 }} /> Şehir: İstanbul
                    </span>
                    <span className="badge badge--success" style={{ padding: "6px 12px" }}>
                      <CheckCircle2 size={12} style={{ marginRight: 5 }} /> Tüm Türkiye dahil
                    </span>
                    <span className="badge badge--accent" style={{ padding: "6px 12px" }}>
                      Hibrit · Stajyer
                    </span>
                  </div>
                </div>
              </article>
            </div>
          </div>
        </section>
      </main>

      <LandingFooter />
    </>
  );
}
