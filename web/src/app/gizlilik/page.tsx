import Link from "next/link";
import { BrandMark } from "@/components/BrandMark";
import { ThemeToggle } from "@/components/ThemeToggle";

export default function PrivacyPage() {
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
        <h1 className="section-h2">Gizlilik</h1>
        <p className="muted" style={{ marginTop: 16 }}>
          Staj Radar, kullanıcı hesabı veya kişisel profil oluşturmadan çalışır.
        </p>

        <div style={{ marginTop: 28, display: "flex", flexDirection: "column", gap: 18 }}>
          <div>
            <h2 style={{ fontFamily: "var(--font-display)", fontSize: 20, fontWeight: 500 }}>
              Tarayıcı ve cihaz içi saklanan veriler
            </h2>
            <p className="muted" style={{ marginTop: 6 }}>
              Tema seçiminiz, özel API sunucu adresiniz ve kaydettiğiniz ilanlar yalnızca kendi cihazınızın yerel deposunda (localStorage veya AsyncStorage) tutulur.
            </p>
          </div>

          <div>
            <h2 style={{ fontFamily: "var(--font-display)", fontSize: 20, fontWeight: 500 }}>
              Harici başvuru bağlantıları
            </h2>
            <p className="muted" style={{ marginTop: 6 }}>
              Başvur butonuna bastığınızda ilanın yayınlandığı orijinal platform sayfasına yönlendirilirsiniz. Başvuru formları ilgili şirketin kendi gizlilik politikasına tabidir.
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
