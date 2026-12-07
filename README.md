#  Staj Radar - İş ve Staj İlanı Veri Toplama Motoru

**Staj Radar**, Youthall, Kariyer.net ve LinkedIn gibi popüler platformlardaki iş ve staj ilanlarını otomatik olarak toplayan, verileri temizleyip üniversite bölümlerine göre kategorize eden ve mobil/masaüstü uygulamalara veri sağlayan **modüler Python arka plan (backend) sistemidir**.

---

##  Projenin Amacı

Öğrencilerin ve yeni mezunların kendilerine en uygun staj ve iş fırsatlarını tek bir platform üzerinden, kendi bölümlerine ve ilgi alanlarına göre ayrıştırılmış olarak bulabilmelerini sağlamak amacıyla kararlı, hataya dayanıklı ve ölçeklenebilir bir veri altyapısı sunar.

---

##  Mimari ve Mevcut Özellikler

* **Modüler Scraper Mimarisi (`BaseScraper` & `httpx` + `BeautifulSoup4`)**: Bağlantı havuzlamalı (`httpx.Client`) hızlı sayfa ve detay tarama altyapısı. Şu anda **Youthall** ve **Toptalent** tam entegre çalışmaktadır.
* **Tip Güvenliği ve Doğrulama (`Pydantic v2`)**: Sitelere erişilerek çekilen verilerin standart kalıplardan (`RawJobListing`) geçirilerek doğrulanması.
* **ETL Pipeline (Temizleme, Çapraz Platform Tekilleştirme & Çoklu Bölüm Ayrımı)**:
  * HTML etiketlerini ve gereksiz karakterleri temizleme; eksik metin alanlarına otomatik `Bilinmiyor` yazma.
  * Aynı şirketin farklı platformlarda (`Youthall` + `Toptalent`) açtığı aynı ilanı akıllı isim normalizasyonu (`dedup_key`) ile tekilleştirip alternatif linkleri (`alternate_sources`) birleştirme.
  * İlan başlığı, departman ve tam açıklamadan ilgili üniversite bölümlerini (11 kategori + arka planda çoklu bölüm filtresi) otomatik tespit etme.
* **Kalıcı Depolama (`SQLAlchemy 2.0 ORM` — Varsayılan `SQLite`, `PostgreSQL` Uyumlu)**:
  * Güvenli `UPSERT` işlemleri, tam şehir listesi (`all_locations`), aktif/süresi doldu takibi ve kapanan ilanları 30 gün sergileyip sonra otomatik silme.
  * Varsayılan olarak sıfır kurulumla `staj_radar.db` (SQLite) üzerinde çalışır; `.env` içindeki `DATABASE_URL` değiştirilerek PostgreSQL'e geçilebilir.
* **Akıllı Tempo Nöbetçi (`StajRadarWatcher`)**: Tüm aktif kaynakları (Youthall, Toptalent) gündüz 5 dk, gece 30 dk aralıkla tarayıp yeni ilanları yakalar; günde 1 kez tam senkronizasyon ve temizlik yapar.
* **REST API Katmanı (`FastAPI` + `Uvicorn`)**: Web ve mobil uygulamalar için aktif ilanlar (`/jobs` — `sort=newest|deadline_asc|deadline_desc|company_asc`), son 30 günde kapananlar (`/jobs/expired`), ilan detayı (`/jobs/{id}`), dinamik filtre seçenekleri (`/filters`), bölümler (`/categories`) ve sağlık kontrolü (`/health`) uç noktaları.

### Yol Haritası (Planlananlar)
* Yeni platform scraper'ları (Microfon, Kariyer.net, LinkedIn — dinamik siteler için gerektiğinde `Playwright` desteği).

---

##  Her İlanda Toplanan Bilgiler

İlanlardan toplanan her veri veritabanındaki `jobs` tablosuna aşağıdaki sütunlarla kaydedilir. İlan sahibinin girmediği metin alanlarına otomatik olarak **`Bilinmiyor`** yazılır:

| # | Alan Adı | Ne İçerir? | Veri Yoksa |
|---|----------|------------|------------|
| 1 | **İlan Başlığı** (`title`) | Pozisyon veya program adı | *(Zorunlu)* |
| 2 | **Şirket Adı** (`company_name`) | İlanı açan şirket | *(Zorunlu)* |
| 3 | **Başvuru Linki** (`job_url`) | Orijinal başvuru sayfası | *(Zorunlu)* |
| 4 | **Şirket Logosu** (`company_logo_url`) | Şirket logosunun resim adresi | Boş kalır |
| 5 | **Şehir / Lokasyon** (`location`) | İlanda görünen kısa konum (İstanbul, Tüm Türkiye vb.) | `Bilinmiyor` |
| 6 | **Tüm Şehirler** (`all_locations`) | Arka planda şehir filtresi için tüm şehir listesi | Boş kalır |
| 7 | **Çalışma Şekli** (`work_model`) | Ofiste, Hibrit, Uzaktan | `Bilinmiyor` |
| 8 | **İlan Türü** (`job_type`) | Stajyer, Tam Zamanlı, Yarı Zamanlı, Gönüllü vb. | `Bilinmiyor` |
| 9 | **Kısa Özet** (`short_summary`) | İlan kartında görünecek 1–2 cümlelik özet | `Bilinmiyor` |
| 10 | **Tam Açıklama** (`full_description`) | Detay sayfasındaki tüm ilan metni | `Bilinmiyor` |
| 11 | **Yayınlanma Tarihi** (`published_at`) | İlanın siteye eklendiği tarih | `Bilinmiyor` |
| 12 | **Son Başvuru Tarihi** (`application_deadline`) | Başvuruların kapanacağı tarih | `Bilinmiyor` |
| 13 | **Kaynak Departman** (`source_department`) | Sitenin kendi yazdığı departman etiketi | `Bilinmiyor` |
| 14 | **Görünen Bölüm** (`department_category`) | İlan kartında görünen ana bölüm etiketi | `Genel / Çok Disiplinli` |
| 15 | **Uygun Tüm Bölümler** (`eligible_departments`) | Arka planda filtreleme için uygun tüm bölümler | `Genel / Çok Disiplinli` |
| 16 | **Kaynak Platform** (`source_platform`) | İlanın çekildiği site (ör. `Youthall`) | *(Zorunlu)* |
| 17 | **Durum** (`is_active`) | Başvuruya açık mı (`Aktif`) yoksa süresi doldu mu (`Pasif`) | *(Otomatik)* |
| 18 | **Çekilme Zamanı** (`scraped_at`) | Botun ilanı en son okuduğu tarih/saat | *(Otomatik)* |

---

##  Proje Klasör Anatomisi

```text
staj_radar/
├── .env                # Ortam değişkenleri ve gizli konfigürasyonlar
├── .env.example        # Örnek ortam değişkenleri kılavuzu
├── .gitignore          # Git tarafından takip edilmeyecek dosyalar
├── requirements.txt    # Projenin bağımlı olduğu kütüphaneler listesi
├── README.md           # Proje tanıtım ve kullanım kılavuzu
└── src/                # Ana kaynak kod dizini
    ├── config.py       # Uygulama ve ortam ayarları yönetimi
    ├── models/         # Pydantic veri kalıpları (job.py vb.)
    ├── scrapers/       # Platform scraper modülleri (youthall_scraper.py vb.)
    ├── pipeline/       # Metin temizleme, tekilleştirme ve kategorizasyon
    └── db/             # Veritabanı bağlantı ve kayıt katmanı
```

---

##  Kurulum ve Çalıştırma

### 1. Depoyu Klonlayın
```bash
git clone https://github.com/KULLANICI_ADIN/staj-radar.git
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
# İlanları çek, temizle, kategorize et ve veritabanına kaydet (Youthall + Toptalent):
python3 main.py

# Yalnızca belirli bir kaynağı tara (--kaynak youthall | toptalent):
python3 main.py --kaynak toptalent --pages 0

# Sadece staj ilanlarını tara:
python3 main.py --staj

# Kayıtlı aktif ilanları siteyi taramadan veritabanından listele:
python3 main.py --liste
python3 main.py --liste --kaynak toptalent --kategori "Bilgisayar & Yazılım"

# Süresi dolmuş (son 30 günde kapanan) ilanları görmek için:
python3 main.py --kapananlar

# Akıllı tempo nöbetçiyi başlat (gündüz 5 dk, gece 30 dk aralıkla yeni ilan yakalar):
python3 main.py --nobetci

# REST API sunucusunu başlat (tarayıcıda http://127.0.0.1:8000/docs):
python3 main.py --api

# Aynı Wi-Fi ağındaki telefon veya başka cihazdan erişmek için:
python3 main.py --api --host 0.0.0.0

# Otomatik regresyon testlerini çalıştır:
.venv/bin/pytest -v
```

---

##  Lisans
Bu proje geliştirme aşamasındadır. Tüm hakları saklıdır.
