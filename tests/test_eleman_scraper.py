import unittest
from unittest.mock import patch

from src.models.job import RawJobListing
from src.scrapers.eleman_scraper import ElemanScraper

LIST_PAGE_1_HTML = """
<!doctype html>
<html lang="tr">
<body>
  <nav>
    <a href="/firma/is-ilani-ver">İlan Ver</a>
    <a href="/hakkimizda">Hakkımızda</a>
    <a href="#top">Yukarı</a>
  </nav>

  <div class="job-card">
    <img src="/uploads/logos/firma-a.png" alt="Logo" />
    <a href="/is-ilani/yazilim-gelistirme-stajyeri-i1001?ref=list">
      <h3>Yazılım Geliştirme Stajyeri</h3>
    </a>
    <span class="firma-adi">TeknoLab Bilişim A.Ş.</span>
    <span class="konum">İstanbul Anadolu</span>
    <span class="badge">Hibrit</span>
    <span class="tarih">2026-12-10</span>
  </div>

  <div class="job-card">
    <a href="https://www.eleman.net/is-ilani/kidemli-finans-muduru-i1002">
      <h3>Kıdemli Finans Müdürü</h3>
    </a>
    <span class="company-name">Mega Holding</span>
    <span class="location">İstanbul Avrupa</span>
  </div>

  <div class="job-card">
    <a href="/is-ilani/yetistirilmek-uzere-grafik-tasarim-i1003">
      <h3>Yetiştirilmek Üzere Grafik Tasarım Uzman Yardımcısı</h3>
    </a>
    <!-- Aynı ilana giden ikinci "İncele" bağlantısı tekilleştirilmeli -->
    <a href="/is-ilani/yetistirilmek-uzere-grafik-tasarim-i1003">İncele</a>
    <span class="firma">Kreatif Ajans</span>
    <span class="sehir">Ankara</span>
    <span class="badge">Uzaktan</span>
  </div>
</body>
</html>
"""

LIST_PAGE_2_DUPLICATE_HTML = """
<!doctype html>
<html lang="tr">
<body>
  <div class="job-card">
    <a href="/is-ilani/yazilim-gelistirme-stajyeri-i1001">
      <h3>Yazılım Geliştirme Stajyeri</h3>
    </a>
    <span class="firma-adi">TeknoLab Bilişim A.Ş.</span>
  </div>
</body>
</html>
"""

DETAIL_STAJ_HTML = """
<!doctype html>
<html lang="tr">
<head>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    "title": "Yazılım Geliştirme Stajyeri",
    "description": "&lt;p&gt;Python &amp; FastAPI projelerinde aktif görev alacak üniversite öğrencisi arıyoruz.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Haftada en az 3 gün devam edebilen&lt;/li&gt;&lt;li&gt;Git ve SQL temel bilgisine sahip adaylar başvurabilir.&lt;/li&gt;&lt;/ul&gt;",
    "datePosted": "2026-12-10T09:30:00+03:00",
    "validThrough": "2026-12-31",
    "employmentType": "INTERN",
    "hiringOrganization": {
      "@type": "Organization",
      "name": "TeknoLab Bilişim A.Ş.",
      "logo": "https://cdn.eleman.net/logos/teknolab.png"
    },
    "jobLocation": [
      {
        "@type": "Place",
        "address": {
          "@type": "PostalAddress",
          "addressRegion": "İstanbul Anadolu",
          "addressLocality": "Ümraniye"
        }
      },
      {
        "@type": "Place",
        "address": {
          "@type": "PostalAddress",
          "addressRegion": "İstanbul Avrupa",
          "addressLocality": "Beşiktaş"
        }
      }
    ]
  }
  </script>
</head>
<body>
  <ul class="job-badges">
    <li class="badge">Hibrit</li>
    <li class="badge">Stajyer</li>
  </ul>
</body>
</html>
"""

DETAIL_SENIOR_HTML = """
<!doctype html>
<html lang="tr">
<head>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    "title": "Kıdemli Finans Müdürü",
    "description": "<p>En az 10 yıl bütçe ve raporlama deneyimine sahip yönetici arıyoruz.</p>",
    "datePosted": "2026-12-08",
    "validThrough": "2026-12-28",
    "employmentType": "FULL_TIME",
    "hiringOrganization": {
      "@type": "Organization",
      "name": "Mega Holding",
      "logo": {"@type": "ImageObject", "url": "https://cdn.eleman.net/ignored-dict.png"}
    },
    "jobLocation": {
      "@type": "Place",
      "address": {
        "@type": "PostalAddress",
        "addressRegion": "İstanbul Avrupa",
        "addressLocality": "Şişli"
      }
    }
  }
  </script>
</head>
<body>
  <div class="meta">
    <span class="tag">Ofiste</span>
  </div>
</body>
</html>
"""

DETAIL_TRAINEE_HTML = """
<!doctype html>
<html lang="tr">
<head>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    "title": "Grafik Tasarım Uzman Yardımcısı",
    "description": "<p>Yeni mezun ve yetiştirilmek üzere Adobe Creative Cloud bilen ekip arkadaşı arıyoruz. Uzun paragraf ekleyerek kısa özetin 220 karakter sınırında kelime bölmeden temiz biçimde kısaltıldığını doğruluyoruz ve ikinci cümlenin taşmasını engelliyoruz.</p>",
    "datePosted": "2026-12-11",
    "employmentType": "PART_TIME",
    "hiringOrganization": {
      "@type": "Organization",
      "name": "Kreatif Ajans"
    },
    "jobLocation": {
      "@type": "Place",
      "address": {
        "@type": "PostalAddress",
        "addressRegion": "Ankara",
        "addressLocality": "Çankaya"
      }
    }
  }
  </script>
</head>
<body>
  <span class="chip">Uzaktan</span>
</body>
</html>
"""


class TestElemanScraper(unittest.TestCase):
    def test_constructor_and_pagination_urls(self) -> None:
        scraper = ElemanScraper()
        self.assertEqual(scraper.platform_name, "Eleman.net")
        self.assertEqual(scraper.base_url, "https://www.eleman.net")
        self.assertEqual(scraper.max_pages, 2)
        self.assertFalse(scraper.only_internships)
        self.assertTrue(scraper.fetch_details)
        self.assertEqual(scraper.request_delay, 0.5)

        self.assertEqual(
            ElemanScraper._page_url(scraper.start_url, 1),
            "https://www.eleman.net/is-ilanlari/stajyer",
        )
        self.assertEqual(
            ElemanScraper._page_url(scraper.start_url, 2),
            "https://www.eleman.net/is-ilanlari/stajyer?sayfa=2",
        )

    def test_job_url_filtering_and_listing_parse(self) -> None:
        scraper = ElemanScraper(fetch_details=False, request_delay=0.0)
        self.assertIsNone(
            ElemanScraper._clean_job_url("/firma/is-ilani-ver", scraper.base_url)
        )
        self.assertIsNone(
            ElemanScraper._clean_job_url("/hakkimizda", scraper.base_url)
        )
        self.assertEqual(
            ElemanScraper._clean_job_url("/is-ilani/test-staj-i555?utm=1", scraper.base_url),
            "https://www.eleman.net/is-ilani/test-staj-i555",
        )

        jobs = scraper._parse_page(LIST_PAGE_1_HTML)
        self.assertEqual(len(jobs), 3)

        first = jobs[0]
        self.assertEqual(
            str(first.job_url),
            "https://www.eleman.net/is-ilani/yazilim-gelistirme-stajyeri-i1001",
        )
        self.assertEqual(first.company_name, "TeknoLab Bilişim A.Ş.")
        self.assertEqual(
            str(first.company_logo_url),
            "https://www.eleman.net/uploads/logos/firma-a.png",
        )
        self.assertEqual(first.location, "İstanbul (Anadolu)")
        self.assertEqual(first.all_locations, ["İstanbul"])
        self.assertEqual(first.work_model, "Hibrit")
        self.assertEqual(first.published_at, "10.12.2026")
        self.assertEqual(first.source_platform, "Eleman.net")

    def test_parse_detail_page_jsonld_and_normalization(self) -> None:
        scraper = ElemanScraper(fetch_details=True, request_delay=0.0)
        cards = scraper._parse_page(LIST_PAGE_1_HTML)

        enriched_staj = scraper._parse_detail_page(DETAIL_STAJ_HTML, cards[0])
        self.assertEqual(enriched_staj.title, "Yazılım Geliştirme Stajyeri")
        self.assertEqual(enriched_staj.company_name, "TeknoLab Bilişim A.Ş.")
        self.assertEqual(
            str(enriched_staj.company_logo_url),
            "https://cdn.eleman.net/logos/teknolab.png",
        )
        self.assertEqual(enriched_staj.published_at, "10.12.2026")
        self.assertEqual(enriched_staj.application_deadline, "31.12.2026")
        self.assertEqual(enriched_staj.job_type, "Stajyer")
        self.assertEqual(enriched_staj.work_model, "Hibrit")
        self.assertEqual(enriched_staj.location, "İstanbul (Anadolu), İstanbul (Avrupa)")
        self.assertEqual(enriched_staj.all_locations, ["İstanbul"])
        self.assertIn("Python & FastAPI projelerinde", enriched_staj.full_description or "")
        self.assertNotIn("&lt;", enriched_staj.full_description or "")
        self.assertNotIn("<p>", enriched_staj.full_description or "")
        self.assertIsNotNone(enriched_staj.short_summary)

        enriched_senior = scraper._parse_detail_page(DETAIL_SENIOR_HTML, cards[1])
        self.assertIsNone(enriched_senior.company_logo_url)  # logo dict olduğu için yok sayılır
        self.assertEqual(enriched_senior.location, "İstanbul (Avrupa)")
        self.assertEqual(enriched_senior.all_locations, ["İstanbul"])
        self.assertEqual(enriched_senior.job_type, "Tam Zamanlı")
        self.assertEqual(enriched_senior.work_model, "Ofiste")
        self.assertEqual(enriched_senior.application_deadline, "28.12.2026")

        enriched_trainee = scraper._parse_detail_page(DETAIL_TRAINEE_HTML, cards[2])
        self.assertEqual(enriched_trainee.job_type, "Yarı Zamanlı")
        self.assertEqual(enriched_trainee.work_model, "Uzaktan")
        self.assertEqual(enriched_trainee.location, "Ankara")
        self.assertEqual(enriched_trainee.all_locations, ["Ankara"])
        self.assertIsNone(enriched_trainee.application_deadline)
        self.assertLessEqual(len(enriched_trainee.short_summary or ""), 225)

    def test_scrape_fetch_details_false_and_pagination_stop(self) -> None:
        pages = {
            "https://www.eleman.net/is-ilanlari/stajyer": LIST_PAGE_1_HTML,
            "https://www.eleman.net/is-ilanlari/stajyer?sayfa=2": LIST_PAGE_2_DUPLICATE_HTML,
            "https://www.eleman.net/is-ilanlari/stajyer?sayfa=3": "<html></html>",
        }
        fetched_urls = []

        def fake_fetch(url: str):
            fetched_urls.append(url)
            return pages.get(url)

        scraper = ElemanScraper(max_pages=3, fetch_details=False, request_delay=0.0)
        with patch.object(ElemanScraper, "fetch_page", side_effect=fake_fetch):
            jobs = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(jobs), 3)
        self.assertNotIn("https://www.eleman.net/is-ilanlari/stajyer?sayfa=3", fetched_urls)
        self.assertEqual(len(fetched_urls), 2)

    def test_scrape_only_internships_filters_senior_roles(self) -> None:
        pages = {
            "https://www.eleman.net/is-ilanlari/stajyer": LIST_PAGE_1_HTML,
            "https://www.eleman.net/is-ilanlari/stajyer?sayfa=2": "<html></html>",
            "https://www.eleman.net/is-ilani/yazilim-gelistirme-stajyeri-i1001": DETAIL_STAJ_HTML,
            "https://www.eleman.net/is-ilani/kidemli-finans-muduru-i1002": DETAIL_SENIOR_HTML,
            "https://www.eleman.net/is-ilani/yetistirilmek-uzere-grafik-tasarim-i1003": DETAIL_TRAINEE_HTML,
        }

        def fake_fetch(url: str):
            return pages.get(url)

        scraper = ElemanScraper(
            max_pages=2,
            only_internships=True,
            fetch_details=True,
            request_delay=0.0,
        )
        with patch.object(ElemanScraper, "fetch_page", side_effect=fake_fetch):
            jobs = scraper.scrape()

        titles = [j.title for j in jobs]
        self.assertIn("Yazılım Geliştirme Stajyeri", titles)
        self.assertIn("Grafik Tasarım Uzman Yardımcısı", titles)
        self.assertNotIn("Kıdemli Finans Müdürü", titles)
        self.assertEqual(len(jobs), 2)

    def test_job_location_address_list_unpacking(self) -> None:
        loc, cities = ElemanScraper._extract_locations_from_jsonld(
            {
                "@type": "Place",
                "address": [
                    {
                        "@type": "PostalAddress",
                        "addressRegion": "İstanbul",
                        "addressLocality": "İstanbul Anadolu,Ümraniye",
                    },
                    {
                        "@type": "PostalAddress",
                        "addressRegion": "Kocaeli",
                        "addressLocality": "Kocaeli,Gebze",
                    },
                ],
            }
        )
        self.assertEqual(loc, "İstanbul (Anadolu), Kocaeli")
        self.assertEqual(cities, ["İstanbul", "Kocaeli"])

    def test_only_internships_rejects_experienced_craftsman_roles(self) -> None:
        usta_job = ElemanScraper(request_delay=0.0)._parse_detail_page(
            """
            <html><head><script type="application/ld+json">
            {
              "@type": "JobPosting",
              "title": "Elektrik Ustası / Kalfa",
              "description": "Deneyimli elektrik usta ve kalfalarını arıyoruz. Uygun niteliklere sahip adaylar başvurabilir.",
              "employmentType": "Tam Zamanlı",
              "hiringOrganization": {"name": "Tim Grup Elektrik"}
            }
            </script></head><body></body></html>
            """,
            RawJobListing(
                title="Elektrik Ustası / Kalfa",
                company_name="Tim Grup Elektrik",
                job_url="https://www.eleman.net/is-ilani/elektrik-ustasi-kalfa-i4807793",
                source_platform="Eleman.net",
            ),
        )
        self.assertFalse(ElemanScraper._matches_internship_filter(usta_job))


if __name__ == "__main__":
    unittest.main()
