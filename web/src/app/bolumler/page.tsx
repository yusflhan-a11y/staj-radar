import type { Metadata } from "next";
import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { LandingFooter } from "@/components/landing/LandingFooter";
import { LandingNav } from "@/components/landing/LandingNav";
import { DEPARTMENTS } from "@/lib/sampleData";

export const metadata: Metadata = {
  title: "Bölümler — Staj Radar",
  description:
    "12 üniversite bölüm kategorisi için hazır filtrelerle doğrudan alanınıza uygun staj ve genç yetenek ilanlarını açın.",
};

export default function BolumlerPage() {
  return (
    <>
      <a className="skip-link" href="#ust">
        İçeriğe geç
      </a>

      <LandingNav />

      <main id="ust">
        <section className="landing-section" aria-labelledby="dept-h">
          <div className="wrap">
            <div className="section-head-split">
              <h1 id="dept-h" className="section-h2">
                12 bölüm kategorisi için hazır filtreler
              </h1>
              <p className="section-desc">
                Bir bölüm seçerek doğrudan o alana ayrılmış aktif ilanları web uygulamasında açabilirsiniz.
              </p>
            </div>

            <div className="dept-directory">
              {DEPARTMENTS.map((dept) => (
                <Link
                  key={dept}
                  href={`/ilanlar?department=${encodeURIComponent(dept)}`}
                  className="dept-tile"
                >
                  <span className="dept-tile__name">{dept}</span>
                  <span className="dept-tile__arrow" aria-hidden="true">
                    <ArrowUpRight size={16} />
                  </span>
                </Link>
              ))}
            </div>
          </div>
        </section>
      </main>

      <LandingFooter />
    </>
  );
}
