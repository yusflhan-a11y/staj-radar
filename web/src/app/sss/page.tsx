import type { Metadata } from "next";
import { LandingFooter } from "@/components/landing/LandingFooter";
import { LandingNav } from "@/components/landing/LandingNav";

export const metadata: Metadata = {
  title: "Sık Sorulan Sorular — Staj Radar",
  description:
    "Staj Radar veri kaynakları, bölüm eşleştirme kuralları, 30 gün arşivi ve mobil bağlantı hakkında sık sorulan sorular.",
};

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

export default function SssPage() {
  return (
    <>
      <a className="skip-link" href="#ust">
        İçeriğe geç
      </a>

      <LandingNav />

      <main id="ust">
        <section className="landing-section" aria-labelledby="faq-h">
          <div className="wrap">
            <div className="section-head-split">
              <h1 id="faq-h" className="section-h2">
                Sık sorulan sorular
              </h1>
              <p className="section-desc">
                Veri kaynakları, bölüm eşleştirme kuralları ve mobil bağlantı hakkında temel bilgiler.
              </p>
            </div>

            <div className="faq-list">
              {FAQ_ITEMS.map((item) => (
                <div key={item.q} className="faq-item">
                  <h2>{item.q}</h2>
                  <p>{item.a}</p>
                </div>
              ))}
            </div>
          </div>
        </section>
      </main>

      <LandingFooter />
    </>
  );
}
