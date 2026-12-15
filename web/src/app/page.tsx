import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { HeroPreview } from "@/components/landing/HeroPreview";
import { LandingFooter } from "@/components/landing/LandingFooter";
import { LandingNav } from "@/components/landing/LandingNav";

export default function LandingPage() {
  return (
    <>
      <a className="skip-link" href="#ust">
        İçeriğe geç
      </a>

      <LandingNav />

      <main id="ust">
        {/* Hero */}
        <section className="hero-section" aria-labelledby="hero-h">
          <div className="wrap">
            <div className="hero-banner">
              <div className="hero-grid">
                <div>
                  <div className="hero-eyebrow">
                    <span className="hero-eyebrow__dot" aria-hidden="true" />
                    <span>12 bölüm kategorisi · Gündüz 5 dakikada bir tarama</span>
                  </div>

                  <h1 id="hero-h" className="hero-title">
                    Üniversite öğrencileri için staj radarı
                  </h1>

                  <p className="hero-lead">
                    Staj ve genç yetenek ilanlarını bölümüne, şehrine ve çalışma şekline göre tek ekranda süzün, doğrudan şirketin kendi başvuru sayfasından başvurun.
                  </p>

                  <div className="hero-actions">
                    <Link href="/ilanlar" className="btn hero-btn-primary btn-xl">
                      <span>İlanları aç</span>
                      <ArrowRight size={18} />
                    </Link>
                    <Link href="/mobil" className="btn hero-btn-secondary btn-xl">
                      Mobil uygulamayı gör
                    </Link>
                  </div>

                  <dl className="hero-facts">
                    <div>
                      <dt className="hero-fact__label">Bölüm kategorisi</dt>
                      <dd className="hero-fact__val">12 kategori</dd>
                    </div>
                    <div>
                      <dt className="hero-fact__label">Akıllı tarama temposu</dt>
                      <dd className="hero-fact__val">5 dk gündüz</dd>
                    </div>
                    <div>
                      <dt className="hero-fact__label">Kapanan ilan arşivi</dt>
                      <dd className="hero-fact__val">30 gün</dd>
                    </div>
                  </dl>
                </div>

                <HeroPreview />
              </div>
            </div>
          </div>
        </section>
      </main>

      <LandingFooter />
    </>
  );
}
