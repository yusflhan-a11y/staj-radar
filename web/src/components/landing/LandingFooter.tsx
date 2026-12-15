import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { BrandMark } from "@/components/BrandMark";

export function LandingFooter() {
  return (
    <footer className="site-footer">
      <div className="wrap">
        <div className="footer-cta">
          <div>
            <h2 className="section-h2">Bölümüne uygun ilanları taramaya başla</h2>
            <p className="section-desc" style={{ marginTop: 8 }}>
              Hesap açmadan aktif ve son 30 günde kapanan ilanları filtrele.
            </p>
          </div>
          <Link href="/ilanlar" className="btn btn-primary btn-xl">
            <span>İlanları aç</span>
            <ArrowRight size={18} />
          </Link>
        </div>

        <div className="footer-grid">
          <div>
            <Link href="/" className="brand-link">
              <BrandMark size={26} />
              <span>Staj Radar</span>
            </Link>
            <p className="muted" style={{ marginTop: 12, fontSize: 14.5, maxWidth: "36ch" }}>
              Üniversite öğrencileri ve yeni mezunlar için bölüm bazlı staj ve genç yetenek ilanı radarı.
            </p>
          </div>

          <div className="footer-col">
            <h3>Platform</h3>
            <ul>
              <li><Link href="/ilanlar">Web Uygulaması</Link></li>
              <li><Link href="/uygulama">Önizleme</Link></li>
              <li><Link href="/mobil">Mobil Uygulama</Link></li>
            </ul>
          </div>

          <div className="footer-col">
            <h3>Özellikler</h3>
            <ul>
              <li><Link href="/ozellikler">Çoklu Bölüm Ayrımı</Link></li>
              <li><Link href="/bolumler">12 Bölüm Kategorisi</Link></li>
              <li><Link href="/sss">Sık Sorulan Sorular</Link></li>
            </ul>
          </div>

          <div className="footer-col">
            <h3>Yasal</h3>
            <ul>
              <li><Link href="/gizlilik">Gizlilik</Link></li>
              <li><Link href="/kullanim-kosullari">Kullanım Koşulları</Link></li>
            </ul>
          </div>
        </div>

        <div className="footer-legal">
          <span>© 2026 Staj Radar</span>
          <span>Başvurular doğrudan şirketin orijinal ilan sayfasından yapılır.</span>
        </div>
      </div>
    </footer>
  );
}
