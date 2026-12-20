import json
import unittest
from unittest.mock import patch

from src.scrapers.koc_scraper import KocKariyerimScraper

UUID_1 = "11111111-2222-3333-4444-555555555551"
UUID_2 = "11111111-2222-3333-4444-555555555552"
UUID_3 = "11111111-2222-3333-4444-555555555553"
UUID_4 = "11111111-2222-3333-4444-555555555554"
UUID_5 = "11111111-2222-3333-4444-555555555555"
UUID_6 = "11111111-2222-3333-4444-555555555556"
UUID_7 = "11111111-2222-3333-4444-555555555557"

STAJ_PAGE_1_HTML = f"""<!doctype html>
<html lang="tr">
<body>
  <a href="/jobAd/list?jobAdWorkingStatuses=4">Staj İlanları</a>
  <div class="job-card">
    <a href="/jobAd/arCelik-yazilim-stajyeri/{UUID_1}?ref=list">
      <h3>Yazılım Geliştirme Stajyeri</h3>
    </a>
    <span class="location">İstanbul(Asya) / Türkiye</span>
  </div>
  <div class="job-card">
    <a href="/jobAd/tupras-muhendislik-staji/{UUID_2}">
      <h3>Senior Engineering Manager</h3>
    </a>
    <span class="company-name">Tüpraş</span>
    <span class="location">Kocaeli / Türkiye</span>
  </div>
</body>
</html>
"""

STAJ_PAGE_2_HTML = f"""<!doctype html>
<html lang="tr">
<body>
  <div class="job-card">
    <a href="/jobAd/ford-otosan-veri-bilimi-intern/{UUID_3}">
      <h3>Data Science Intern</h3>
    </a>
    <span class="company-name">Ford Otosan</span>
    <span class="location">İstanbul Avrupa, Türkiye</span>
  </div>
</body>
</html>
"""

STAJ_EMPTY_PAGE_HTML = """<!doctype html><html lang="tr"><body><p>Sonuç bulunamadı</p></body></html>"""

NEW_GRAD_PAGE_1_HTML = f"""<!doctype html>
<html lang="tr">
<body>
  <!-- Sayfa 1'de daha önce görülen ilan (tekrar) -->
  <div class="job-card">
    <a href="/jobAd/arCelik-yazilim-stajyeri/{UUID_1}">
      <h3>Yazılım Geliştirme Stajyeri</h3>
    </a>
    <span class="location">İstanbul(Asya) / Türkiye</span>
  </div>
  <div class="job-card">
    <a href="/jobAd/tofas-yeni-mezun/{UUID_4}">
      <h3>Yeni Mezun Üretim Mühendisi</h3>
    </a>
    <span class="company-name">Tofaş</span>
    <span class="location">Bursa / Türkiye</span>
  </div>
  <!-- Elenmesi gerekenler -->
  <div class="job-card">
    <a href="/jobAd/aygaz-it-specialist/{UUID_5}">
      <h3>IT Specialist</h3>
    </a>
    <span class="company-name">Aygaz</span>
    <span class="location">İstanbul / Türkiye</span>
  </div>
</body>
</html>
"""

ASSISTANT_PAGE_1_HTML = f"""<!doctype html>
<html lang="tr">
<body>
  <div class="job-card">
    <a href="/jobAd/yapikredi-uzman-yardimcisi/{UUID_6}">
      <h3>Dijital Bankacılık Uzman Yardımcısı</h3>
    </a>
    <span class="company-name">Yapı Kredi</span>
    <span class="location">İstanbul Asya, Türkiye</span>
  </div>
  <div class="job-card">
    <a href="/jobAd/otokoc-specialist-assistant/{UUID_7}">
      <h3>IT Specialist Assistant - Yeni Mezun</h3>
    </a>
    <span class="company-name">Otokoç</span>
    <span class="location">İstanbul Avrupa / Türkiye</span>
  </div>
</body>
</html>
"""

DETAIL_ARCELIK_HTML = (
    "<!doctype html><html lang='tr'><head>"
    '<script type="application/ld+json">'
    + json.dumps(
        {
            "@context": "https://schema.org/",
            "@type": "JobPosting",
            "title": "Uzun Dönem Yazılım Geliştirme Stajyeri",
            "description": "<p>Arçelik AR-GE merkezinde hibrit yazılım stajı.</p>",
            "datePosted": "2026-12-05T09:00:00+03:00",
            "validThrough": "2027-01-15T23:59:59+03:00",
            "hiringOrganization": {
                "@type": "Organization",
                "name": "Arçelik A.Ş.",
                "logo": "https://www.kockariyerim.com/logos/arcelik.png",
            },
        },
        ensure_ascii=False,
    )
    + "</script></head><body>"
    "<main>"
    "<h1>Uzun Dönem Yazılım Geliştirme Stajyeri</h1>"
    '<div class="company-name">Arçelik A.Ş.</div>'
    '<div class="job-description">Arçelik AR-GE merkezinde hibrit çalışma düzeni ile uzun dönem yazılım geliştirme stajı. '
    "Üniversitelerin 3. ve 4. sınıf öğrencileri başvurabilir.</div>"
    "</main></body></html>"
)


class TestKocKariyerimScraper(unittest.TestCase):
    def test_queries_pagination_filtering_and_normalization(self):
        scraper = KocKariyerimScraper(
            max_pages=2,
            only_internships=False,
            fetch_details=False,
            request_delay=0,
        )
        visited_urls = []

        def fake_fetch(url: str):
            visited_urls.append(url)
            if url == "https://www.kockariyerim.com/jobAd/list?jobAdWorkingStatuses=4":
                return STAJ_PAGE_1_HTML
            if url == "https://www.kockariyerim.com/jobAd/list?jobAdWorkingStatuses=4&pageIndex=2":
                return STAJ_PAGE_2_HTML
            if url == "https://www.kockariyerim.com/jobAd/list?search=yeni+mezun":
                return NEW_GRAD_PAGE_1_HTML
            if url == "https://www.kockariyerim.com/jobAd/list?search=yeni+mezun&pageIndex=2":
                return STAJ_EMPTY_PAGE_HTML
            if url == "https://www.kockariyerim.com/jobAd/list?search=uzman+yard%C4%B1mc%C4%B1s%C4%B1":
                return ASSISTANT_PAGE_1_HTML
            if url == "https://www.kockariyerim.com/jobAd/list?search=uzman+yard%C4%B1mc%C4%B1s%C4%B1&pageIndex=2":
                return STAJ_EMPTY_PAGE_HTML
            return None

        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertIn(
            "https://www.kockariyerim.com/jobAd/list?jobAdWorkingStatuses=4",
            visited_urls,
        )
        self.assertIn(
            "https://www.kockariyerim.com/jobAd/list?jobAdWorkingStatuses=4&pageIndex=2",
            visited_urls,
        )
        self.assertIn(
            "https://www.kockariyerim.com/jobAd/list?search=yeni+mezun",
            visited_urls,
        )
        self.assertIn(
            "https://www.kockariyerim.com/jobAd/list?search=uzman+yard%C4%B1mc%C4%B1s%C4%B1",
            visited_urls,
        )

        # /jobAd/list hariç, Senior Manager (UUID_2) ve IT Specialist (UUID_5) elenmeli
        self.assertEqual(len(results), 5)
        by_url = {str(job.job_url): job for job in results}

        arcelik = by_url[f"https://www.kockariyerim.com/jobAd/arCelik-yazilim-stajyeri/{UUID_1}"]
        self.assertEqual(arcelik.company_name, "Arçelik")
        self.assertEqual(arcelik.location, "İstanbul (Anadolu)")
        self.assertEqual(arcelik.all_locations, ["İstanbul"])
        self.assertNotIn("Asya", arcelik.location)
        self.assertEqual(arcelik.job_type, "Stajyer")
        self.assertEqual(arcelik.source_platform, "Koç Kariyerim")

        ford = by_url[f"https://www.kockariyerim.com/jobAd/ford-otosan-veri-bilimi-intern/{UUID_3}"]
        self.assertEqual(ford.company_name, "Ford Otosan")
        self.assertEqual(ford.location, "İstanbul (Avrupa)")

        tofas = by_url[f"https://www.kockariyerim.com/jobAd/tofas-yeni-mezun/{UUID_4}"]
        self.assertEqual(tofas.company_name, "Tofaş")
        self.assertEqual(tofas.location, "Bursa")

        yk = by_url[f"https://www.kockariyerim.com/jobAd/yapikredi-uzman-yardimcisi/{UUID_6}"]
        self.assertEqual(yk.location, "İstanbul (Anadolu)")
        self.assertNotIn("Asya", yk.location)

        otokoc = by_url[f"https://www.kockariyerim.com/jobAd/otokoc-specialist-assistant/{UUID_7}"]
        self.assertEqual(otokoc.company_name, "Otokoç")
        self.assertEqual(otokoc.location, "İstanbul (Avrupa)")

        self.assertNotIn(f"https://www.kockariyerim.com/jobAd/tupras-muhendislik-staji/{UUID_2}", by_url)
        self.assertNotIn(f"https://www.kockariyerim.com/jobAd/aygaz-it-specialist/{UUID_5}", by_url)

    def test_only_internships_skips_extra_queries(self):
        scraper = KocKariyerimScraper(
            max_pages=2,
            only_internships=True,
            fetch_details=False,
            request_delay=0,
        )
        visited = []

        def fake_fetch(url: str):
            visited.append(url)
            if url.endswith("pageIndex=2"):
                return STAJ_EMPTY_PAGE_HTML
            return STAJ_PAGE_1_HTML

        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertTrue(all("jobAdWorkingStatuses=4" in u for u in visited))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].title, "Yazılım Geliştirme Stajyeri")

    def test_detail_enrichment_and_known_urls(self):
        known = {f"https://www.kockariyerim.com/jobAd/ford-otosan-veri-bilimi-intern/{UUID_3}"}
        scraper = KocKariyerimScraper(
            max_pages=2,
            only_internships=True,
            fetch_details=True,
            request_delay=0,
            known_urls=known,
        )
        fetched = []

        def fake_fetch(url: str):
            fetched.append(url)
            if url == "https://www.kockariyerim.com/jobAd/list?jobAdWorkingStatuses=4":
                return STAJ_PAGE_1_HTML
            if url == "https://www.kockariyerim.com/jobAd/list?jobAdWorkingStatuses=4&pageIndex=2":
                return STAJ_PAGE_2_HTML
            if url.endswith(UUID_1):
                return DETAIL_ARCELIK_HTML
            return None

        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(results), 1)
        job = results[0]
        self.assertEqual(job.title, "Uzun Dönem Yazılım Geliştirme Stajyeri")
        self.assertEqual(job.company_name, "Arçelik A.Ş.")
        self.assertEqual(job.work_model, "Hibrit")
        self.assertEqual(job.job_type, "Stajyer")
        self.assertEqual(job.published_at, "05.12.2026")
        self.assertEqual(job.application_deadline, "15.01.2027")
        self.assertEqual(str(job.company_logo_url), "https://www.kockariyerim.com/logos/arcelik.png")
        self.assertIn("AR-GE", job.full_description or "")
        self.assertIsNotNone(job.short_summary)
        self.assertNotIn(
            f"https://www.kockariyerim.com/jobAd/ford-otosan-veri-bilimi-intern/{UUID_3}",
            fetched,
        )

    def test_failed_listing_sets_last_scrape_completed_false(self):
        scraper = KocKariyerimScraper(max_pages=1, only_internships=True, fetch_details=False, request_delay=0)
        with patch.object(scraper, "fetch_page", return_value=None):
            results = scraper.scrape()

        self.assertEqual(results, [])
        self.assertFalse(scraper.last_scrape_completed)

    def test_strict_title_filter_edge_cases(self):
        scraper = KocKariyerimScraper(max_pages=1, only_internships=False, fetch_details=False, request_delay=0)
        self.assertTrue(scraper._is_eligible_title("Pazarlama Stajyeri"))
        self.assertTrue(scraper._is_eligible_title("Stajyer - IT Specialist"))
        self.assertTrue(scraper._is_eligible_title("Software Engineer Intern"))
        self.assertTrue(scraper._is_eligible_title("Working Student - Data"))
        self.assertTrue(scraper._is_eligible_title("Jr. Frontend Developer"))
        self.assertTrue(scraper._is_eligible_title("Genç Yetenek Programı"))
        self.assertTrue(scraper._is_eligible_title("Müfettiş Yardımcısı"))
        self.assertTrue(scraper._is_eligible_title("Management Trainee (MT)"))
        self.assertTrue(scraper._is_eligible_title("Yetiştirilmek Üzere Mühendis"))
        self.assertTrue(scraper._is_eligible_title("Yeni Mezun IT Specialist"))
        self.assertTrue(scraper._is_eligible_title("Aday Mühendis"))

        self.assertFalse(scraper._is_eligible_title("IT Specialist"))
        self.assertFalse(scraper._is_eligible_title("Kıdemli Yazılım Uzmanı"))
        self.assertFalse(scraper._is_eligible_title("Team Leader"))
        self.assertFalse(scraper._is_eligible_title("Marketing Director"))
        self.assertFalse(scraper._is_eligible_title("Genel Müdür"))
        self.assertFalse(scraper._is_eligible_title("Solutions Architect"))
        self.assertFalse(scraper._is_eligible_title("Principal Engineer"))
        self.assertFalse(scraper._is_eligible_title("Yönetici"))
        self.assertFalse(scraper._is_eligible_title("Muhasebe Uzmanı"))


if __name__ == "__main__":
    unittest.main()
