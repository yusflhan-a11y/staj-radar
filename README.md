#  Staj Radar - İş ve Staj İlanı Veri Toplama Motoru

**Staj Radar**, Youthall, Toptalent, Kariyer.net, Eleman.net, LinkedIn, Microfon, Techcareer.net, İşin Olsun, Coderspace, Baykar Kariyer, THY Kariyer ve Koç Kariyerim gibi platformlardaki iş, staj ve genç yetenek ilanlarını otomatik olarak toplayan, verileri temizleyip üniversite bölümlerine göre kategorize eden ve web/mobil uygulamalara veri sağlayan **modüler Python arka plan (backend) ve istemci ekosistemidir**.

---

##  Projenin Amacı

Öğrencilerin ve yeni mezunların kendilerine en uygun staj ve iş fırsatlarını tek bir platform üzerinden, kendi bölümlerine ve ilgi alanlarına göre ayrıştırılmış olarak bulabilmelerini sağlamak amacıyla kararlı, hataya dayanıklı ve ölçeklenebilir bir veri altyapısı sunar.

---

##  Mimari ve Mevcut Özellikler

* **Modüler Scraper Mimarisi (`BaseScraper` & `httpx` + `BeautifulSoup4`)**: Bağlantı havuzlamalı (`httpx.Client`) hızlı sayfa ve detay tarama altyapısı. Şu anda **12 platform** tam entegre çalışmaktadır: **Youthall**, **Toptalent**, **Kariyer.net**, **Eleman.net**, **LinkedIn**, **Microfon**, **Techcareer.net**, **İşin Olsun**, **Coderspace**, **Baykar Kariyer**, **THY Kariyer** ve **Koç Kariyerim**.
* **Tip Güvenliği ve Doğrulama (`Pydantic v2`)**: Sitelere erişilerek çekilen verilerin standart kalıplardan (`RawJobListing`) geçirilerek doğrulanması.
* **ETL Pipeline (Temizleme, Çapraz Platform Tekilleştirme & Çoklu Bölüm Ayrımı)**:
  * HTML etiketlerini ve gereksiz karakterleri temizleme; eksik metin alanlarına otomatik `Bilinmiyor` yazma.
  * Aynı şirketin farklı platformlarda (`Youthall` + `Toptalent` + `Kariyer.net`) açtığı aynı ilanı akıllı isim normalizasyonu (`dedup_key`) ile tekilleştirip alternatif linkleri (`alternate_sources`) birleştirme.
  * İlan başlığı, departman ve tam açıklamadan ilgili üniversite bölümlerini (11 üniversite bölümü + `Genel / Çok Disiplinli`, arka planda çoklu bölüm filtresi) otomatik tespit etme.
* **Kalıcı Depolama (`SQLAlchemy 2.0 ORM` — Varsayılan `SQLite`, `PostgreSQL` Uyumlu)**:
  * Güvenli `UPSERT` işlemleri, tam şehir listesi (`all_locations`), aktif/süresi doldu takibi ve kapanan ilanları veritabanında kalıcı arşivleme (`Geçmiş` sekmesi varsayılan olarak son 30 günü gösterir).
  * Varsayılan olarak sıfır kurulumla `staj_radar.db` (SQLite) üzerinde çalışır; `.env` içindeki `DATABASE_URL` değiştirilerek PostgreSQL'e geçilebilir.
* **Akıllı Tempo Nöbetçi (`StajRadarWatcher`)**: Tüm aktif kaynakları (Youthall, Toptalent, Kariyer.net, Eleman.net, LinkedIn, Microfon, Techcareer.net, İşin Olsun, Coderspace, Baykar Kariyer, THY Kariyer, Koç Kariyerim) gündüz 5 dk, gece 30 dk aralıkla tarayıp yeni ilanları yakalar; günde 1 kez tam senkronizasyon ve temizlik yapar.
* **REST API Katmanı (`FastAPI` + `Uvicorn`)**: Web ve mobil uygulamalar için aktif ilanlar (`/jobs` — `sort=newest|deadline_asc|deadline_desc|company_asc`), son 30 günde kapananlar (`/jobs/expired`), ilan detayı (`/jobs/{id}`), dinamik filtre seçenekleri (`/filters`), bölümler (`/categories`) ve sağlık kontrolü (`/health`) uç noktaları.

### Yol Haritası (Planlananlar)
* Dinamik JS gerektiren ek siteler için gerektiğinde `Playwright` desteği.

---

##  Her İlanda Toplanan Bilgiler

İlanlardan toplanan her veri veritabanındaki `jobs` tablosuna aşağıdaki sütunlarla kaydedilir. İlan sahibinin girmediği metin alanlarına otomatik olarak **`Bilinmiyor`** yazılır:

| # | Alan Adı | Ne İçerir? | Veri Yoksa / Fallback |
|---|----------|------------|-----------------------|
| 1 | **İlan Başlığı** (`title`) | Pozisyon veya program adı | *(Zorunlu)* |
| 2 | **Şirket Adı** (`company_name`) | İlanı açan şirket | *(Zorunlu)* |
| 3 | **Başvuru Linki** (`job_url`) | Orijinal başvuru sayfası (`unique`) | *(Zorunlu)* |
| 4 | **Şirket Logosu** (`company_logo_url`) | Şirket logosunun resim adresi | Boş kalır |
| 5 | **Şehir / Lokasyon** (`location`) | İlanda görünen kısa konum (İstanbul, Tüm Türkiye vb.) | `Bilinmiyor` |
| 6 | **Tüm Şehirler** (`all_locations`) | Arka planda şehir filtresi için virgüllü tam şehir listesi | `location` geçerliyse ona fallback yapar, değilse boş kalır |
| 7 | **Çalışma Şekli** (`work_model`) | Ofiste, Hibrit, Uzaktan | `Bilinmiyor` |
| 8 | **İlan Türü** (`job_type`) | Stajyer, Tam Zamanlı, Yarı Zamanlı, Gönüllü vb. | `Bilinmiyor` |
| 9 | **Kısa Özet** (`short_summary`) | İlan kartında görünecek 1–2 cümlelik özet | `Bilinmiyor` |
| 10 | **Tam Açıklama** (`full_description`) | Detay sayfasındaki tüm ilan metni | `Bilinmiyor` |
| 11 | **Yayınlanma Tarihi** (`published_at`) | İlanın siteye eklendiği tarih | `Bilinmiyor` |
| 12 | **Son Başvuru Tarihi** (`application_deadline`) | Başvuruların kapanacağı tarih metni | `Bilinmiyor` |
| 13 | **Son Başvuru Tarih Nesnesi** (`deadline_date`) | Sıralama ve otomatik pasifleştirme için ayrıştırılmış `Date` | Ayrıştırılamazsa boş kalır |
| 14 | **Kaynak Departman** (`source_department`) | Sitenin kendi yazdığı departman etiketi | `Bilinmiyor` |
| 15 | **Görünen Bölüm** (`department_category`) | İlan kartında görünen ana bölüm etiketi | `Genel / Çok Disiplinli` |
| 16 | **Uygun Tüm Bölümler** (`eligible_departments`) | Arka planda filtreleme için uygun tüm bölümler | `Genel / Çok Disiplinli` |
| 17 | **Tekilleştirme Anahtarı** (`dedup_key`) | Çapraz platform eşleştirme için normalize `şirket::başlık` anahtarı | *(Otomatik üretilir)* |
| 18 | **Alternatif Kaynaklar** (`alternate_urls` / API: `alternate_sources`) | Aynı ilanın diğer platformlardaki linkleri (`platform`, `url` JSON; API'de `alternate_sources`) | Boş kalır (API'de `[]`) |
| 19 | **Kaynak Platform** (`source_platform`) | İlanın çekildiği birincil site (ör. `Youthall`, `Toptalent`, `Kariyer.net`) | *(Zorunlu)* |
| 20 | **Durum** (`is_active`) | Başvuruya açık mı (`Aktif`) yoksa süresi doldu mu (`Pasif`) | *(Otomatik)* |
| 21 | **Kapanma Zamanı** (`expired_at`) | İlanın pasife düştüğü tarih/saat (otomatik silinmez; arşivde saklanır) | Aktifken boş kalır |
| 22 | **Çekilme Zamanı** (`scraped_at`) | Botun ilanı en son okuduğu tarih/saat | *(Otomatik)* |
| 23 | **Oluşturulma Zamanı** (`created_at`) | Kaydın veritabanına ilk eklendiği tarih/saat | *(Otomatik)* |
| 24 | **Güncellenme Zamanı** (`updated_at`) | Kaydın son güncellendiği tarih/saat | *(Otomatik)* |

---

##  Proje Klasör Anatomisi

```text
staj_radar/
├── .env                # Ortam değişkenleri ve gizli konfigürasyonlar (gitignored)
├── .env.example        # Örnek ortam değişkenleri kılavuzu
├── .gitignore          # Git tarafından takip edilmeyecek dosyalar
├── main.py             # CLI, tarayıcı, nöbetçi ve API sunucu giriş noktası
├── requirements.txt    # Python bağımlılıkları listesi
├── README.md           # Proje tanıtım ve kullanım kılavuzu
├── src/                # Ana backend kaynak kod dizini
│   ├── config.py       # Uygulama ve ortam ayarları yönetimi
│   ├── scheduler.py    # Akıllı tempo nöbetçi (StajRadarWatcher)
│   ├── api/            # FastAPI REST API katmanı
│   │   ├── app.py      # /health, /categories, /filters, /jobs, /jobs/expired, /jobs/{id}
│   │   └── schemas.py  # API yanıt şemaları (AlternateSource vb.)
│   ├── models/         # Pydantic veri kalıpları (job.py vb.)
│   ├── scrapers/       # Platform scraper modülleri (youthall, toptalent, kariyer, eleman, linkedin, microfon, techcareer, isinolsun, coderspace, baykar, thy, koc)
│   ├── pipeline/       # Metin temizleme, kategorizasyon ve tekilleştirme
│   │   ├── cleaner.py
│   │   ├── categorizer.py
│   │   ├── deduplicator.py
│   │   └── processor.py
│   └── db/             # SQLAlchemy modelleri, oturum/migrasyon ve repository katmanı
├── tests/              # Otomatik backend birim ve entegrasyon testleri
├── web/                # Next.js + TypeScript ilan keşif web uygulaması (doğrudan / üzerinde açılır)
└── mobile/             # Expo + React Native mobil uygulama (iOS / Android / Web)
```

---

##  Kurulum ve Çalıştırma

### 1. Depoyu Klonlayın
```bash
git clone https://github.com/yusflhan-a11y/staj-radar.git
cd staj-radar
```

### 2. Sanal Ortamı Oluşturun ve Aktif Edin
```bash
python3 -m venv .venv
source .venv/bin/activate  # macOS / Linux
# .venv\Scripts\activate   # Windows
```

### 3. Bağımlılıkları Yükleyin
```bash
pip install -r requirements.txt
```

### 4. Ortam Değişkenlerini Hazırlayın
```bash
cp .env.example .env
```

### 5. Sistemi Çalıştırın
```bash
# İlanları çek, temizle, kategorize et ve veritabanına kaydet (12 platformun tümü):
python3 main.py

# Yalnızca belirli bir kaynağı tara (--kaynak tumu | youthall | toptalent | kariyer | eleman | linkedin | microfon | techcareer | isinolsun | coderspace | baykar | thy | koc, --pages 0 = tüm sayfalar):
python3 main.py --kaynak baykar --pages 2

# Sadece staj ilanlarını ve detay sayfasına girmeden hızlıca tara:
python3 main.py --staj --hizli

# Kayıtlı ilanları siteyi taramadan veritabanından filtreleyip sıralı listele:
python3 main.py --liste
python3 main.py --liste --tumu --kaynak youthall --kategori "Bilgisayar & Yazılım" --sehir İstanbul --calisma Hibrit --tur Stajyer --ara "yazılım" --sirala deadline_asc --limit 25

# Süresi dolmuş (son 30 günde kapanan) ilanları görmek için:
python3 main.py --kapananlar --limit 20

# Akıllı tempo nöbetçiyi başlat (gündüz/gece kontrol aralığı özelleştirilebilir):
python3 main.py --nobetci
python3 main.py --nobetci --kaynak youthall --gunduz-dk 10 --gece-dk 45

# REST API sunucusunu başlat (tarayıcıda http://127.0.0.1:8000/docs):
python3 main.py --api --port 8000

# Aynı Wi-Fi ağındaki telefon veya başka cihazdan erişmek için:
python3 main.py --api --host 0.0.0.0 --port 8000

# Otomatik regresyon testlerini çalıştır:
.venv/bin/pytest -v
npm --prefix web test
npm --prefix mobile test
```

### Web ve Mobil İstemciler
* **Web (`web/`):** Doğrudan `/` üzerinde açılan 2 sütunlu ilan keşif arayüzü; sol filtre paneli (`Bölüm`, `Platform`, `Şehir` + `İstanbul (Anadolu)` / `İstanbul (Avrupa)` yakaları, `Çalışma Şekli`, `İlan Türü`, `Sıralama`) ve 4 sekme (`Aktif İlanlar`, `Geçmiş`, `Kaydedilenler`, `Başvurulanlar`). Çalıştırmak için: `npm --prefix web run dev`
* **Mobil (`mobile/`):** Expo + React Native ile `Keşfet`, `Kaydedilenler`, `Başvurulanlar` ve `Radar` sekmeleri. Çalıştırmak için: `npm --prefix mobile start`

### Tüm CLI Bayrakları (`main.py`)
| Bayrak | Açıklama |
|--------|----------|
| `--pages N` | Taranacak maksimum sayfa sayısı (varsayılan: `2`, tümü için `0`) |
| `--staj` | Sadece staj ilanlarını tarar |
| `--hizli` | Detay sayfalarına girmeden sadece liste kartlarını hızlıca tarar |
| `--liste` | Siteyi taramadan veritabanındaki aktif ilanları listeler |
| `--tumu` | `--liste` ile kullanıldığında pasif (kapanan) ilanları da dahil eder |
| `--kapananlar` | Son 30 günde süresi dolmuş/kapanmış ilanları listeler |
| `--kaynak` | Kaynak platform seçimi (`tumu`, `youthall`, `toptalent`, `kariyer`, `eleman`, `linkedin`, `microfon`, `techcareer`, `isinolsun`, `coderspace`, `baykar`, `thy`, `koc`) |
| `--kategori` | Bölüm kategorisi filtresi |
| `--sehir` | Şehir filtresi (ör. `İstanbul`, `İzmir`) |
| `--calisma` | Çalışma şekli filtresi (`Hibrit`, `Uzaktan`, `Ofiste`) |
| `--tur` | İlan türü filtresi (`Stajyer`, `Tam Zamanlı` vb.) |
| `--ara` | Başlık, şirket veya özette arama kelimesi |
| `--sirala` | Sıralama (`newest`, `deadline_asc`, `deadline_desc`, `company_asc`) |
| `--limit N` | Ekranda gösterilecek maksimum ilan sayısı (varsayılan: `15`) |
| `--nobetci` | Akıllı tempo nöbetçiyi başlatır |
| `--gunduz-dk N` | Nöbetçi gündüz kontrol aralığı (dakika, varsayılan: `5`) |
| `--gece-dk N` | Nöbetçi gece kontrol aralığı (dakika, varsayılan: `30`) |
| `--api` | FastAPI sunucusunu başlatır |
| `--host` | API dinleme adresi (varsayılan: `.env` içindeki `API_HOST` / `127.0.0.1`) |
| `--port` | API port numarası (varsayılan: `.env` içindeki `API_PORT` / `8000`) |

---

##  Lisans
Bu proje geliştirme aşamasındadır. Tüm hakları saklıdır.
