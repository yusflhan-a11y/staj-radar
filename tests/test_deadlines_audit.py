import json
import unittest
from unittest.mock import MagicMock, patch

from src.scrapers.baykar_scraper import BaykarScraper
from src.scrapers.coderspace_scraper import CoderspaceScraper
from src.scrapers.eleman_scraper import ElemanScraper
from src.scrapers.kariyer_scraper import KariyerScraper
from src.scrapers.linkedin_scraper import LinkedInScraper
from src.scrapers.microfon_scraper import MicrofonScraper
from src.scrapers.techcareer_scraper import TechcareerScraper
from src.scrapers.toptalent_scraper import ToptalentScraper
from src.scrapers.youthall_scraper import YouthallScraper


class TestDeadlinesAudit(unittest.TestCase):
    """Tüm platformlarda son başvuru tarihi ayrıştırmasının sessizce bozulmasını önler."""

    def test_kariyer_deadline_formats(self) -> None:
        scraper = KariyerScraper(max_pages=1, fetch_details=True, delay_seconds=0.0, detail_delay_seconds=0.0)
        from src.models.job import RawJobListing
        base = RawJobListing(
            title="Yazılım Stajyeri",
            company_name="Örnek Teknoloji",
            job_url="https://www.kariyer.net/is-ilani/ornek-stajyer-123456",
            source_platform="Kariyer.net",
        )
        samples = [
            ('<span closingdate="15.01.2027"></span>', "15.01.2027"),
            ('<script>window.__NUXT__={closingDate:"2027-02-20T00:00:00Z"}</script>', "20.02.2027"),
            ('<script type="application/ld+json">{"@type":"JobPosting","validThrough":"2027-03-05"}</script>', "05.03.2027"),
            ('<div>Son Başvuru: 15 Ocak 2027</div>', "15.01.2027"),
            ('<script>closingDate:28.01.2027</script>', "28.01.2027"),
        ]
        for html_snippet, expected in samples:
            with self.subTest(expected=expected):
                enriched = scraper._parse_detail_page(f"<html><body>{html_snippet}</body></html>", base)
                self.assertEqual(enriched.application_deadline, expected)

    def test_kariyer_stops_on_403_and_excludes_unenriched_stubs(self) -> None:
        list_html = """
        <html><body>
          <a class="k-ad-card radius" data-test="ad-card-item" href="/is-ilani/a-stajyer-1">
            <span data-test="ad-card-title">A Stajyeri</span>
            <span data-test="subtitle">Firma A</span>
          </a>
          <a class="k-ad-card radius" data-test="ad-card-item" href="/is-ilani/b-stajyer-2">
            <span data-test="ad-card-title">B Stajyeri</span>
            <span data-test="subtitle">Firma B</span>
          </a>
          <a class="k-ad-card radius" data-test="ad-card-item" href="/is-ilani/c-stajyer-3">
            <span data-test="ad-card-title">C Stajyeri</span>
            <span data-test="subtitle">Firma C</span>
          </a>
        </body></html>
        """
        scraper = KariyerScraper(max_pages=1, fetch_details=True, delay_seconds=0.0, detail_delay_seconds=0.0)
        ok_html = '<html><body><script type="application/ld+json">{"@type":"JobPosting","validThrough":"2027-01-25","description":"Staj ilanı detayı."}</script></body></html>'

        detail_calls = []

        def fake_detail(url: str):
            detail_calls.append(url)
            if url.endswith("-1"):
                return ok_html, 200
            return None, 403

        with (
            patch.object(scraper, "fetch_page", return_value=list_html),
            patch.object(scraper, "_fetch_detail_page", side_effect=fake_detail),
        ):
            results = scraper.scrape()

        self.assertFalse(scraper.last_scrape_completed)
        self.assertEqual(len(detail_calls), 2)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].application_deadline, "25.01.2027")

    def test_baykar_program_deadline_parsed_from_staj_page(self) -> None:
        html = "<html><body><h2>2027 Yaz Dönemi Staj</h2><p>Son Başvuru Tarihi 15.01.2027</p></body></html>"
        scraper = BaykarScraper(max_pages=1, fetch_details=False, request_delay=0.0)
        with patch.object(scraper, "fetch_page", return_value=html):
            deadlines = scraper._fetch_program_deadlines()
        self.assertEqual(deadlines.get("2027 yaz dönemi staj"), "15.01.2027")

    def test_microfon_iso_due_date(self) -> None:
        payload = json.dumps({
            "props": {
                "pageProps": {
                    "ssrAds": [{
                        "formId": "1",
                        "formIdentityNumber": "105000",
                        "company": "Test Vakfı",
                        "title": "Akademi Programı 2027",
                        "dueDate": "2027-02-28T14:00:00Z",
                        "isOpen": True,
                        "tags": ["Program", "Online"],
                        "explanation": "Açıklama",
                    }]
                }
            }
        })
        html = f'<html><body><script id="__NEXT_DATA__">{payload}</script></body></html>'
        scraper = MicrofonScraper(max_pages=1, fetch_details=False, request_delay=0.0)
        with patch.object(scraper, "fetch_page", return_value=html):
            items = scraper.scrape()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].application_deadline, "28.02.2027")

    def test_techcareer_detail_end_date(self) -> None:
        payload = json.dumps({
            "props": {
                "pageProps": {
                    "jobDetail": {
                        "head": {
                            "title": "Satış Destek Uzman Yardımcısı",
                            "endDate": "2027-01-24T00:00:00.000Z",
                            "workPlaces": ["İş Yerinde"],
                            "typeOfWorks": ["Tam Zamanlı"],
                            "yearsOfExperiences": ["Deneyimsiz"],
                            "location": "İstanbul(Asya) / Türkiye",
                            "company": {"name": "Test A.Ş."},
                        },
                        "content": {"description": "<p>Test ilanı.</p>"},
                    }
                }
            }
        })
        from src.models.job import RawJobListing
        base = RawJobListing(
            title="Satış Destek Uzman Yardımcısı",
            company_name="Test A.Ş.",
            job_url="https://www.techcareer.net/jobs/detail/test-123",
            source_platform="Techcareer.net",
        )
        scraper = TechcareerScraper(max_pages=1, fetch_details=True, request_delay=0.0)
        enriched = scraper._parse_detail_page(f'<script id="__NEXT_DATA__">{payload}</script>', base)
        self.assertIsNotNone(enriched)
        assert enriched is not None
        self.assertEqual(enriched.application_deadline, "24.01.2027")

    def test_coderspace_event_end_date(self) -> None:
        ld = json.dumps({
            "@type": "Event",
            "name": "Test Internship Program",
            "startDate": "2027-01-01",
            "endDate": "2027-03-01",
            "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
            "location": {"@type": "VirtualLocation"},
            "description": "Program desc",
        })
        from src.models.job import RawJobListing
        base = RawJobListing(
            title="Test Internship Program",
            company_name="Test Co",
            job_url="https://coderspace.io/etkinlikler/test-internship/",
            source_platform="Coderspace",
        )
        scraper = CoderspaceScraper(max_pages=1, fetch_details=True, request_delay=0.0)
        enriched = scraper._parse_detail_page(
            f'<html><head><script type="application/ld+json">{ld}</script></head><body></body></html>',
            base,
        )
        self.assertEqual(enriched.application_deadline, "01.03.2027")

    def test_linkedin_jsonld_valid_through(self) -> None:
        ld = json.dumps({
            "@type": "JobPosting",
            "title": "Software Intern",
            "validThrough": "2027-04-10T23:59:59Z",
            "employmentType": "INTERN",
            "hiringOrganization": {"name": "Global Co"},
            "jobLocation": {"@type": "Place", "address": {"addressLocality": "İstanbul"}},
            "description": "<p>Internship</p>",
        })
        from src.models.job import RawJobListing
        base = RawJobListing(
            title="Software Intern",
            company_name="Global Co",
            job_url="https://tr.linkedin.com/jobs/view/software-intern-123456",
            source_platform="LinkedIn",
        )
        scraper = LinkedInScraper(max_pages=1, fetch_details=True, request_delay=0.0)
        enriched, _meta = scraper._parse_detail_with_meta(
            f'<html><head><script type="application/ld+json">{ld}</script></head><body></body></html>',
            base,
        )
        self.assertEqual(enriched.application_deadline, "10.04.2027")

    def test_eleman_and_toptalent_and_youthall_deadline_normalizers(self) -> None:
        from datetime import date
        from src.db.repository import parse_deadline_date
        self.assertEqual(ElemanScraper._normalize_date("2027-01-19T12:00:00Z"), "19.01.2027")
        self.assertEqual(parse_deadline_date(ToptalentScraper._normalize_deadline("15 Ocak 2027")), date(2027, 1, 15))
        self.assertEqual(parse_deadline_date(ToptalentScraper._normalize_deadline("2027-01-15")), date(2027, 1, 15))
        self.assertTrue(callable(getattr(YouthallScraper, "_parse_detail_page", None)))
