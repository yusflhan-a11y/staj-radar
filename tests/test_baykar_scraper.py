import json
import unittest
from typing import Dict, Optional
from unittest.mock import patch

from pydantic import ValidationError

from src.scrapers.baykar_scraper import BaykarScraper

TYPES_URL = "https://kariyer.baykartech.com/tr/basvuru/serializerProgramTypeSerializerListViewSet/"
LIST_URL_TEMPLATE = "https://kariyer.baykartech.com/tr/basvuru/serializerProgram/?page={page}&type={type_id}"
DETAIL_URL_TEMPLATE = "https://kariyer.baykartech.com/tr/acik-pozisyonlar/detay/{slug}"


def _make_item(
    item_id: int,
    text: str,
    new_slug: str,
    category_text: str = "Yazılım Teknolojileri",
    type_id: int = 305,
    type_text: str = "2027 Yaz Dönemi Staj",
    keywords: Optional[list] = None,
    active: bool = True,
    visible: bool = True,
    stop_application: bool = False,
) -> dict:
    return {
        "id": item_id,
        "text": text,
        "category": {"id": 10, "text": category_text},
        "type": {"id": type_id, "text": type_text},
        "keywords_list": keywords if keywords is not None else ["Python", "C++"],
        "slug": new_slug,
        "new_slug": new_slug,
        "active": active,
        "visible": visible,
        "stop_application": stop_application,
    }


def _make_types_response(results: list) -> str:
    return json.dumps(
        {
            "count": len(results),
            "next": None,
            "previous": None,
            "results": results,
        },
        ensure_ascii=False,
    )


def _make_list_response(results: list, next_url: Optional[str] = None, count: Optional[int] = None) -> str:
    return json.dumps(
        {
            "count": len(results) if count is None else count,
            "next": next_url,
            "previous": None,
            "results": results,
        },
        ensure_ascii=False,
    )


class TestBaykarScraper(unittest.TestCase):
    def test_dynamic_internship_type_discovery_and_filtering(self):
        types_json = _make_types_response(
            [
                {"id": 1, "text": "İş", "program_count": 148},
                {"id": 305, "text": "2027 Yaz Dönemi Staj", "program_count": 141},
                {"id": 401, "text": "Global Intern Program", "program_count": 5},
                {"id": 402, "text": "2027 İŞ STAJI", "program_count": 3},
            ]
        )
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: types_json,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [_make_item(1, "2027 Yaz Dönemi Staj | Gömülü Yazılım", "gomulu-yazilim-305")]
            ),
            LIST_URL_TEMPLATE.format(page=1, type_id=401): _make_list_response(
                [_make_item(2, "Global Intern | AI", "global-intern-ai", type_id=401, type_text="Global Intern Program")]
            ),
            LIST_URL_TEMPLATE.format(page=1, type_id=402): _make_list_response([]),
        }

        scraper = BaykarScraper(max_pages=2, fetch_details=False, request_delay=0.0)
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)) as mock_fetch:
            listings = scraper.scrape()

        called_urls = [c.args[0] for c in mock_fetch.call_args_list]
        self.assertIn(LIST_URL_TEMPLATE.format(page=1, type_id=305), called_urls)
        self.assertIn(LIST_URL_TEMPLATE.format(page=1, type_id=401), called_urls)
        self.assertIn(LIST_URL_TEMPLATE.format(page=1, type_id=402), called_urls)
        self.assertNotIn(LIST_URL_TEMPLATE.format(page=1, type_id=1), called_urls)
        self.assertEqual(len(listings), 2)
        self.assertTrue(scraper.last_scrape_completed)

    def test_type_discovery_falls_back_to_305_when_endpoint_fails(self):
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: None,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [_make_item(1, "2027 Yaz Dönemi Staj | Konfigürasyon Yönetimi", "konfigurasyon-yonetimi")]
            ),
        }

        scraper = BaykarScraper(max_pages=2, fetch_details=False, request_delay=0.0)
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)):
            listings = scraper.scrape()

        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0].company_name, "Baykar")
        self.assertTrue(scraper.last_scrape_completed)

    def test_type_discovery_falls_back_to_305_when_no_staj_types(self):
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: _make_types_response([{"id": 1, "text": "İş", "program_count": 10}]),
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [_make_item(1, "2027 Yaz Dönemi Staj | Uçuş Mekaniği", "ucus-mekanigi")]
            ),
        }

        scraper = BaykarScraper(max_pages=2, fetch_details=False, request_delay=0.0)
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)):
            listings = scraper.scrape()

        self.assertEqual(len(listings), 1)
        self.assertTrue(scraper.last_scrape_completed)

    def test_type_discovery_falls_back_to_305_on_invalid_json(self):
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: "{invalid json",
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [_make_item(1, "2027 Yaz Dönemi Staj | Test", "test-staj")]
            ),
        }

        scraper = BaykarScraper(max_pages=2, fetch_details=False, request_delay=0.0)
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)):
            listings = scraper.scrape()

        self.assertEqual(len(listings), 1)
        self.assertTrue(scraper.last_scrape_completed)

    def test_pagination_stops_at_next_null_and_respects_max_pages(self):
        types_json = _make_types_response([{"id": 305, "text": "2027 Yaz Dönemi Staj"}])
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: types_json,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [_make_item(1, "Staj Pozisyon 1", "staj-1")],
                next_url=LIST_URL_TEMPLATE.format(page=2, type_id=305),
            ),
            LIST_URL_TEMPLATE.format(page=2, type_id=305): _make_list_response(
                [_make_item(2, "Staj Pozisyon 2", "staj-2")],
                next_url=LIST_URL_TEMPLATE.format(page=3, type_id=305),
            ),
            LIST_URL_TEMPLATE.format(page=3, type_id=305): _make_list_response(
                [_make_item(3, "Staj Pozisyon 3", "staj-3")],
                next_url=None,
            ),
        }

        # max_pages=2 -> sadece 1 ve 2 çekilir
        scraper_limited = BaykarScraper(max_pages=2, fetch_details=False, request_delay=0.0)
        with patch.object(scraper_limited, "fetch_page", side_effect=lambda url: responses.get(url)) as mock_fetch:
            listings = scraper_limited.scrape()

        self.assertEqual(len(listings), 2)
        called_urls = [c.args[0] for c in mock_fetch.call_args_list]
        self.assertNotIn(LIST_URL_TEMPLATE.format(page=3, type_id=305), called_urls)
        self.assertTrue(scraper_limited.last_scrape_completed)

        # max_pages=None -> next=null gelene kadar 3 sayfa çekilir
        scraper_all = BaykarScraper(max_pages=None, fetch_details=False, request_delay=0.0)
        with patch.object(scraper_all, "fetch_page", side_effect=lambda url: responses.get(url)) as mock_fetch:
            listings_all = scraper_all.scrape()

        self.assertEqual(len(listings_all), 3)
        self.assertTrue(scraper_all.last_scrape_completed)

        # next=null sayfa 1'de ise sayfa 2 istenmez
        single_page_responses = {
            TYPES_URL: types_json,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [_make_item(1, "Tek Sayfa Staj", "tek-sayfa")],
                next_url=None,
            ),
        }
        scraper_single = BaykarScraper(max_pages=5, fetch_details=False, request_delay=0.0)
        with patch.object(scraper_single, "fetch_page", side_effect=lambda url: single_page_responses.get(url)) as mock_fetch:
            listings_single = scraper_single.scrape()

        self.assertEqual(len(listings_single), 1)
        called_urls_single = [c.args[0] for c in mock_fetch.call_args_list]
        self.assertNotIn(LIST_URL_TEMPLATE.format(page=2, type_id=305), called_urls_single)

    def test_skips_inactive_invisible_stopped_and_duplicates(self):
        types_json = _make_types_response([{"id": 305, "text": "2027 Yaz Dönemi Staj"}])
        items = [
            _make_item(1, "Geçerli Staj", "gecerli-staj"),
            _make_item(2, "Pasif Staj", "pasif-staj", active=False),
            _make_item(3, "Gizli Staj", "gizli-staj", visible=False),
            _make_item(4, "Başvuru Kapalı Staj", "kapali-staj", stop_application=True),
            _make_item(5, "Tekrar Eden Staj", "gecerli-staj"),
        ]
        responses = {
            TYPES_URL: types_json,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(items),
        }

        scraper = BaykarScraper(max_pages=1, fetch_details=False, request_delay=0.0)
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)):
            listings = scraper.scrape()

        self.assertEqual(len(listings), 1)
        item = listings[0]
        self.assertEqual(item.title, "Geçerli Staj")
        self.assertEqual(item.company_name, "Baykar")
        self.assertEqual(
            str(item.company_logo_url),
            "https://cdnik.baykartech.com/media/images/contents/BAYKAR_Kariyer_TR_Beyaz_1_1.png",
        )
        self.assertEqual(str(item.job_url), DETAIL_URL_TEMPLATE.format(slug="gecerli-staj"))
        self.assertEqual(item.source_department, "Yazılım Teknolojileri")
        self.assertEqual(item.job_type, "Stajyer")
        self.assertEqual(item.work_model, "Ofiste")
        self.assertEqual(item.location, "İstanbul (Avrupa)")
        self.assertEqual(item.all_locations, ["İstanbul"])
        self.assertEqual(item.source_platform, "Baykar Kariyer")
        self.assertIn("Python", item.short_summary or "")
        self.assertIn("Yazılım Teknolojileri", item.full_description or "")

    def test_detail_html_enrichment_and_normalization(self):
        types_json = _make_types_response([{"id": 305, "text": "2027 Yaz Dönemi Staj"}])
        detail_ankara_hybrid = """
        <html>
          <body>
            <header>Baykar Menü</header>
            <main class="job-detail">
              <div class="job-location">Ankara</div>
              <p>Çalışma Modeli: Hibrit</p>
              <p>Son Başvuru Tarihi: 2027-04-30</p>
              <p>İnsansız hava araçları için görev bilgisayarı yazılım geliştirme süreçlerine aktif katkı sağlayacak stajyer arıyoruz.</p>
            </main>
            <footer>Telif Hakkı</footer>
          </body>
        </html>
        """
        detail_anadolu_remote = """
        <html>
          <body>
            <main class="content">
              <span class="location">İstanbul Asya</span>
              <p>Uzaktan çalışma imkanı sunulmaktadır.</p>
              <p>Son Başvuru: 15 Mart 2027</p>
              <p>Bulut altyapı otomasyonu ve CI/CD süreçlerinde yer alacak ekip arkadaşı arıyoruz.</p>
            </main>
          </body>
        </html>
        """
        detail_failed_slug = "detay-hata"
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: types_json,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [
                    _make_item(1, "Staj | Ankara Hibrit", "ankara-hibrit", keywords=["C++", "RTOS"]),
                    _make_item(2, "Staj | Anadolu Remote", "anadolu-remote", keywords=["Docker"]),
                    _make_item(3, "Staj | Detay Hata", detail_failed_slug, keywords=["Linux"]),
                ]
            ),
            DETAIL_URL_TEMPLATE.format(slug="ankara-hibrit"): detail_ankara_hybrid,
            DETAIL_URL_TEMPLATE.format(slug="anadolu-remote"): detail_anadolu_remote,
            DETAIL_URL_TEMPLATE.format(slug=detail_failed_slug): None,
        }

        scraper = BaykarScraper(max_pages=1, fetch_details=True, request_delay=0.0)
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)):
            listings = scraper.scrape()

        self.assertEqual(len(listings), 3)
        by_title = {item.title: item for item in listings}

        first = by_title["Staj | Ankara Hibrit"]
        self.assertEqual(first.location, "Ankara")
        self.assertEqual(first.all_locations, ["Ankara"])
        self.assertEqual(first.work_model, "Hibrit")
        self.assertEqual(first.application_deadline, "30.04.2027")
        self.assertIn("görev bilgisayarı yazılım", first.full_description or "")
        self.assertNotIn("Baykar Menü", first.full_description or "")

        second = by_title["Staj | Anadolu Remote"]
        self.assertEqual(second.location, "İstanbul (Anadolu)")
        self.assertEqual(second.all_locations, ["İstanbul"])
        self.assertNotIn("Asya", second.location or "")
        self.assertEqual(second.work_model, "Uzaktan")
        self.assertEqual(second.application_deadline, "15.03.2027")
        self.assertIn("Bulut altyapı", second.full_description or "")

        third = by_title["Staj | Detay Hata"]
        self.assertEqual(third.location, "İstanbul (Avrupa)")
        self.assertEqual(third.all_locations, ["İstanbul"])
        self.assertEqual(third.work_model, "Ofiste")
        self.assertIn("Linux", third.full_description or "")
        self.assertTrue(scraper.last_scrape_completed)

    def test_program_deadline_fallback_and_detail_priority(self):
        staj_overview_html = """
        <html><body>
          <section>
            <h2>2027 Yaz Dönemi Staj</h2>
            <p>Başvuru sürecimiz başlamıştır. Son Başvuru Tarihi 15.01.2027</p>
          </section>
          <section>
            <h2>2027 Kış Dönemi Staj</h2>
            <p>Son Başvuru Tarihi 14.10.2026</p>
          </section>
        </body></html>
        """
        types_json = _make_types_response([{"id": 305, "text": "2027 Yaz Dönemi Staj"}])
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: types_json,
            "https://kariyer.baykartech.com/tr/staj/": staj_overview_html,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [
                    _make_item(
                        1,
                        "2027 Yaz Dönemi Staj | Konfigürasyon",
                        "yaz-konfig",
                        type_id=305,
                        type_text="2027 Yaz Dönemi Staj",
                    ),
                    _make_item(
                        2,
                        "2027 Yaz Dönemi Staj | Özel Tarih",
                        "yaz-ozel-tarih",
                        type_id=305,
                        type_text="2027 Yaz Dönemi Staj",
                    ),
                ]
            ),
            DETAIL_URL_TEMPLATE.format(slug="yaz-konfig"): "<html><body><main><p>Yazılım mühendisliği stajı.</p></main></body></html>",
            DETAIL_URL_TEMPLATE.format(slug="yaz-ozel-tarih"): "<html><body><main><p>Son Başvuru: 31.01.2027</p></main></body></html>",
        }
        scraper = BaykarScraper(max_pages=1, fetch_details=True, request_delay=0.0)
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)):
            listings = scraper.scrape()

        by_title = {item.title: item for item in listings}
        self.assertEqual(
            by_title["2027 Yaz Dönemi Staj | Konfigürasyon"].application_deadline,
            "15.01.2027",
        )
        self.assertEqual(
            by_title["2027 Yaz Dönemi Staj | Özel Tarih"].application_deadline,
            "31.01.2027",
        )

    def test_known_urls_are_skipped_without_detail_fetch(self):
        known_url = DETAIL_URL_TEMPLATE.format(slug="bilinen-staj")
        types_json = _make_types_response([{"id": 305, "text": "2027 Yaz Dönemi Staj"}])
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: types_json,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [
                    _make_item(1, "Bilinen Staj", "bilinen-staj"),
                    _make_item(2, "Yeni Staj", "yeni-staj"),
                ]
            ),
            DETAIL_URL_TEMPLATE.format(slug="yeni-staj"): "<html><body><main><p>Yeni staj detay açıklaması oldukça bilgilendiricidir.</p></main></body></html>",
        }

        scraper = BaykarScraper(
            max_pages=1,
            fetch_details=True,
            request_delay=0.0,
            known_urls={f"{known_url}/"},
        )
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)) as mock_fetch:
            listings = scraper.scrape()

        called_urls = [c.args[0] for c in mock_fetch.call_args_list]
        self.assertNotIn(known_url, called_urls)
        self.assertIn(DETAIL_URL_TEMPLATE.format(slug="yeni-staj"), called_urls)
        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0].title, "Yeni Staj")

    def test_last_scrape_completed_false_on_listing_failure_and_closes_client(self):
        types_json = _make_types_response([{"id": 305, "text": "2027 Yaz Dönemi Staj"}])
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: types_json,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): None,
        }

        scraper = BaykarScraper(max_pages=2, fetch_details=False, request_delay=0.0)
        with (
            patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)),
            patch.object(scraper, "close") as mock_close,
        ):
            listings = scraper.scrape()

        self.assertEqual(listings, [])
        self.assertFalse(scraper.last_scrape_completed)
        mock_close.assert_called_once()

    def test_close_called_even_when_unexpected_exception_occurs(self):
        scraper = BaykarScraper(max_pages=1, fetch_details=False, request_delay=0.0)
        with (
            patch.object(scraper, "fetch_page", side_effect=RuntimeError("boom")),
            patch.object(scraper, "close") as mock_close,
        ):
            with self.assertRaises(RuntimeError):
                scraper.scrape()

        self.assertFalse(scraper.last_scrape_completed)
        mock_close.assert_called_once()

    def test_only_internships_filter_and_validation_error_handling(self):
        types_json = _make_types_response([{"id": 305, "text": "2027 Yaz Dönemi Staj"}])
        responses: Dict[str, Optional[str]] = {
            TYPES_URL: types_json,
            LIST_URL_TEMPLATE.format(page=1, type_id=305): _make_list_response(
                [
                    _make_item(1, "Kıdemli Uzman", "kidemli-uzman", type_id=1, type_text="İş"),
                    _make_item(2, "2027 Yaz Dönemi Staj | AI", "ai-staj", type_id=305, type_text="2027 Yaz Dönemi Staj"),
                ]
            ),
        }

        scraper = BaykarScraper(
            max_pages=1,
            only_internships=True,
            fetch_details=False,
            request_delay=0.0,
        )
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)):
            listings = scraper.scrape()

        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0].job_type, "Stajyer")

        # ValidationError durumunda ilan güvenle atlanır
        scraper_err = BaykarScraper(max_pages=1, fetch_details=False, request_delay=0.0)
        with (
            patch.object(scraper_err, "fetch_page", side_effect=lambda url: responses.get(url)),
            patch("src.scrapers.baykar_scraper.RawJobListing", side_effect=ValidationError.from_exception_data("RawJobListing", [])),
        ):
            listings_err = scraper_err.scrape()

        self.assertEqual(listings_err, [])
        self.assertTrue(scraper_err.last_scrape_completed)


if __name__ == "__main__":
    unittest.main()
