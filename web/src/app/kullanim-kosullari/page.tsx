import Link from "next/link";
import { BrandMark } from "@/components/BrandMark";
import { ThemeToggle } from "@/components/ThemeToggle";

export default function TermsPage() {
  return (
    <>
      <header className="site-nav">
        <div className="wrap site-nav__inner">
          <Link href="/" className="brand-link">
            <BrandMark size={26} />
            <span>Staj Radar</span>
          </Link>
          <div className="site-nav__actions">
            <ThemeToggle />
            <Link href="/ilanlar" className="btn btn-primary">
              İlanları aç
            </Link>
          </div>
        </div>
      </header>

      <main className="wrap" style={{ paddingBlock: 64, maxWidth: 760 }}>
        <h1 className="section-h2">Kullanım Koşulları</h1>
        <p className="muted" style={{ marginTop: 16 }}>
          Staj Radar, kamuya açık staj ve genç yetenek ilanlarını bölüm ve şehir ölçütlerine göre düzenleyerek öğrencilerin erişimini kolaylaştırır.
        </p>

        <div style={{ marginTop: 28, display: "flex", flexDirection: "column", gap: 18 }}>
          <div>
            <h2 style={{ fontFamily: "var(--font-display)", fontSize: 20, fontWeight: 500 }}>
              İlan doğruluğu ve güncellik
            </h2>
            <p className="muted" style={{ marginTop: 6 }}>
              İlan içerikleri, son başvuru tarihleri ve çalışma koşulları kaynak platformlardaki orijinal yayınlara dayanır. Güncel başvuru şartları için her zaman orijinal ilan bağlantısı esas alınır.
            </p>
          </div>

          <div>
            <h2 style={{ fontFamily: "var(--font-display)", fontSize: 20, fontWeight: 500 }}>
              Otomatik bölüm eşleştirme
            </h2>
            <p className="muted" style={{ marginTop: 6 }}>
              Bölüm etiketleri ilan metinlerindeki anahtar kelimelere göre otomatik belirlenir. Birden fazla disipline açık programlar ilgili tüm bölüm listelerinde yer alabilir.
            </p>
          </div>
        </div>

        <div style={{ marginTop: 36 }}>
          <Link href="/" className="btn btn-secondary">
            ← Ana sayfaya dön
          </Link>
        </div>
      </main>
    </>
  );
}
