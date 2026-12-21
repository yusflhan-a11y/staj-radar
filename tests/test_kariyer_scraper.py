import unittest
from unittest.mock import patch

from sqlalchemy.orm import sessionmaker

from src.db import JobRepository, create_db_engine, init_db
from src.scheduler import SUPPORTED_PLATFORMS, StajRadarWatcher, sync_state_key_for_platform
from src.scrapers.kariyer_scraper import KariyerScraper

LIST_PAGE_1_HTML = """
<!doctype html>
<html lang="tr">
<body>
  <a class="k-ad-card radius" data-test="ad-card-item"
     href="/is-ilani/electricfil-uzun-donem-muhasebe-stajyeri-4615167?ref=sponsored">
    <div class="card-top">
      <img data-test="company-image" src="https://img-kariyer.mncdn.com/logo1.png" />
      <span data-test="ad-card-title">Uzun Dönem Muhasebe Stajyeri</span>
      <span data-test="subtitle">Electricfil Ünifil Otomotiv San Ve Tic AŞ</span>
      <span data-test="location">İstanbul(Asya)</span>
      <span data-test="work-model">Hibrit</span>
    </div>
    <div class="card-footer-wrapper">
      <div data-test="mapped-badges"><span data-test="text">Tam zamanlı</span></div>
      <div data-test="ad-date"><span>1 saat</span></div>
    </div>
  </a>

  <a class="k-ad-card radius" data-test="ad-card-item"
     href="/is-ilani/tunca-siber-guvenlik-stajyeri-4610545">
    <div class="card-top">
      <img data-test="company-image" src="/relative-ignore.png" />
      <span data-test="ad-card-title">Siber Güvenlik Stajyeri</span>
      <span data-test="subtitle">Tunca Group Danışmanlık</span>
      <span data-test="location">Ankara +2</span>
      <span data-test="work-model">İş Yerinde</span>
    </div>
    <div class="card-footer-wrapper">
      <div data-test="ad-date"><span>2 gün</span></div>
    </div>
  </a>
</body>
</html>
"""

LIST_PAGE_2_DUPLICATE_ONLY_HTML = """
<!doctype html>
<html lang="tr">
<body>
  <a class="k-ad-card radius" data-test="ad-card-item"
     href="/is-ilani/electricfil-uzun-donem-muhasebe-stajyeri-4615167">
    <span data-test="ad-card-title">Uzun Dönem Muhasebe Stajyeri</span>
    <span data-test="subtitle">Electricfil Ünifil Otomotiv San Ve Tic AŞ</span>
  </a>
</body>
</html>
"""

DETAIL_HTML = """
<!doctype html>
<html lang="tr">
<head>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    "title": "Siber Güvenlik Stajyeri",
    "validThrough": "28.12.2026"
  }
  </script>
</head>
<body>
  <span data-test="company-location">Ankara, İstanbul(Avr.), İzmir</span>
  <span data-test="updated-date">3 saat önce yayınlandı</span>
  <div data-test="job-feature-list">
    <span data-test="job-feature-item">Hibrit</span>
    <span data-test="job-feature-item">Stajyer</span>
    <span data-test="job-feature-item">Bilgi Teknolojileri</span>
    <span data-test="job-feature-item">Yeni</span>
  </div>
  <div data-test="qualifications-and-job-description">
    <p>Siber güvenlik ve ağ izleme ekiplerinde uzun dönem staj imkânı sunuyoruz.</p>
    <p>SOC süreçlerinde aktif görev alacak öğrenciler arıyoruz.</p>
  </div>
  <div>
    <span data-test="alignment-list-title">• Eğitim Seviyesi</span>
    <span data-test="alignment-list-value">Üniversite(Öğrenci)</span>
    <span data-test="alignment-list-title">• Yabancı Dil</span>
    <span data-test="alignment-list-value">İngilizce(İyi)</span>
  </div>
</body>
</html>
"""


class TestKariyerScraper(unittest.TestCase):
    def test_location_work_model_and_job_type_normalization(self) -> None:
        loc, cities, has_extra = KariyerScraper._normalize_locations("İstanbul(Asya)")
        self.assertEqual(loc, "İstanbul (Anadolu)")
        self.assertEqual(cities, ["İstanbul"])
        self.assertFalse(has_extra)

        loc_avr, cities_avr, _ = KariyerScraper._normalize_locations("İstanbul(Avr.) (Beşiktaş)")
        self.assertEqual(loc_avr, "İstanbul (Avrupa)")
        self.assertEqual(cities_avr, ["İstanbul"])

        loc_plus, cities_plus, has_plus = KariyerScraper._normalize_locations("Ankara +2")
        self.assertEqual(loc_plus, "Ankara (+2)")
        self.assertEqual(cities_plus, ["Ankara"])
        self.assertTrue(has_plus)

        loc_il_daha, cities_il_daha, has_il_daha = KariyerScraper._normalize_locations(
            "İstanbul(Asya) +57 il daha"
        )
        self.assertEqual(loc_il_daha, "İstanbul (Anadolu) (+57)")
        self.assertEqual(cities_il_daha, ["İstanbul"])
        self.assertTrue(has_il_daha)

        self.assertEqual(KariyerScraper._normalize_work_model("İş Yerinde"), "Ofiste")
        self.assertEqual(KariyerScraper._normalize_work_model("Hibrit"), "Hibrit")
        self.assertEqual(KariyerScraper._normalize_work_model("Uzaktan"), "Uzaktan")
        self.assertEqual(KariyerScraper._normalize_job_type("Sürekli / Tam zamanlı"), "Tam Zamanlı")
        self.assertEqual(KariyerScraper._normalize_published_at("1 saat"), "1 saat önce")

    def test_parse_page_and_detail_page(self) -> None:
        scraper = KariyerScraper(fetch_details=False)
        cards = scraper._parse_page(LIST_PAGE_1_HTML)
        self.assertEqual(len(cards), 2)

        first = cards[0]
        self.assertEqual(
            str(first.job_url),
            "https://www.kariyer.net/is-ilani/electricfil-uzun-donem-muhasebe-stajyeri-4615167",
        )
        self.assertEqual(str(first.company_logo_url), "https://img-kariyer.mncdn.com/logo1.png")
        self.assertEqual(first.location, "İstanbul (Anadolu)")
        self.assertEqual(first.all_locations, ["İstanbul"])
        self.assertEqual(first.work_model, "Hibrit")
        self.assertEqual(first.job_type, "Tam Zamanlı")
        self.assertEqual(first.published_at, "1 saat önce")
        self.assertEqual(first.source_platform, "Kariyer.net")

        second = cards[1]
        self.assertIsNone(second.company_logo_url)
        self.assertEqual(second.location, "Ankara (+2)")
        self.assertEqual(second.job_type, "Stajyer")

        enriched = scraper._parse_detail_page(DETAIL_HTML, second)
        self.assertEqual(enriched.location, "Ankara, İstanbul, İzmir")
        self.assertEqual(enriched.all_locations, ["Ankara", "İstanbul", "İzmir"])
        self.assertEqual(enriched.work_model, "Hibrit")
        self.assertEqual(enriched.job_type, "Stajyer")
        self.assertEqual(enriched.source_department, "Bilgi Teknolojileri")
        self.assertEqual(enriched.published_at, "3 saat önce yayınlandı")
        self.assertEqual(enriched.application_deadline, "28.12.2026")
        self.assertIn("SOC süreçlerinde aktif görev", enriched.full_description or "")
        self.assertIn("Aday Kriterleri:", enriched.full_description or "")
        self.assertIn("Eğitim Seviyesi: Üniversite(Öğrenci)", enriched.full_description or "")

    def test_scrape_deduplicates_sponsored_cards_and_respects_known_urls(self) -> None:
        pages = {
            "https://www.kariyer.net/is-ilanlari/stajyer": LIST_PAGE_1_HTML,
            "https://www.kariyer.net/is-ilanlari/stajyer?cp=2": LIST_PAGE_2_DUPLICATE_ONLY_HTML,
            "https://www.kariyer.net/is-ilanlari/stajyer?cp=3": "<html></html>",
            "https://www.kariyer.net/is-ilani/tunca-siber-guvenlik-stajyeri-4610545": DETAIL_HTML,
        }

        known = {
            "https://www.kariyer.net/is-ilani/electricfil-uzun-donem-muhasebe-stajyeri-4615167"
        }
        scraper = KariyerScraper(
            max_pages=3,
            delay_seconds=0,
            detail_delay_seconds=0,
            fetch_details=True,
            known_urls=known,
        )
        fetched_urls = []

        def fake_fetch(url: str):
            fetched_urls.append(url)
            return pages.get(url)

        def fake_fetch_detail(url: str):
            fetched_urls.append(url)
            html = pages.get(url)
            return (html, 200) if html else (None, 404)

        with (
            patch.object(KariyerScraper, "fetch_page", side_effect=fake_fetch),
            patch.object(KariyerScraper, "_fetch_detail_page", side_effect=fake_fetch_detail),
        ):
            jobs = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].company_name, "Tunca Group Danışmanlık")
        self.assertEqual(jobs[0].source_department, "Bilgi Teknolojileri")
        # Sayfa 2 yalnızca bilinen/sponsorlu tekrar döndürdüğü için Sayfa 3'e geçmeden durmalı
        self.assertNotIn("https://www.kariyer.net/is-ilanlari/stajyer?cp=3", fetched_urls)
        # known_urls içindeki ilan için detay sayfası indirilmemeli
        self.assertNotIn(
            "https://www.kariyer.net/is-ilani/electricfil-uzun-donem-muhasebe-stajyeri-4615167",
            fetched_urls,
        )

    def test_scheduler_and_sync_key_support_kariyer(self) -> None:
        self.assertIn("Kariyer.net", SUPPORTED_PLATFORMS)
        self.assertEqual(sync_state_key_for_platform("Kariyer.net"), "kariyer_net_last_full_sync")

        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        repo = JobRepository(sessionmaker(bind=engine, autoflush=False, autocommit=False))
        watcher = StajRadarWatcher(repository=repo, platforms=("Kariyer.net",))
        scraper = watcher._build_scraper("Kariyer.net", max_pages=None)
        self.assertIsInstance(scraper, KariyerScraper)
        self.assertEqual(scraper.max_pages, 5)
        engine.dispose()

    def test_extract_closing_date_sources_and_priority(self) -> None:
        scraper = KariyerScraper(fetch_details=False, request_delay=0.0)
        base_job = scraper._parse_page(LIST_PAGE_1_HTML)[0]

        # 1. [closingdate] niteliği (JSON-LD yalnızca BreadcrumbList içeriyor)
        html_attr = """
        <html>
          <head>
            <script type="application/ld+json">
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": []}
            </script>
          </head>
          <body>
            <div closingdate="26.12.2026" class="job-container">
              <span style="display:none;">closingDate:30.12.2026</span>
            </div>
            <script>window.__NUXT__={closingDate:"31 Aralık 2026"};</script>
          </body>
        </html>
        """
        job_attr = scraper._parse_detail_page(html_attr, base_job)
        self.assertEqual(job_attr.application_deadline, "26.12.2026")

        # 2. Gizli span içindeki closingDate:DD.MM.YYYY (boş [closingdate] yok sayılır)
        html_span = """
        <html>
          <body>
            <div closingdate="" class="job-container"></div>
            <span style="display:none;" class="closing-date">closingDate:26.12.2026</span>
            <script>window.__NUXT__={closingDate:"29 Aralık 2026"};</script>
          </body>
        </html>
        """
        job_span = scraper._parse_detail_page(html_span, base_job)
        self.assertEqual(job_span.application_deadline, "26.12.2026")

        # 3. Nuxt SSR payload closingDate:"26 Aralık 2026"
        html_nuxt = """
        <html>
          <head>
            <script type="application/ld+json">
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": []}
            </script>
          </head>
          <body>
            <script>
              window.__NUXT__=(function(){return {closingDate:"", job:{closingDate:"26 Aralık 2026"}}}());
            </script>
          </body>
        </html>
        """
        job_nuxt = scraper._parse_detail_page(html_nuxt, base_job)
        self.assertEqual(job_nuxt.application_deadline, "26.12.2026")

        # 4. Görünür Türkçe metin fallback ("Son Başvuru: 15 Ocak 2027")
        html_tr_text = """
        <html>
          <body>
            <div class="job-meta">
              <p>Son Başvuru: 15 Ocak 2027 tarihinde sona erecektir.</p>
            </div>
          </body>
        </html>
        """
        job_tr_text = scraper._parse_detail_page(html_tr_text, base_job)
        self.assertEqual(job_tr_text.application_deadline, "15.01.2027")

        # 5. Yalnızca placeholder varsa ve JSON-LD validThrough da yoksa None kalmalı
        html_placeholder = """
        <html>
          <body>
            <div closingdate="-"></div>
            <script>window.__NUXT__={closingDate:"null"};</script>
          </body>
        </html>
        """
        job_none = scraper._parse_detail_page(html_placeholder, base_job)
        self.assertIsNone(job_none.application_deadline)

    def test_browser_headers_and_polite_delay_defaults(self) -> None:
        default_scraper = KariyerScraper()
        self.assertEqual(
            default_scraper.headers.get("Accept"),
            "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        )
        self.assertEqual(
            default_scraper.headers.get("Referer"),
            "https://www.kariyer.net/is-ilanlari/stajyer",
        )
        self.assertGreaterEqual(default_scraper.detail_delay_seconds, 1.2)
        self.assertEqual(default_scraper.delay_seconds, 1.2)
        self.assertEqual(default_scraper.request_delay, default_scraper.detail_delay_seconds)

        fast_scraper = KariyerScraper(request_delay=0.0)
        self.assertEqual(fast_scraper.delay_seconds, 0.0)
        self.assertEqual(fast_scraper.detail_delay_seconds, 0.0)
        self.assertEqual(fast_scraper.request_delay, 0.0)


if __name__ == "__main__":
    unittest.main()
