import json
import unittest
from unittest.mock import patch

from src.scrapers.thy_scraper import ThyScraper

THY_LISTING_HTML = """<!doctype html>
<html lang="tr">
<body>
  <div class="job-grid">
    <!-- Çoklu anchor aynı jobpostings/ URL'sine işaret eder -->
    <div class="job-card">
      <a href="https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi?utm_source=web#top">
        Take-Off 101 - Yaz Dönemi Staj Programı
      </a>
      <a href="https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi?ref=list">
        Yarı Zamanlı Çalışma Programı
      </a>
      <a href="https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi">
        İstanbul, Türkiye
      </a>
      <a href="https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi">
        Başvur
      </a>
    </div>

    <div class="job-card">
      <a href="https://jobs.turkishairlines.com/en/jobpostings/take-off-cadet-2026?source=home">
        Take-Off Cadet
      </a>
      <a href="https://jobs.turkishairlines.com/en/jobpostings/take-off-cadet-2026">
        İstanbul Asya, Türkiye
      </a>
    </div>

    <div class="job-card">
      <a href="https://jobs.turkishairlines.com/de/jobpostings/ausbildungsprogramm-frankfurt">
        Ausbildungsprogramm Luftverkehrskaufleute
      </a>
      <a href="https://jobs.turkishairlines.com/de/jobpostings/ausbildungsprogramm-frankfurt">
        Almanya
      </a>
    </div>

    <div class="job-card">
      <a href="https://jobs.turkishairlines.com/fr/jobpostings/apprentissage-paris">
        Alternance / Apprentissage Commercial
      </a>
      <a href="https://jobs.turkishairlines.com/fr/jobpostings/apprentissage-paris">
        Fransa
      </a>
    </div>

    <div class="job-card">
      <a href="https://jobs.turkishairlines.com/tr/jobpostings/yeni-mezun-veri-analisti">
        Yeni Mezun Veri Analisti
      </a>
      <a href="https://jobs.turkishairlines.com/tr/jobpostings/yeni-mezun-veri-analisti">
        İstanbul Avrupa, Türkiye
      </a>
    </div>

    <!-- Elenmesi gereken ilanlar -->
    <div class="job-card">
      <a href="https://jobs.turkishairlines.com/tr/jobpostings/engelli-calisan-kadrosu">
        Engelli Çalışan Kadrosu
      </a>
      <a href="https://jobs.turkishairlines.com/tr/jobpostings/engelli-calisan-kadrosu">
        İstanbul, Türkiye
      </a>
    </div>

    <div class="job-card">
      <a href="https://jobs.turkishairlines.com/tr/jobpostings/senior-captain-b777">
        Senior Captain B777
      </a>
      <a href="https://jobs.turkishairlines.com/tr/jobpostings/senior-captain-b777">
        İstanbul, Türkiye
      </a>
    </div>

    <div class="job-card">
      <a href="https://jobs.turkishairlines.com/tr/jobpostings/yazilim-muduru">
        Yazılım Müdürü
      </a>
      <a href="https://jobs.turkishairlines.com/tr/jobpostings/yazilim-muduru">
        İstanbul, Türkiye
      </a>
    </div>

    <!-- jobpostings/ içermeyen gürültü link -->
    <a href="https://careers.turkishairlines.com/hakkimizda">Hakkımızda</a>
  </div>
</body>
</html>
"""

THY_HOME_HTML = """<!doctype html>
<html lang="tr">
<body>
  <div class="featured">
    <a href="https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi">
      Take-Off 101 - Yaz Dönemi Staj Programı
    </a>
    <a href="https://jobs.turkishairlines.com/de/jobpostings/student-operations-vienna">
      Operations Trainee Program
    </a>
    <span class="loc">Avusturya</span>
  </div>
</body>
</html>
"""

SPA_SHELL_HTML = """<!doctype html>
<html><head><title>THY Take-Off</title></head>
<body><noscript>You need to enable JavaScript to run this app.</noscript><div id="root"></div></body>
</html>
"""

JSONLD_DETAIL_HTML = (
    "<!doctype html><html lang='tr'><head>"
    '<script type="application/ld+json">'
    + json.dumps(
        {
            "@context": "https://schema.org/",
            "@type": "JobPosting",
            "title": "Yeni Mezun Veri Analisti",
            "description": "<p>THY veri bilimi ekibinde hibrit çalışma fırsatı.</p>",
            "datePosted": "2026-12-01T10:00:00+03:00",
            "validThrough": "2026-12-31T23:59:59+03:00",
            "hiringOrganization": {
                "@type": "Organization",
                "name": "Türk Hava Yolları",
                "logo": "https://careers.turkishairlines.com/logo.png",
            },
            "jobLocation": {
                "@type": "Place",
                "address": {
                    "@type": "PostalAddress",
                    "addressLocality": "İstanbul Asya",
                    "addressCountry": "Türkiye",
                },
            },
        },
        ensure_ascii=False,
    )
    + "</script></head><body><main><p>Hibrit çalışma düzeni uygulanmaktadır. "
    "Son Başvuru Tarihi: 31 Aralık 2026. Detaylı değerlendirme süreci uygulanır.</p></main></body></html>"
)


class TestThyScraper(unittest.TestCase):
    def test_multi_link_merge_filtering_and_normalization(self):
        scraper = ThyScraper(max_pages=1, only_internships=False, fetch_details=False, request_delay=0)

        with patch.object(scraper, "fetch_page", return_value=THY_LISTING_HTML) as mock_fetch:
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        mock_fetch.assert_called_once_with("https://careers.turkishairlines.com/acik-pozisyonlar")
        self.assertEqual(len(results), 5)

        by_url = {str(job.job_url): job for job in results}
        takeoff_101 = by_url["https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi"]
        self.assertEqual(takeoff_101.title, "Take-Off 101 - Yaz Dönemi Staj Programı")
        self.assertEqual(takeoff_101.company_name, "Türk Hava Yolları")
        self.assertEqual(takeoff_101.location, "İstanbul")
        self.assertEqual(takeoff_101.all_locations, ["İstanbul"])
        self.assertEqual(takeoff_101.job_type, "Stajyer")
        self.assertEqual(takeoff_101.work_model, "Ofiste")
        self.assertEqual(takeoff_101.source_department, "Yarı Zamanlı Çalışma Programı")
        self.assertEqual(takeoff_101.source_platform, "THY Kariyer")

        cadet = by_url["https://jobs.turkishairlines.com/en/jobpostings/take-off-cadet-2026"]
        self.assertEqual(cadet.job_type, "Genç Yetenek Programı")
        self.assertEqual(cadet.location, "İstanbul (Anadolu)")
        self.assertEqual(cadet.all_locations, ["İstanbul"])
        self.assertNotIn("Asya", cadet.location)

        ausbildung = by_url["https://jobs.turkishairlines.com/de/jobpostings/ausbildungsprogramm-frankfurt"]
        self.assertEqual(ausbildung.job_type, "Stajyer")
        self.assertEqual(ausbildung.location, "Almanya")

        apprentissage = by_url["https://jobs.turkishairlines.com/fr/jobpostings/apprentissage-paris"]
        self.assertEqual(apprentissage.job_type, "Stajyer")
        self.assertEqual(apprentissage.location, "Fransa")

        new_grad = by_url["https://jobs.turkishairlines.com/tr/jobpostings/yeni-mezun-veri-analisti"]
        self.assertEqual(new_grad.job_type, "Genç Yetenek Programı")
        self.assertEqual(new_grad.location, "İstanbul (Avrupa)")
        self.assertEqual(new_grad.all_locations, ["İstanbul"])

    def test_only_internships_filter(self):
        scraper = ThyScraper(max_pages=1, only_internships=True, fetch_details=False, request_delay=0)

        with patch.object(scraper, "fetch_page", return_value=THY_LISTING_HTML):
            results = scraper.scrape()

        urls = {str(job.job_url) for job in results}
        self.assertEqual(
            urls,
            {
                "https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi",
                "https://jobs.turkishairlines.com/de/jobpostings/ausbildungsprogramm-frankfurt",
                "https://jobs.turkishairlines.com/fr/jobpostings/apprentissage-paris",
            },
        )

    def test_max_pages_2_fetches_home_and_deduplicates(self):
        scraper = ThyScraper(max_pages=2, only_internships=False, fetch_details=False, request_delay=0)

        def fake_fetch(url: str):
            if url == "https://careers.turkishairlines.com/acik-pozisyonlar":
                return THY_LISTING_HTML
            if url == "https://careers.turkishairlines.com/":
                return THY_HOME_HTML
            return None

        with patch.object(scraper, "fetch_page", side_effect=fake_fetch) as mock_fetch:
            results = scraper.scrape()

        self.assertEqual(mock_fetch.call_count, 2)
        self.assertTrue(scraper.last_scrape_completed)
        urls = [str(job.job_url) for job in results]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertIn(
            "https://jobs.turkishairlines.com/de/jobpostings/student-operations-vienna",
            urls,
        )

    def test_spa_detail_fallback_and_jsonld_enrichment(self):
        scraper = ThyScraper(max_pages=1, only_internships=False, fetch_details=True, request_delay=0)

        def fake_fetch(url: str):
            if url == "https://careers.turkishairlines.com/acik-pozisyonlar":
                return THY_LISTING_HTML
            if url.endswith("take-off-101-yaz-donemi"):
                return SPA_SHELL_HTML
            if url.endswith("yeni-mezun-veri-analisti"):
                return JSONLD_DETAIL_HTML
            return None

        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        by_url = {str(job.job_url): job for job in results}
        takeoff = by_url["https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi"]
        self.assertEqual(takeoff.title, "Take-Off 101 - Yaz Dönemi Staj Programı")
        self.assertIsNone(takeoff.full_description)
        self.assertEqual(takeoff.location, "İstanbul")

        new_grad = by_url["https://jobs.turkishairlines.com/tr/jobpostings/yeni-mezun-veri-analisti"]
        self.assertIn("hibrit çalışma", new_grad.full_description or "")
        self.assertEqual(new_grad.published_at, "01.12.2026")
        self.assertEqual(new_grad.application_deadline, "31.12.2026")
        self.assertEqual(new_grad.work_model, "Hibrit")
        self.assertEqual(new_grad.location, "İstanbul (Anadolu)")
        self.assertNotIn("Asya", new_grad.location)
        self.assertEqual(str(new_grad.company_logo_url), "https://careers.turkishairlines.com/logo.png")

    def test_spa_footer_boilerplate_is_ignored_and_fallback_summary_built(self):
        footer_only_html = """
        <html><body>
          <main>
            <p>Turkish Technology © 2026 Tüm hakları saklıdır. Aydınlatma Metni Çerez Politikası</p>
          </main>
        </body></html>
        """
        scraper = ThyScraper(max_pages=1, only_internships=False, fetch_details=True, request_delay=0)

        def fake_fetch(url: str):
            if url == "https://careers.turkishairlines.com/acik-pozisyonlar":
                return THY_LISTING_HTML
            if url.endswith("take-off-101-yaz-donemi"):
                return footer_only_html
            return None

        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        by_url = {str(job.job_url): job for job in results}
        takeoff = by_url["https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi"]
        self.assertNotIn("Turkish Technology", takeoff.short_summary or "")
        self.assertIn("Türk Hava Yolları", takeoff.short_summary or "")
        self.assertIn("Take-Off 101", takeoff.short_summary or "")
        self.assertIsNone(takeoff.full_description)

    def test_known_urls_and_failed_listing_sets_incomplete(self):
        known = {
            "https://takeoff.turkishairlines.com/jobpostings/take-off-101-yaz-donemi",
            "https://jobs.turkishairlines.com/en/jobpostings/take-off-cadet-2026",
        }
        scraper = ThyScraper(
            max_pages=1,
            only_internships=False,
            fetch_details=True,
            request_delay=0,
            known_urls=known,
        )

        fetched = []

        def fake_fetch(url: str):
            fetched.append(url)
            if url == "https://careers.turkishairlines.com/acik-pozisyonlar":
                return THY_LISTING_HTML
            return SPA_SHELL_HTML

        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        urls = {str(job.job_url) for job in results}
        self.assertTrue(urls.isdisjoint(known))
        for k in known:
            self.assertNotIn(k, fetched)

        failing_scraper = ThyScraper(max_pages=1, fetch_details=False, request_delay=0)
        with patch.object(failing_scraper, "fetch_page", return_value=None):
            empty = failing_scraper.scrape()

        self.assertEqual(empty, [])
        self.assertFalse(failing_scraper.last_scrape_completed)


if __name__ == "__main__":
    unittest.main()
