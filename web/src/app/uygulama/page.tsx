import type { Metadata } from "next";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { AppShowcase } from "@/components/landing/AppShowcase";
import { LandingFooter } from "@/components/landing/LandingFooter";
import { LandingNav } from "@/components/landing/LandingNav";

export const metadata: Metadata = {
  title: "Uygulama Önizlemesi — Staj Radar",
  description:
    "Staj Radar web uygulamasında bölüm seçimi, şehir listesi, çalışma şekli ve son başvuru tarihi tek pencerede.",
};

export default function UygulamaPage() {
  return (
    <>
      <a className="skip-link" href="#ust">
        İçeriğe geç
      </a>

      <LandingNav />

      <main id="ust">
        <section className="landing-section" aria-labelledby="app-h">
          <div className="wrap">
            <div className="section-head-split">
              <h1 id="app-h" className="section-h2">
                Bölüm, şehir ve özet bilgi tek pencerede
              </h1>
              <div>
                <p className="section-desc">
                  Soldan bölümünüzü seçin, listedeki ilana tıklayın. Tüm şehir listesi, çalışma şekli ve son başvuru tarihi sağda açılır.
                </p>
                <Link href="/ilanlar" className="inline-link">
                  Canlı web uygulamasını aç <ArrowRight size={15} />
                </Link>
              </div>
            </div>

            <AppShowcase />
          </div>
        </section>
      </main>

      <LandingFooter />
    </>
  );
}
