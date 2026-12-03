#  Staj Radar - İş ve Staj İlanı Veri Toplama Motoru

**Staj Radar**, Youthall, Kariyer.net ve LinkedIn gibi popüler platformlardaki iş ve staj ilanlarını otomatik olarak toplayan, verileri temizleyip üniversite bölümlerine göre kategorize eden ve mobil/masaüstü uygulamalara veri sağlayan **modüler Python arka plan (backend) sistemidir**.

---

##  Projenin Amacı

Öğrencilerin ve yeni mezunların kendilerine en uygun staj ve iş fırsatlarını tek bir platform üzerinden, kendi bölümlerine ve ilgi alanlarına göre ayrıştırılmış olarak bulabilmelerini sağlamak amacıyla kararlı, hataya dayanıklı ve ölçeklenebilir bir veri altyapısı sunar.

---

##  Mimari ve Öne Çıkan Özellikler

* **Modüler Scraper Mimarisi (`BaseScraper`)**: Yeni platformların (Toptalent vb.) sisteme kolayca entegre edilmesini sağlayan genişletilebilir yapı.
* **Tip Güvenliği ve Doğrulama (`Pydantic v2`)**: Sitelere erişilerek çekilen verilerin standart kalıplardan geçirilerek doğrulanması.
* **Dinamik İçerik ve Anti-Bot Desteği (`Playwright` & `Stealth`)**: Sonsuz kaydırma (infinite scroll) ve bot koruma sistemlerine takılmayan tarayıcı otomasyonu.
* **ETL Pipeline (Temizleme & Tekilleştirme)**:
  * HTML etiketlerini ve gereksiz karakterleri temizleme.
  * Mükerrer (duplicate) ilanları otomatik engelleme.
  * İlan açıklamalarından ilgili üniversite bölümünü (Bilgisayar Müh., Endüstri Müh., Pazarlama vb.) otomatik tespit etme.
* **Kalıcı Depolama (`PostgreSQL` & `SQLAlchemy 2.0 ORM`)**: Güvenli `UPSERT` işlemleriyle güncel tutulan veri havuzu.

---

##  Her İlanda Toplanan Bilgiler

İlanlardan toplanan her veri veritabanındaki `jobs` tablosuna aşağıdaki sütunlarla kaydedilir. İlan sahibinin girmediği metin alanlarına otomatik olarak **`Bilinmiyor`** yazılır:

| # | Alan Adı | Ne İçerir? | Veri Yoksa |
|---|----------|------------|------------|
| 1 | **İlan Başlığı** (`title`) | Pozisyon veya program adı | *(Zorunlu)* |
| 2 | **Şirket Adı** (`company_name`) | İlanı açan şirket | *(Zorunlu)* |
| 3 | **Başvuru Linki** (`job_url`) | Orijinal başvuru sayfası | *(Zorunlu)* |
| 4 | **Şirket Logosu** (`company_logo_url`) | Şirket logosunun resim adresi | Boş kalır |
| 5 | **Şehir / Lokasyon** (`location`) | İstanbul, Ankara, Tüm Türkiye vb. | `Bilinmiyor` |
| 6 | **Çalışma Şekli** (`work_model`) | Ofiste, Hibrit, Uzaktan | `Bilinmiyor` |
| 7 | **İlan Türü** (`job_type`) | Stajyer, Tam Zamanlı, Yarı Zamanlı, Gönüllü vb. | `Bilinmiyor` |
| 8 | **Kısa Özet** (`short_summary`) | İlan kartında görünecek 1–2 cümlelik özet | `Bilinmiyor` |
| 9 | **Tam Açıklama** (`full_description`) | Detay sayfasındaki tüm ilan metni | `Bilinmiyor` |
| 10 | **Yayınlanma Tarihi** (`published_at`) | İlanın siteye eklendiği tarih | `Bilinmiyor` |
| 11 | **Son Başvuru Tarihi** (`application_deadline`) | Başvuruların kapanacağı tarih | `Bilinmiyor` |
| 12 | **Kaynak Departman** (`source_department`) | Sitenin kendi yazdığı departman etiketi | `Bilinmiyor` |
| 13 | **Görünen Bölüm** (`department_category`) | İlan kartında görünen ana bölüm etiketi | `Genel / Çok Disiplinli` |
| 14 | **Uygun Tüm Bölümler** (`eligible_departments`) | Arka planda filtreleme için uygun tüm bölümler | `Genel / Çok Disiplinli` |
| 15 | **Kaynak Platform** (`source_platform`) | İlanın çekildiği site (ör. `Youthall`) | *(Zorunlu)* |
| 16 | **Durum** (`is_active`) | Başvuruya açık mı (`Aktif`) yoksa süresi doldu mu (`Pasif`) | *(Otomatik)* |
| 17 | **Çekilme Zamanı** (`scraped_at`) | Botun ilanı en son okuduğu tarih/saat | *(Otomatik)* |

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
# İlanları çek, temizle, kategorize et ve veritabanına kaydet:
python3 main.py

# Sadece staj ilanlarını tara:
python3 main.py --staj

# Kayıtlı aktif ilanları siteyi taramadan veritabanından listele:
python3 main.py --liste
python3 main.py --liste --kategori "Bilgisayar & Yazılım"

# Süresi dolmuş (son 30 günde kapanan) ilanları görmek için:
python3 main.py --kapananlar

# Akıllı tempo nöbetçiyi başlat (gündüz 5 dk, gece 30 dk aralıkla yeni ilan yakalar):
python3 main.py --nobetci
```

---

##  Lisans
Bu proje geliştirme aşamasındadır. Tüm hakları saklıdır.
