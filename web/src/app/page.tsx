import { ArrowRight, ArrowUpRight, CheckCircle2, Clock, Filter, Layers } from "lucide-react";
import Link from "next/link";
import { BrandMark } from "@/components/BrandMark";
import { AppShowcase } from "@/components/landing/AppShowcase";
import { HeroPreview } from "@/components/landing/HeroPreview";
import { LandingNav } from "@/components/landing/LandingNav";
import { DEPARTMENTS } from "@/lib/sampleData";

const FAQ_ITEMS = [
  {
    q: "İlanlar hangi platformlardan toplanıyor?",
    a: "Youthall, Toptalent ve Kariyer.net tarayıcıları şu an tam entegre çalışır; farklı platformlardaki aynı ilanlar otomatik tekilleştirilir. Yol haritasında Microfon ve LinkedIn tarayıcıları yer alır.",
  },
  {
    q: "Çoklu bölüm eşleştirme nasıl çalışır?",
    a: "İlan başlığı, kaynak departman ve tam açıklama metni 12 bölüm kategorisine (11 üniversite bölümü + genel programlar) göre taranır. Birden fazla bölüme uygun ilanlar tüm ilgili filtrelerde görünür.",
  },
  {
    q: "Başvuru için Staj Radar hesabı açmam gerekir mi?",
    a: "Hayır. Hesap oluşturmadan tüm ilanları filtreleyebilir ve tek tıkla şirketin kendi orijinal başvuru sayfasına geçebilirsiniz.",
  },
  {
    q: "Kapanan ilanlar neden 30 gün boyunca listelenir?",
    a: "Başvuru dönemi biten programları takip edebilmeniz ve bir sonraki dönem hazırlığı yapabilmeniz için kapanan ilanlar 30 gün arşivde tutulur.",
  },
  {
    q: "Mobil uygulamayı yerel ağda nasıl kullanırım?",
    a: "Backend API'yi --host 0.0.0.0 ile başlattığınızda iOS veya Android Expo uygulamasındaki Radar sekmesinden bilgisayarınızın yerel IP adresini girmeniz yeterlidir.",
  },
  {
    q: "Şehir filtresinde 'Tüm Türkiye dahil' ne işe yarar?",
    a: "Örneğin İzmir seçtiğinizde yalnızca İzmir ilanlarını değil, uzaktan veya tüm illere açık olan 'Tüm Türkiye' programlarını da listede tutar.",
  },
];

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
                    <a href="#mobil" className="btn hero-btn-secondary btn-xl">
                      Mobil uygulamayı gör
                    </a>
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

        {/* Product Window */}
        <section id="uygulama" className="landing-section" aria-labelledby="app-h">
          <div className="wrap">
            <div className="section-head-split">
              <h2 id="app-h" className="section-h2">
                Bölüm, şehir ve özet bilgi tek pencerede
              </h2>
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

        {/* Features 2x2 */}
        <section id="ozellikler" className="landing-section landing-section--alt" aria-labelledby="feat-h">
          <div className="wrap">
            <div className="section-head-split">
              <h2 id="feat-h" className="section-h2">
                İlanları toplar, temizler ve bölümüne ayırır
              </h2>
              <p className="section-desc">
                Arka planda çalışan veri hattı HTML kalıntılarını ve mükerrer kayıtları temizler, eksik alanları işaretler.
              </p>
            </div>

            <div className="features-grid">
              <article className="feature-card">
                <div>
                  <h3 className="feature-card__title">Çoklu bölüm eşleştirme</h3>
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
                  <h3 className="feature-card__title">Modüler toplama ve API hattı</h3>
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
                  <h3 className="feature-card__title">Akıllı tempo nöbetçi ve 30 gün arşiv</h3>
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
                  <h3 className="feature-card__title">Şehir, çalışma şekli ve ilan türü</h3>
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

        {/* 12 Categories */}
        <section id="bolumler" className="landing-section" aria-labelledby="dept-h">
          <div className="wrap">
            <div className="section-head-split">
              <h2 id="dept-h" className="section-h2">
                12 bölüm kategorisi için hazır filtreler
              </h2>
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

        {/* Mobile App Split (Inverse Contrast Band) */}
        <section id="mobil" className="landing-section landing-section--dark" aria-labelledby="mob-h">
          <div className="wrap mobile-split">
            <div>
              <h2 id="mob-h" className="section-h2">
                iOS ve Android için Expo mobil uygulama
              </h2>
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

        {/* FAQ */}
        <section id="sss" className="landing-section" aria-labelledby="faq-h">
          <div className="wrap">
            <div className="section-head-split">
              <h2 id="faq-h" className="section-h2">
                Sık sorulan sorular
              </h2>
              <p className="section-desc">
                Veri kaynakları, bölüm eşleştirme kuralları ve mobil bağlantı hakkında temel bilgiler.
              </p>
            </div>

            <div className="faq-list">
              {FAQ_ITEMS.map((item) => (
                <div key={item.q} className="faq-item">
                  <h3>{item.q}</h3>
                  <p>{item.a}</p>
                </div>
              ))}
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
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
              <a href="#ust" className="brand-link">
                <BrandMark size={26} />
                <span>Staj Radar</span>
              </a>
              <p className="muted" style={{ marginTop: 12, fontSize: 14.5, maxWidth: "36ch" }}>
                Üniversite öğrencileri ve yeni mezunlar için bölüm bazlı staj ve genç yetenek ilanı radarı.
              </p>
            </div>

            <div className="footer-col">
              <h3>Platform</h3>
              <ul>
                <li><Link href="/ilanlar">Web Uygulaması</Link></li>
                <li><a href="#uygulama">Önizleme</a></li>
                <li><a href="#mobil">Mobil Uygulama</a></li>
              </ul>
            </div>

            <div className="footer-col">
              <h3>Özellikler</h3>
              <ul>
                <li><a href="#ozellikler">Çoklu Bölüm Ayrımı</a></li>
                <li><a href="#bolumler">12 Bölüm Kategorisi</a></li>
                <li><a href="#sss">Sık Sorulan Sorular</a></li>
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
    </>
  );
}
