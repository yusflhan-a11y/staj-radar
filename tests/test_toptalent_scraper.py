from datetime import date
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup
from sqlalchemy.orm import sessionmaker

from src.db import JobRepository, create_db_engine, init_db
from src.models.job import RawJobListing
from src.scheduler import StajRadarWatcher
from src.scrapers.toptalent_scraper import ToptalentScraper

SAMPLE_CARD_INTERN = """
<a class="position" href="/ots-teknik-servis-uzun-donem-stajyer-121819">
  <div class="row">
    <img alt="OTS Servis" class="comp-logo" src="/Uploads/CompanyImages/Logo/ots.webp"/>
    <h5 class="card-title">Uzun Dönem Stajyer</h5>
    <p class="card-text">OTS Servis<span class="text-grey-l">İstanbul Avrupa</span></p>
    <span class="badge-circle-orange">Son 12 Gün</span>
  </div>
</a>
"""

SAMPLE_CARD_PLACEHOLDER_LOGO = """
<a class="position" href="/akten-kozmetik-ihracat-uzmani-121840">
  <div class="row">
    <img alt="Akten Kozmetik" class="comp-logo" src="/Assets/img/logo/business.webp"/>
    <h5 class="card-title">Rusça Bilen İhracat Satış Uzmanı</h5>
    <p class="card-text">Akten Kozmetik<span class="text-grey-l">İstanbul Anadolu</span></p>
    <span class="badge-circle-green">Son Gün</span>
  </div>
</a>
"""

SAMPLE_CARD_PROGRAM = """
<a class="position" href="/altinmarka-cekirdekten-gelecege-yetenek-gelisim-programi">
  <div class="row">
    <img alt="Altınmarka Grubu" class="comp-logo" src="/Uploads/CompanyImages/Logo/altinmarka.webp"/>
    <h5 class="card-title">Çekirdekten Geleceğe Yetenek Gelişim Programı</h5>
    <p class="card-text">Altınmarka Grubu<span class="text-grey-l">Tüm Türkiye</span></p>
  </div>
</a>
"""

SAMPLE_REGULAR_DETAIL_HTML = """
<!doctype html>
<html>
<head>
<script type="application/ld+json">
{
  "@context": "http://schema.org/",
  "@type": "JobPosting",
  "title": "Uzun D&#246;nem Stajyer",
  "description": "Uzun d&amp;ouml;nem saha &amp;ccedil;alışması.
Hibrit çalışma modeli uygulanır.",
  "datePosted": "2026-11-04T11:08:07.07Z",
  "employmentType": "FULL_TIME",
  "jobLocation": {
    "@type": "Place",
    "address": { "@type": "PostalAddress", "addressLocality": "İstanbul Avrupa" }
  }
}
</script>
</head>
<body>
  <div class="row col-12">
    <div class="col-sm-6">
      <h5 class="fw-600">Departman</h5>
      <p>• Pazarlama<br/></p>
      <h5 class="fw-600">Lokasyon</h5>
      <p>İstanbul Avrupa<br/></p>
    </div>
    <div class="col-sm-6">
      <h5 class="fw-600">Kimler Başvurabilir?</h5>
      <input class="btn btn-ghost" type="button" value="3. Sınıf" />
      <input class="btn btn-ghost" type="button" value="4. Sınıf" />
    </div>
  </div>
  <div class="col-12 job-content">
    <style>.job-content img { max-width: 100%; }</style>
    <p>İş açıklaması</p>
    <p>Pazarlama ekibine destek olacak uzun dönem stajyer arıyoruz.</p>
    <p>Hibrit model ile haftada 3 gün ofiste çalışılır.</p>
    <div class="text-center"><p>İlanı Paylaş</p><div class="sharethis-inline-share-buttons"></div></div>
  </div>
</body>
</html>
"""

SAMPLE_PROGRAM_DETAIL_HTML = """
<!doctype html>
<html>
<body>
  <div id="acc">
    <div class="item">
      <a href="#accc2">Program nedir?</a>
      <div id="accc2"><p>Eğitim hayatı devam eden genç yetenekler için gelişim programıdır.</p></div>
    </div>
    <div class="item">
      <a href="#accc4">Son başvuru tarihi nedir?</a>
      <div id="accc4"><p>1 Ocak 2027</p></div>
    </div>
  </div>
</body>
</html>
"""


class TestToptalentScraper(unittest.TestCase):
    def test_deadline_normalization(self) -> None:
        ref = date(2026, 12, 7)
        self.assertEqual(
            ToptalentScraper._normalize_deadline("Son 12 Gün", reference_date=ref),
            "19.12.2026",
        )
        self.assertEqual(
            ToptalentScraper._normalize_deadline("Son Gün", reference_date=ref),
            "07.12.2026",
        )
        self.assertEqual(
            ToptalentScraper._normalize_deadline("1 Ocak 2027", reference_date=ref),
            "1 Ocak 2027",
        )

    def test_card_parsing_variants(self) -> None:
        scraper = ToptalentScraper()
        with patch.object(
            ToptalentScraper,
            "_normalize_deadline",
            side_effect=lambda txt: "19.12.2026" if txt and "12" in txt else "07.12.2026" if txt else None,
        ):
            intern_card = BeautifulSoup(SAMPLE_CARD_INTERN, "html.parser").select_one("a.position")
            intern_job = scraper._parse_card(intern_card)
            self.assertIsNotNone(intern_job)
            self.assertEqual(intern_job.company_name, "OTS Servis")
            self.assertEqual(intern_job.location, "İstanbul Avrupa")
            self.assertIn("İstanbul", intern_job.all_locations)
            self.assertIn("İstanbul Avrupa", intern_job.all_locations)
            self.assertEqual(intern_job.job_type, "Stajyer")
            self.assertEqual(intern_job.application_deadline, "19.12.2026")
            self.assertEqual(
                str(intern_job.company_logo_url),
                "https://toptalent.co/Uploads/CompanyImages/Logo/ots.webp",
            )

            placeholder_card = BeautifulSoup(SAMPLE_CARD_PLACEHOLDER_LOGO, "html.parser").select_one("a.position")
            placeholder_job = scraper._parse_card(placeholder_card)
            self.assertIsNotNone(placeholder_job)
            self.assertIsNone(placeholder_job.company_logo_url)
            self.assertIn("İstanbul", placeholder_job.all_locations)

            program_card = BeautifulSoup(SAMPLE_CARD_PROGRAM, "html.parser").select_one("a.position")
            program_job = scraper._parse_card(program_card)
            self.assertIsNotNone(program_job)
            self.assertEqual(program_job.location, "Tüm Türkiye")
            self.assertEqual(program_job.all_locations, [])
            self.assertEqual(program_job.job_type, "Management Trainee")

    def test_regular_detail_parsing_and_jsonld_entities(self) -> None:
        scraper = ToptalentScraper()
        card = BeautifulSoup(SAMPLE_CARD_INTERN, "html.parser").select_one("a.position")
        base_job = scraper._parse_card(card)
        enriched = scraper._parse_detail_page(SAMPLE_REGULAR_DETAIL_HTML, base_job)

        self.assertEqual(enriched.source_department, "Pazarlama")
        self.assertEqual(enriched.published_at, "04.11.2026")
        self.assertEqual(enriched.job_type, "Stajyer")
        self.assertEqual(enriched.work_model, "Hibrit")
        self.assertIn("Pazarlama ekibine destek", enriched.full_description)
        self.assertNotIn("max-width: 100%", enriched.full_description)
        self.assertNotIn("İlanı Paylaş", enriched.full_description)
        self.assertFalse(enriched.full_description.startswith("İş açıklaması"))

    def test_talent_program_accordion_detail_parsing(self) -> None:
        scraper = ToptalentScraper()
        card = BeautifulSoup(SAMPLE_CARD_PROGRAM, "html.parser").select_one("a.position")
        base_job = scraper._parse_card(card)
        enriched = scraper._parse_detail_page(SAMPLE_PROGRAM_DETAIL_HTML, base_job)

        self.assertEqual(enriched.application_deadline, "1 Ocak 2027")
        self.assertEqual(enriched.job_type, "Management Trainee")
        self.assertIn("Program nedir?", enriched.full_description)
        self.assertIn("genç yetenekler", enriched.full_description)

    def test_scrape_pagination_guards_and_known_urls_skip(self) -> None:
        # 1. Çok sayfalı normal sonlanma -> last_scrape_completed=True
        scraper = ToptalentScraper(max_pages=None, delay_seconds=0, detail_delay_seconds=0)
        with patch.object(
            scraper,
            "fetch_search_page",
            side_effect=[SAMPLE_CARD_INTERN, SAMPLE_CARD_PROGRAM, ""],
        ), patch.object(
            scraper,
            "fetch_page",
            side_effect=[SAMPLE_REGULAR_DETAIL_HTML, SAMPLE_PROGRAM_DETAIL_HTML],
        ):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(results), 2)

        # 2. Sayfa 1'den 0 ilan dönmesi -> silent zero-parse guard (last_scrape_completed=False)
        empty_scraper = ToptalentScraper(max_pages=2, delay_seconds=0, fetch_details=False)
        with patch.object(empty_scraper, "fetch_search_page", return_value="<div></div>"):
            empty_results = empty_scraper.scrape()
        self.assertFalse(empty_scraper.last_scrape_completed)
        self.assertEqual(empty_results, [])

        # 3. known_urls varsa detay indirmeyi atlar
        known_url = "https://toptalent.co/ots-teknik-servis-uzun-donem-stajyer-121819"
        fast_scraper = ToptalentScraper(
            max_pages=1, delay_seconds=0, known_urls={known_url}
        )
        with patch.object(
            fast_scraper,
            "fetch_search_page",
            return_value=SAMPLE_CARD_INTERN + SAMPLE_CARD_PROGRAM,
        ), patch.object(
            fast_scraper,
            "fetch_page",
            return_value=SAMPLE_PROGRAM_DETAIL_HTML,
        ) as mock_detail:
            fast_results = fast_scraper.scrape()

        self.assertEqual(len(fast_results), 1)
        self.assertEqual(mock_detail.call_count, 1)

    def test_multi_platform_watcher_does_not_deactivate_other_platform(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        repo = JobRepository(sessionmaker(bind=engine, autoflush=False, autocommit=False))

        youthall_job = RawJobListing(
            title="Youthall Backend Stajyeri",
            company_name="YTech",
            job_url="https://www.youthall.com/tr/job/ytech-1",
            source_platform="Youthall",
            department_category="Bilgisayar & Yazılım",
            eligible_departments=["Bilgisayar & Yazılım"],
            application_deadline="31.12.2026",
        )
        repo.save_jobs([youthall_job])

        toptalent_job = RawJobListing(
            title="Toptalent Stajyeri",
            company_name="TTech",
            job_url="https://toptalent.co/ttech-stajyer-1",
            source_platform="Toptalent",
            application_deadline="31.12.2026",
        )

        class _FakeToptalentScraper:
            last_scrape_completed = True

            def scrape(self):
                return [toptalent_job]

        watcher = StajRadarWatcher(repository=repo, platforms=("Toptalent",))
        with patch.object(watcher, "_build_scraper", return_value=_FakeToptalentScraper()):
            watcher.run_cycle()

        youthall_records, youthall_total = repo.search_jobs(source_platform="Youthall")
        toptalent_records, toptalent_total = repo.search_jobs(source_platform="Toptalent")

        self.assertEqual(youthall_total, 1)
        self.assertTrue(youthall_records[0].is_active)
        self.assertEqual(toptalent_total, 1)
        self.assertIsNotNone(repo.get_sync_timestamp("toptalent_last_full_sync"))
        self.assertIsNone(repo.get_sync_timestamp("youthall_last_full_sync"))

        engine.dispose()


if __name__ == "__main__":
    unittest.main()
