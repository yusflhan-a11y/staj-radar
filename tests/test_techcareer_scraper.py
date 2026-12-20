import json
import unittest
from typing import Any, Dict
from unittest.mock import patch

from src.scrapers.techcareer_scraper import TechcareerScraper


def _build_next_data_html(page_props: Dict[str, Any]) -> str:
    payload = json.dumps({"props": {"pageProps": page_props}}, ensure_ascii=False)
    return (
        "<!doctype html>"
        '<html lang="tr"><head><meta charset="utf-8" /></head>'
        f'<body><script id="__NEXT_DATA__" type="application/json">{payload}</script></body></html>'
    )


def _listing_html(items: list, page: int, page_count: int, total: int = 40) -> str:
    return _build_next_data_html(
        {
            "initialJobList": {
                "jobListItems": items,
                "pagination": {
                    "page": page,
                    "pageCount": page_count,
                    "pageSize": 20,
                    "total": total,
                },
            }
        }
    )


def _detail_html(
    head: Dict[str, Any],
    content: Dict[str, Any],
    payload_key: str = "jobDetail",
) -> str:
    return _build_next_data_html(
        {
            payload_key: {
                "head": head,
                "content": content,
            }
        }
    )


PAGE_1_ITEMS = [
    {
        "id": 101,
        "title": "Yazılım Geliştirme Stajyeri",
        "slug": "yazilim-gelistirme-stajyeri-101",
        "workPlaces": ["Hibrit"],
        "location": "İstanbul(Asya) / Türkiye",
        "otherLocations": [{"name": "Ankara / Türkiye"}],
        "owner": {
            "name": "TeknoLab A.Ş.",
            "logo": "https://cdn.techcareer.net/logos/teknolab.png",
        },
    },
    {
        "id": 102,
        "title": "Senior Backend Developer",
        "slug": "senior-backend-developer-102",
        "workPlaces": ["Uzaktan"],
        "location": "İstanbul(Avr.) / Türkiye",
        "otherLocations": [],
        "owner": {
            "name": "Mega Corp",
            "logo": "https://cdn.techcareer.net/logos/megacorp.png",
        },
    },
    {
        "id": 103,
        "title": "Junior Frontend Developer",
        "slug": "junior-frontend-developer-103",
        "workPlaces": ["İş Yerinde"],
        "location": "İstanbul(Avr.) / Türkiye",
        "otherLocations": [],
        "owner": {
            "name": "Piksel Yazılım",
            "logo": "https://cdn.techcareer.net/logos/piksel.png",
        },
    },
    {
        "id": 104,
        "title": "Yazılım Müdürü",
        "slug": "yazilim-muduru-104",
        "workPlaces": ["İş Yerinde"],
        "location": "Ankara / Türkiye",
        "otherLocations": [],
        "owner": {"name": "Holding X", "logo": None},
    },
    {
        "id": 105,
        "title": "Uzman Yardımcısı - Siber Güvenlik",
        "slug": "uzman-yardimcisi-siber-guvenlik-105",
        "workPlaces": ["Hibrit"],
        "location": "İzmir, Türkiye",
        "otherLocations": [],
        "owner": {"name": "SiberDef", "logo": None},
    },
]

PAGE_2_ITEMS = [
    {
        "id": 201,
        "title": "Yeni Mezun Veri Analisti",
        "slug": "yeni-mezun-veri-analisti-201",
        "workPlaces": ["Uzaktan"],
        "location": "İstanbul (Asya)",
        "otherLocations": [],
        "owner": {"name": "VeriHub", "logo": "https://cdn.techcareer.net/logos/verihub.png"},
    },
    {
        "id": 202,
        "title": "Software Engineer Intern",
        "slug": "software-engineer-intern-202",
        "workPlaces": ["Hibrit"],
        "location": "İstanbul(Avr.) / Türkiye",
        "otherLocations": [],
        "owner": {"name": "Cloudify", "logo": None},
    },
]

DETAIL_STAJ_HTML = _detail_html(
    head={
        "startDate": "2026-12-10T09:30:00+03:00",
        "endDate": "2026-12-31T23:59:59+03:00",
        "workPlaces": ["Hibrit"],
        "typeOfWorks": ["Stajyer"],
        "yearsOfExperiences": ["Deneyimsiz", "0-1 Yıl"],
        "location": "İstanbul(Asya) / Türkiye",
        "otherLocations": [{"label": "İstanbul(Avr.) / Türkiye"}, "Ankara / Türkiye"],
        "company": {
            "name": "TeknoLab Teknoloji A.Ş.",
            "logo": "https://cdn.techcareer.net/logos/teknolab-hd.png",
        },
    },
    content={
        "description": (
            "<p>Python ve TypeScript projelerinde aktif görev alacak öğrenci arıyoruz.</p>"
            "<ul><li>Haftada en az 3 gün devam edebilen</li>"
            "<li>Git ve temel SQL bilgisine sahip adaylar başvurabilir.</li></ul>"
        ),
        "educationDepartments": ["Bilgisayar Mühendisliği", {"name": "Yazılım Mühendisliği"}],
    },
)

DETAIL_EXPERIENCED_JUNIOR_HTML = _detail_html(
    head={
        "startDate": "2026-12-05",
        "endDate": "2026-12-25",
        "workPlaces": ["İş Yerinde"],
        "typeOfWorks": ["Tam Zamanlı"],
        "yearsOfExperiences": ["3-5 Yıl"],
        "location": "İstanbul(Avr.) / Türkiye",
        "otherLocations": [],
        "company": {"name": "Piksel Yazılım", "logo": None},
    },
    content={
        "description": "<p>En az 3 yıl React deneyimi beklenmektedir.</p>",
        "educationDepartments": "Bilgisayar Mühendisliği",
    },
)

DETAIL_ENTRY_LEVEL_UZMAN_YRD_HTML = _detail_html(
    head={
        "startDate": "2026-12-01",
        "endDate": "2026-12-20",
        "workPlaces": ["İş Yerinde"],
        "typeOfWorks": ["Tam Zamanlı"],
        "yearsOfExperiences": ["0 - 1 Yıl"],
        "location": "İzmir / Turkey",
        "otherLocations": [],
        "company": {"name": "SiberDef", "logo": None},
    },
    content={
        "description": "<p>Siber güvenlik operasyon ekibine giriş seviyesi uzman yardımcısı.</p>",
        "educationDepartments": ["Bilgisayar Mühendisliği"],
    },
)


class TestTechcareerScraper(unittest.TestCase):
    def test_pagination_stops_at_page_count_and_respects_max_pages(self) -> None:
        pages = {
            "https://www.techcareer.net/jobs?jobs[page]=1": _listing_html(
                PAGE_1_ITEMS, page=1, page_count=2
            ),
            "https://www.techcareer.net/jobs?jobs[page]=2": _listing_html(
                PAGE_2_ITEMS, page=2, page_count=2
            ),
        }

        # pageCount=2 olduğu için max_pages=5 olsa bile sayfa 3 istenmemeli
        scraper = TechcareerScraper(max_pages=5, fetch_details=False, request_delay=0.0)
        with (
            patch.object(scraper, "fetch_page", side_effect=lambda url: pages.get(url)) as mock_fetch,
            patch.object(scraper, "close") as mock_close,
        ):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(mock_fetch.call_count, 2)
        mock_close.assert_called_once()
        titles = [job.title for job in results]
        self.assertIn("Yazılım Geliştirme Stajyeri", titles)
        self.assertIn("Yeni Mezun Veri Analisti", titles)
        self.assertIn("Software Engineer Intern", titles)
        self.assertNotIn("Senior Backend Developer", titles)
        self.assertNotIn("Yazılım Müdürü", titles)

        # max_pages=1 sınırı uygulanmalı
        scraper_one = TechcareerScraper(max_pages=1, fetch_details=False, request_delay=0.0)
        with patch.object(
            scraper_one, "fetch_page", side_effect=lambda url: pages.get(url)
        ) as mock_fetch_one:
            one_page_results = scraper_one.scrape()

        self.assertTrue(scraper_one.last_scrape_completed)
        self.assertEqual(mock_fetch_one.call_count, 1)
        self.assertEqual(len(one_page_results), 3)

    def test_pagination_continues_past_all_senior_page(self) -> None:
        all_senior_page = [
            {
                "id": 301,
                "title": "Lead DevOps Engineer",
                "slug": "lead-devops-engineer-301",
                "location": "Ankara / Türkiye",
                "owner": {"name": "Ops A.Ş."},
            },
            {
                "id": 302,
                "title": "Principal Architect",
                "slug": "principal-architect-302",
                "location": "İstanbul(Asya) / Türkiye",
                "owner": {"name": "Arch A.Ş."},
            },
        ]
        pages = {
            "https://www.techcareer.net/jobs?jobs[page]=1": _listing_html(
                all_senior_page, page=1, page_count=2
            ),
            "https://www.techcareer.net/jobs?jobs[page]=2": _listing_html(
                PAGE_2_ITEMS, page=2, page_count=2
            ),
        }

        scraper = TechcareerScraper(max_pages=5, fetch_details=False, request_delay=0.0)
        with patch.object(scraper, "fetch_page", side_effect=lambda url: pages.get(url)):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(results), 2)

    def test_strict_title_and_experience_filtering(self) -> None:
        keep_titles = [
            "Yazılım Geliştirme Stajyeri",
            "Software Engineer Intern",
            "Junior Backend Developer",
            "Jr. QA Engineer",
            "Yeni Mezun Veri Analisti",
            "Uzman Yardımcısı",
            "Müfettiş Yardımcısı",
            "Genç Yetenek Programı",
            "MT - Teknoloji Programı",
            "Management Trainee",
            "Aday Mühendis",
            "Yetiştirilmek Üzere Yazılım Geliştirici",
            "Associate Cloud Engineer",
            "Üniversite Öğrencisi - Yarı Zamanlı",
            "Senior Staj Programı",  # açık staj ifadesi blok listesini aşar
        ]
        for title in keep_titles:
            self.assertTrue(
                TechcareerScraper._passes_title_prefilter(title),
                f"Kabul edilmeliydi: {title}",
            )

        reject_titles = [
            "Senior Yazılım Mühendisi",
            "Sr. Java Developer",
            "Kıdemli Veri Analisti",
            "Team Lead - Backend",
            "Lead Frontend Developer",
            "Principal Software Engineer",
            "Staff Engineer",
            "Solution Architect",
            "Yazılım Mimarı",
            "Engineering Manager",
            "Yazılım Müdürü",
            "Mid-Senior Python Developer",
            "Mid/Senior QA Engineer",
            "Head of Engineering",
            "Engineering Director",
            "Teknoloji Direktörü",
            "Tesis Usta",
            "Atölye Kalfa",
            "Şoför",
            "Kurye",
            "Yazılım Geliştirici",  # giriş seviyesi belirtilmemiş genel ilan
        ]
        for title in reject_titles:
            self.assertFalse(
                TechcareerScraper._passes_title_prefilter(title),
                f"Reddedilmeliydi: {title}",
            )

        # Deneyim yılı post-filtresi
        self.assertTrue(TechcareerScraper._is_experience_rejected(["3-5 Yıl"], "Junior Developer"))
        self.assertTrue(TechcareerScraper._is_experience_rejected(["5+ Yıl"], "Uzman Yardımcısı"))
        self.assertTrue(TechcareerScraper._is_experience_rejected(["2-4 Yıl"], "Associate Engineer"))
        self.assertFalse(TechcareerScraper._is_experience_rejected(["Deneyimsiz"], "Uzman Yardımcısı"))
        self.assertFalse(TechcareerScraper._is_experience_rejected(["0-1 Yıl"], "Junior Developer"))
        self.assertFalse(TechcareerScraper._is_experience_rejected(["0 - 1 Yıl"], "Associate Engineer"))
        self.assertFalse(TechcareerScraper._is_experience_rejected(["Stajyer"], "Uzman Yardımcısı"))
        self.assertFalse(TechcareerScraper._is_experience_rejected(["3-5 Yıl"], "Yazılım Stajyeri"))
        self.assertFalse(TechcareerScraper._is_experience_rejected(["3-5 Yıl"], "Yeni Mezun Mühendis"))

    def test_detail_enrichment_and_experience_rejection_in_scrape(self) -> None:
        responses = {
            "https://www.techcareer.net/jobs?jobs[page]=1": _listing_html(
                PAGE_1_ITEMS, page=1, page_count=1
            ),
            "https://www.techcareer.net/jobs/detail/yazilim-gelistirme-stajyeri-101": DETAIL_STAJ_HTML,
            "https://www.techcareer.net/jobs/detail/junior-frontend-developer-103": DETAIL_EXPERIENCED_JUNIOR_HTML,
            "https://www.techcareer.net/jobs/detail/uzman-yardimcisi-siber-guvenlik-105": DETAIL_ENTRY_LEVEL_UZMAN_YRD_HTML,
        }

        scraper = TechcareerScraper(max_pages=2, fetch_details=True, request_delay=0.0)
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)) as mock_fetch:
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        # Senior ve Müdür ilanları için detay isteği ATILMAMALI
        requested_urls = [call.args[0] for call in mock_fetch.call_args_list]
        self.assertNotIn("https://www.techcareer.net/jobs/detail/senior-backend-developer-102", requested_urls)
        self.assertNotIn("https://www.techcareer.net/jobs/detail/yazilim-muduru-104", requested_urls)

        # 3-5 Yıl deneyimli Junior elenmeli; Stajyer ve 0-1 Yıl Uzman Yardımcısı kalmalı
        self.assertEqual(len(results), 2)
        staj = results[0]
        self.assertEqual(staj.title, "Yazılım Geliştirme Stajyeri")
        self.assertEqual(staj.company_name, "TeknoLab Teknoloji A.Ş.")
        self.assertEqual(
            str(staj.company_logo_url),
            "https://cdn.techcareer.net/logos/teknolab-hd.png",
        )
        self.assertEqual(staj.published_at, "10.12.2026")
        self.assertEqual(staj.application_deadline, "31.12.2026")
        self.assertEqual(staj.work_model, "Hibrit")
        self.assertEqual(staj.job_type, "Stajyer")
        self.assertEqual(staj.location, "İstanbul (Anadolu), İstanbul (Avrupa), Ankara")
        self.assertEqual(staj.all_locations, ["İstanbul", "Ankara"])
        self.assertNotIn("Asya", staj.location or "")
        self.assertIn("Python ve TypeScript projelerinde", staj.full_description or "")
        self.assertNotIn("<p>", staj.full_description or "")
        self.assertIsNotNone(staj.short_summary)
        self.assertEqual(
            staj.source_department,
            "Bilgisayar Mühendisliği, Yazılım Mühendisliği",
        )
        self.assertEqual(staj.source_platform, "Techcareer.net")

        uzman = results[1]
        self.assertEqual(uzman.title, "Uzman Yardımcısı - Siber Güvenlik")
        self.assertEqual(uzman.work_model, "Ofiste")
        self.assertEqual(uzman.job_type, "Tam Zamanlı")
        self.assertEqual(uzman.location, "İzmir")
        self.assertEqual(uzman.all_locations, ["İzmir"])
        self.assertEqual(uzman.source_department, "Bilgisayar Mühendisliği")

    def test_location_normalization_never_outputs_asya(self) -> None:
        cases = [
            ("İstanbul(Asya) / Türkiye", None, "İstanbul (Anadolu)", ["İstanbul"]),
            ("İstanbul (Asya)", None, "İstanbul (Anadolu)", ["İstanbul"]),
            ("İstanbul Asya", None, "İstanbul (Anadolu)", ["İstanbul"]),
            ("İstanbul(Avr.) / Türkiye", None, "İstanbul (Avrupa)", ["İstanbul"]),
            ("İstanbul (Avr.)", None, "İstanbul (Avrupa)", ["İstanbul"]),
            ("İstanbul Avrupa", None, "İstanbul (Avrupa)", ["İstanbul"]),
            (
                "İstanbul(Asya) / Türkiye",
                [{"name": "İstanbul(Avr.) / Türkiye"}, {"label": "Ankara, Türkiye"}, "İzmir / Turkey"],
                "İstanbul (Anadolu), İstanbul (Avrupa) (+2 şehir)",
                ["İstanbul", "Ankara", "İzmir"],
            ),
            ("Tüm Türkiye", None, "Tüm Türkiye", []),
        ]
        for primary, others, expected_loc, expected_all in cases:
            loc, all_locs = TechcareerScraper._normalize_locations(primary, others)
            self.assertEqual(loc, expected_loc, f"Failed for {primary} / {others}")
            self.assertEqual(all_locs, expected_all, f"Failed all_locations for {primary}")
            self.assertNotIn("Asya", loc or "")
            self.assertTrue(all("Asya" not in c for c in all_locs))

    def test_only_internships_mode(self) -> None:
        mixed_items = PAGE_1_ITEMS + PAGE_2_ITEMS + [
            {
                "id": 401,
                "title": "Üniversite Öğrencisi - Ürün Ekibi",
                "slug": "universite-ogrencisi-urun-401",
                "location": "Ankara / Türkiye",
                "owner": {"name": "ProdCo"},
            },
            {
                "id": 402,
                "title": "Management Trainee",
                "slug": "management-trainee-402",
                "location": "İstanbul(Asya) / Türkiye",
                "owner": {"name": "GlobalCo"},
            },
        ]
        html_page = _listing_html(mixed_items, page=1, page_count=1)
        scraper = TechcareerScraper(
            max_pages=1,
            only_internships=True,
            fetch_details=False,
            request_delay=0.0,
        )
        with patch.object(scraper, "fetch_page", return_value=html_page):
            results = scraper.scrape()

        titles = [job.title for job in results]
        self.assertEqual(
            titles,
            [
                "Yazılım Geliştirme Stajyeri",
                "Software Engineer Intern",
                "Üniversite Öğrencisi - Ürün Ekibi",
                "Management Trainee",
            ],
        )

    def test_known_urls_skipping_and_last_scrape_completed(self) -> None:
        known = {
            "https://www.techcareer.net/jobs/detail/yazilim-gelistirme-stajyeri-101",
            "https://www.techcareer.net/jobs/detail/uzman-yardimcisi-siber-guvenlik-105",
        }
        scraper = TechcareerScraper(
            max_pages=2,
            fetch_details=True,
            request_delay=0.0,
            known_urls=known,
        )
        responses = {
            "https://www.techcareer.net/jobs?jobs[page]=1": _listing_html(
                PAGE_1_ITEMS, page=1, page_count=1
            ),
            "https://www.techcareer.net/jobs/detail/junior-frontend-developer-103": _detail_html(
                head={
                    "startDate": "2026-12-11",
                    "workPlaces": ["Uzaktan"],
                    "yearsOfExperiences": ["0-1 Yıl"],
                    "location": "İstanbul(Avr.) / Türkiye",
                },
                content={"description": "<p>React geliştirici.</p>"},
                payload_key="initialJobDetail",
            ),
        }
        with patch.object(scraper, "fetch_page", side_effect=lambda url: responses.get(url)) as mock_fetch:
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].title, "Junior Frontend Developer")
        self.assertEqual(results[0].job_type, "Yeni Mezun / Junior")
        self.assertEqual(results[0].work_model, "Uzaktan")
        requested = [c.args[0] for c in mock_fetch.call_args_list]
        self.assertNotIn("https://www.techcareer.net/jobs/detail/yazilim-gelistirme-stajyeri-101", requested)
        self.assertNotIn("https://www.techcareer.net/jobs/detail/uzman-yardimcisi-siber-guvenlik-105", requested)

        # Sayfa 1 indirme hatası -> last_scrape_completed False
        scraper_fail = TechcareerScraper(max_pages=2, fetch_details=False, request_delay=0.0)
        with (
            patch.object(scraper_fail, "fetch_page", return_value=None),
            patch.object(scraper_fail, "close") as mock_close,
        ):
            fail_results = scraper_fail.scrape()
        self.assertEqual(fail_results, [])
        self.assertFalse(scraper_fail.last_scrape_completed)
        mock_close.assert_called_once()

        # Sayfa 2 indirme hatası -> kısmi tarama, last_scrape_completed False
        partial_pages = {
            "https://www.techcareer.net/jobs?jobs[page]=1": _listing_html(
                PAGE_1_ITEMS, page=1, page_count=2
            ),
            "https://www.techcareer.net/jobs?jobs[page]=2": None,
        }
        scraper_partial = TechcareerScraper(max_pages=2, fetch_details=False, request_delay=0.0)
        with patch.object(scraper_partial, "fetch_page", side_effect=lambda url: partial_pages.get(url)):
            partial_results = scraper_partial.scrape()
        self.assertEqual(len(partial_results), 3)
        self.assertFalse(scraper_partial.last_scrape_completed)

        # Geçersiz HTML (__NEXT_DATA__ yok) -> last_scrape_completed False
        scraper_bad_html = TechcareerScraper(max_pages=1, fetch_details=False, request_delay=0.0)
        with patch.object(scraper_bad_html, "fetch_page", return_value="<html><body>no next data</body></html>"):
            bad_results = scraper_bad_html.scrape()
        self.assertEqual(bad_results, [])
        self.assertFalse(scraper_bad_html.last_scrape_completed)


if __name__ == "__main__":
    unittest.main()
