import type { Metadata } from "next";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { BrandMark } from "@/components/BrandMark";
import { LandingFooter } from "@/components/landing/LandingFooter";
import { LandingNav } from "@/components/landing/LandingNav";

export const metadata: Metadata = {
  title: "Mobil Uygulama — Staj Radar",
  description:
    "iOS ve Android için Expo mobil uygulaması ile ilanları yolda tarayın, başvurularınızı takip edin.",
};

export default function MobilPage() {
  return (
    <>
      <a className="skip-link" href="#ust">
        İçeriğe geç
      </a>

      <LandingNav />

      <main id="ust">
        <section className="landing-section landing-section--dark" aria-labelledby="mob-h">
          <div className="wrap mobile-split">
            <div>
              <h1 id="mob-h" className="section-h2">
                iOS ve Android için Expo mobil uygulama
              </h1>
              <p className="section-desc" style={{ marginTop: 16, color: "var(--inv-muted)" }}>
                Aynı FastAPI servisine bağlanan mobil uygulama ile ilanları yolda tarayın, başvurularınızı takip edin.
              </p>

              <ul className="mobile-bullets">
                <li className="mobile-bullet">
                  <span className="mobile-bullet__num">01</span>
                  <span>Keşfet, Kaydedilenler ve Radar sekmeleriyle hızlı gezinme</span>
                </li>
                <li className="mobile-bullet">
                  <span className="mobile-bullet__num">02</span>
                  <span>İlanları Kaydedildi, Başvuruldu veya Mülakat olarak işaretleme</span>
                </li>
                <li className="mobile-bullet">
                  <span className="mobile-bullet__num">03</span>
                  <span>Yerel Wi-Fi üzerinden API sunucusuna doğrudan bağlanma</span>
                </li>
                <li className="mobile-bullet">
                  <span className="mobile-bullet__num">04</span>
                  <span>Açık, koyu ve sistem teması arasında anlık geçiş</span>
                </li>
              </ul>

              <div style={{ marginTop: 28 }}>
                <Link href="/ilanlar" className="btn btn-primary btn-xl">
                  <span>İlanları aç</span>
                  <ArrowRight size={18} />
                </Link>
              </div>
            </div>

            <div className="phone-stage" aria-hidden="true">
              <div className="phone-device">
                <div className="phone-notch" />
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingInline: 4 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600, fontSize: 15 }}>
                    <BrandMark size={22} />
                    <span>Staj Radar</span>
                  </div>
                  <span className="mono" style={{ fontSize: 11, color: "#2dd4bf" }}>
                    Aktif
                  </span>
                </div>

                <div
                  style={{
                    background: "#1b2430",
                    borderRadius: 10,
                    padding: "8px 10px",
                    fontSize: 12,
                    color: "#94a3b8",
                  }}
                >
                  Pozisyon veya şirket ara...
                </div>

                <div className="phone-card">
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "#94a3b8" }}>
                    <span>Siemens</span>
                    <span className="mono">31.12.2026</span>
                  </div>
                  <strong style={{ fontSize: 13.5 }}>Part-Time Working Student</strong>
                  <span style={{ fontSize: 11.5, color: "#2dd4bf" }}>Bilgisayar & Yazılım · Hibrit</span>
                </div>

                <div className="phone-card">
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "#94a3b8" }}>
                    <span>ASELSAN</span>
                    <span className="mono">21.12.2026</span>
                  </div>
                  <strong style={{ fontSize: 13.5 }}>A Yetenek 3.0 Programı</strong>
                  <span style={{ fontSize: 11.5, color: "#94a3b8" }}>Ankara · Ofiste · MT</span>
                </div>

                <div className="phone-card">
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "#94a3b8" }}>
                    <span>Burgan Bank</span>
                    <span className="mono">12.12.2026</span>
                  </div>
                  <strong style={{ fontSize: 13.5 }}>Finansal Kiralama Stajyeri</strong>
                  <span style={{ fontSize: 11.5, color: "#94a3b8" }}>Tüm Türkiye · Stajyer</span>
                </div>

                <div className="phone-tabs">
                  <span>Keşfet</span>
                  <span>Kaydedilenler</span>
                  <span>Radar</span>
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      <LandingFooter />
    </>
  );
}
