import json
import unittest
from unittest.mock import patch

from src.scrapers.microfon_scraper import MicrofonScraper


def _make_listing_html(ssr_ads, ssr_highlights=None, anchors=None) -> str:
    payload = {
        "props": {
            "pageProps": {
                "ssrAds": ssr_ads,
                "ssrHihglights": ssr_highlights if ssr_highlights is not None else [],
            }
        }
    }
    anchor_html = "\n".join(
        f'<a href="{href}">İncele</a>' for href in (anchors or [])
    )
    return f"""<!doctype html>
<html lang="tr">
<head>
  <script id="__NEXT_DATA__" type="application/json">{json.dumps(payload, ensure_ascii=False)}</script>
</head>
<body>
  {anchor_html}
</body>
</html>"""


def _make_detail_html(company=None, form=None) -> str:
    payload = {
        "props": {
            "pageProps": {
                "advertisementDataServer": {
                    "company": company or {},
                    "form": form or {},
                }
            }
        }
    }
    return f"""<!doctype html>
<html lang="tr">
<head>
  <script id="__NEXT_DATA__" type="application/json">{json.dumps(payload, ensure_ascii=False)}</script>
</head>
<body></body>
</html>"""


SAMPLE_AD_OPEN_ONLINE = {
    "formId": "0fff29f7-80b1-4a14-9d69-1e45e0b148a1",
    "formIdentityNumber": "104197",
    "companySlug": "ingilizce-firsatim",
    "company": "İngilizce Fırsatım",
    "title": "Hayırlı Sabancı Desteğiyle İngilizce Fırsatım Programı 2027",
    "photo": "https://cdn.microfon.co/profiles/ingilizce.png",
    "banner": "https://cdn.microfon.co/banners/ingilizce-banner.png",
    "startDate": "2026-11-19T10:00:26Z",
    "dueDate": "2027-01-03T23:59:26Z",
    "isFree": True,
    "explanation": "<p>Üniversite öğrencilerine ücretsiz <b>İngilizce</b> gelişim programı.</p>",
    "tags": ["Program", "Online"],
    "isOpen": True,
}

SAMPLE_AD_INTERN_ONSITE = {
    "formId": "11111111-2222-3333-4444-555555555555",
    "formIdentityNumber": "105001",
    "companySlug": "teknolab",
    "company": "TeknoLab",
    "title": "Yazılım Geliştirme Staj Programı",
    "photo": "https://cdn.microfon.co/profiles/teknolab.png",
    "banner": "https://cdn.microfon.co/banners/teknolab-banner.png",
    "startDate": "2026-12-01T08:00:00Z",
    "dueDate": "2027-02-15T20:59:59Z",
    "isFree": True,
    "explanation": "<p>Backend ve frontend ekiplerinde staj deneyimi.</p>",
    "tags": ["Staj", "Yüzyüze"],
    "isOpen": True,
}

SAMPLE_AD_HYBRID_CLOSED = {
    "formId": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
    "formIdentityNumber": "104199",
    "companySlug": "lider-vakif",
    "company": "Lider Vakıf",
    "title": "Genç Liderlik Programı 1. Dönem",
    "photo": None,
    "banner": "https://cdn.microfon.co/banners/lider-banner.png",
    "startDate": "2026-10-01T09:00:00Z",
    "dueDate": "2026-11-01T23:59:59Z",
    "isFree": True,
    "explanation": "<p>Hibrit liderlik akademisi.</p>",
    "tags": ["Program", "Hibrit"],
    "isOpen": False,
}

SAMPLE_AD_DUPLICATE_IN_HIGHLIGHTS = {
    "formId": "0fff29f7-80b1-4a14-9d69-1e45e0b148a1",
    "formIdentityNumber": "104197",
    "company": "İngilizce Fırsatım",
    "title": "Hayırlı Sabancı Desteğiyle İngilizce Fırsatım Programı 2027",
    "photo": "https://cdn.microfon.co/profiles/ingilizce.png",
    "startDate": "2026-11-19T10:00:26Z",
    "dueDate": "2027-01-03T23:59:26Z",
    "explanation": "Kısa özet",
    "tags": ["Program", "Online"],
    "isOpen": True,
}

SAMPLE_AD_HIGHLIGHT_ONLY = {
    "formId": "99999999-8888-7777-6666-555555555555",
    "formIdentityNumber": "105999",
    "company": "Veri Akademi",
    "title": "Veri Bilimi Akademisi",
    "photo": "not-a-valid-url",
    "banner": "https://cdn.microfon.co/banners/veri.png",
    "startDate": "2026-12-05T12:00:00Z",
    "dueDate": "2027-01-20T23:59:00Z",
    "explanation": "<p>Veri analitiği ve makine öğrenmesi bootcamp programı.</p>",
    "tags": ["Program", "Hibrit"],
    "isOpen": True,
}

SAMPLE_AD_SENIOR_SPAM = {
    "formId": "77777777-6666-5555-4444-333333333333",
    "formIdentityNumber": "106001",
    "company": "Mega Holding",
    "title": "Senior Backend Lead",
    "photo": "https://cdn.microfon.co/profiles/mega.png",
    "startDate": "2026-12-10T09:00:00Z",
    "dueDate": "2027-01-10T23:59:00Z",
    "explanation": "<p>10 yıl deneyimli kıdemli mühendis.</p>",
    "tags": ["Yüzyüze"],
    "isOpen": True,
}

SAMPLE_AD_NOISE_PRIZE = {
    "formId": "88888888-7777-6666-5555-444444444444",
    "formIdentityNumber": "106002",
    "company": "Hukuk Vakfı",
    "title": "2026 Süreyya Ağaoğlu Hukuk Ödülü",
    "photo": "https://cdn.microfon.co/profiles/hukuk.png",
    "startDate": "2026-12-01T09:00:00Z",
    "dueDate": "2027-01-01T23:59:00Z",
    "explanation": "<p>Yıllık makale ödülü başvuruları.</p>",
    "tags": ["Online"],
    "isOpen": True,
}


class TestMicrofonScraper(unittest.TestCase):
    def test_dedup_across_ssr_ads_and_highlights_and_anchor_mapping(self):
        html = _make_listing_html(
            ssr_ads=[SAMPLE_AD_OPEN_ONLINE, SAMPLE_AD_INTERN_ONSITE],
            ssr_highlights=[SAMPLE_AD_DUPLICATE_IN_HIGHLIGHTS, SAMPLE_AD_HIGHLIGHT_ONLY],
            anchors=[
                "/program/hayirli-sabanci-destegiyle-ingilizce-firsatim-programi-2027-104197?ref=home",
                "https://microfon.co/program/yazilim-gelistirme-staj-programi-105001",
            ],
        )
        scraper = MicrofonScraper(max_pages=1, fetch_details=False, request_delay=0)
        with patch.object(scraper, "fetch_page", return_value=html):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(results), 3)

        by_url = {str(r.job_url): r for r in results}
        self.assertIn(
            "https://microfon.co/program/hayirli-sabanci-destegiyle-ingilizce-firsatim-programi-2027-104197",
            by_url,
        )
        self.assertIn(
            "https://microfon.co/program/yazilim-gelistirme-staj-programi-105001",
            by_url,
        )
        # Anchor eksik olduğunda slugified fallback URL üretilmeli
        self.assertIn(
            "https://microfon.co/program/veri-bilimi-akademisi-105999",
            by_url,
        )
        # Geçersiz photo yok sayılmalı, banner http(s) ise fallback olarak alınmalı
        veri_job = by_url["https://microfon.co/program/veri-bilimi-akademisi-105999"]
        self.assertEqual(str(veri_job.company_logo_url), "https://cdn.microfon.co/banners/veri.png")

    def test_is_open_filtering_default_and_include_closed(self):
        html = _make_listing_html(
            ssr_ads=[SAMPLE_AD_OPEN_ONLINE, SAMPLE_AD_HYBRID_CLOSED],
        )

        default_scraper = MicrofonScraper(max_pages=1, fetch_details=False, request_delay=0)
        with patch.object(default_scraper, "fetch_page", return_value=html):
            open_only = default_scraper.scrape()
        self.assertEqual(len(open_only), 1)
        self.assertEqual(open_only[0].company_name, "İngilizce Fırsatım")

        closed_scraper = MicrofonScraper(
            max_pages=1, fetch_details=False, request_delay=0, include_closed=True
        )
        with patch.object(closed_scraper, "fetch_page", return_value=html):
            with_closed = closed_scraper.scrape()
        self.assertEqual(len(with_closed), 2)
        closed_job = next(j for j in with_closed if j.company_name == "Lider Vakıf")
        self.assertEqual(closed_job.work_model, "Hibrit")
        self.assertEqual(
            str(closed_job.company_logo_url),
            "https://cdn.microfon.co/banners/lider-banner.png",
        )

    def test_work_model_tags_and_date_normalization(self):
        html = _make_listing_html(
            ssr_ads=[SAMPLE_AD_OPEN_ONLINE, SAMPLE_AD_INTERN_ONSITE, SAMPLE_AD_HYBRID_CLOSED],
        )
        scraper = MicrofonScraper(
            max_pages=1, fetch_details=False, request_delay=0, include_closed=True
        )
        with patch.object(scraper, "fetch_page", return_value=html):
            results = scraper.scrape()

        by_company = {r.company_name: r for r in results}

        online_job = by_company["İngilizce Fırsatım"]
        self.assertEqual(online_job.work_model, "Uzaktan")
        self.assertEqual(online_job.location, "Türkiye (Uzaktan)")
        self.assertEqual(online_job.published_at, "19.11.2026")
        self.assertEqual(online_job.application_deadline, "03.01.2027")
        self.assertEqual(
            str(online_job.company_logo_url),
            "https://cdn.microfon.co/profiles/ingilizce.png",
        )

        onsite_job = by_company["TeknoLab"]
        self.assertEqual(onsite_job.work_model, "Ofiste")
        self.assertEqual(onsite_job.published_at, "01.12.2026")
        self.assertEqual(onsite_job.application_deadline, "15.02.2027")

        hybrid_job = by_company["Lider Vakıf"]
        self.assertEqual(hybrid_job.work_model, "Hibrit")
        self.assertEqual(hybrid_job.application_deadline, "01.11.2026")

    def test_detail_enrichment_and_istanbul_normalization(self):
        listing_html = _make_listing_html(
            ssr_ads=[SAMPLE_AD_INTERN_ONSITE],
            anchors=["/program/yazilim-gelistirme-staj-programi-105001"],
        )
        detail_html = _make_detail_html(
            company={
                "title": "TeknoLab Bilişim A.Ş.",
                "photo": "https://cdn.microfon.co/profiles/teknolab-hd.png",
                "location": "İstanbul Asya",
            },
            form={
                "title": "Yazılım Geliştirme Staj Programı",
                "explanation": "<p>Python ve React ile gerçek projelerde görev al.</p>",
                "shortExplanation": "Genç yeteneklere yönelik uygulamalı staj.",
                "applicationConditions": "<ul><li>3. veya 4. sınıf öğrencisi</li></ul>",
                "startDateTime": "2026-12-02T10:00:00Z",
                "dueDateTime": "2027-03-01T23:59:00Z",
                "isOpen": True,
            },
        )

        def fake_fetch(url: str):
            if url == "https://microfon.co/program":
                return listing_html
            if url == "https://microfon.co/program/yazilim-gelistirme-staj-programi-105001":
                return detail_html
            return None

        scraper = MicrofonScraper(max_pages=1, fetch_details=True, request_delay=0)
        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        self.assertEqual(len(results), 1)
        job = results[0]
        self.assertEqual(job.company_name, "TeknoLab Bilişim A.Ş.")
        self.assertEqual(
            str(job.company_logo_url),
            "https://cdn.microfon.co/profiles/teknolab-hd.png",
        )
        self.assertEqual(job.location, "İstanbul (Anadolu)")
        self.assertEqual(job.all_locations, ["İstanbul"])
        self.assertNotIn("Asya", job.location)
        self.assertNotIn("Asya", job.all_locations)
        self.assertEqual(job.published_at, "02.12.2026")
        self.assertEqual(job.application_deadline, "01.03.2027")
        self.assertEqual(job.short_summary, "Genç yeteneklere yönelik uygulamalı staj.")
        self.assertIn("Python ve React", job.full_description)
        self.assertIn("Başvuru Koşulları:", job.full_description)
        self.assertIn("3. veya 4. sınıf öğrencisi", job.full_description)

        # Avrupa ve virgülle ayrılmış "İstanbul, Asya" kontrolü
        loc_avr, cities_avr = MicrofonScraper._normalize_location_text("İstanbul Avr.")
        self.assertEqual(loc_avr, "İstanbul (Avrupa)")
        self.assertEqual(cities_avr, ["İstanbul"])

        loc_comma, cities_comma = MicrofonScraper._normalize_location_text("İstanbul, Asya")
        self.assertEqual(loc_comma, "İstanbul (Anadolu)")
        self.assertEqual(cities_comma, ["İstanbul"])

        loc_bare, cities_bare = MicrofonScraper._normalize_location_text("Asya")
        self.assertIsNone(loc_bare)
        self.assertEqual(cities_bare, [])

    def test_known_urls_skip_and_last_scrape_completed_flag(self):
        listing_html = _make_listing_html(
            ssr_ads=[SAMPLE_AD_OPEN_ONLINE, SAMPLE_AD_INTERN_ONSITE],
            anchors=[
                "/program/hayirli-sabanci-destegiyle-ingilizce-firsatim-programi-2027-104197",
                "/program/yazilim-gelistirme-staj-programi-105001",
            ],
        )
        known_url = "https://microfon.co/program/hayirli-sabanci-destegiyle-ingilizce-firsatim-programi-2027-104197"
        new_url = "https://microfon.co/program/yazilim-gelistirme-staj-programi-105001"
        fetched_urls = []

        def fake_fetch(url: str):
            fetched_urls.append(url)
            if url == "https://microfon.co/program":
                return listing_html
            return _make_detail_html(company={"title": "TeknoLab"}, form={"isOpen": True})

        scraper = MicrofonScraper(
            max_pages=1,
            fetch_details=True,
            request_delay=0,
            known_urls={known_url},
        )
        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(results), 1)
        self.assertEqual(str(results[0].job_url), new_url)
        self.assertNotIn(known_url, fetched_urls)
        self.assertIn(new_url, fetched_urls)

        # Ağ hatasında last_scrape_completed False kalmalı ve close() çağrılmalı
        failing_scraper = MicrofonScraper(max_pages=1, fetch_details=False, request_delay=0)
        with patch.object(failing_scraper, "fetch_page", return_value=None), patch.object(
            failing_scraper, "close"
        ) as mock_close:
            empty = failing_scraper.scrape()
        self.assertEqual(empty, [])
        self.assertFalse(failing_scraper.last_scrape_completed)
        mock_close.assert_called_once()

        # __NEXT_DATA__ yoksa False kalmalı
        bad_scraper = MicrofonScraper(max_pages=1, fetch_details=False, request_delay=0)
        with patch.object(bad_scraper, "fetch_page", return_value="<html><body>boş</body></html>"):
            self.assertEqual(bad_scraper.scrape(), [])
        self.assertFalse(bad_scraper.last_scrape_completed)

    def test_only_internships_filter_and_job_type_assignment(self):
        html = _make_listing_html(
            ssr_ads=[SAMPLE_AD_OPEN_ONLINE, SAMPLE_AD_INTERN_ONSITE, SAMPLE_AD_HIGHLIGHT_ONLY],
        )

        all_scraper = MicrofonScraper(
            max_pages=1, fetch_details=False, only_internships=False, request_delay=0
        )
        with patch.object(all_scraper, "fetch_page", return_value=html):
            all_jobs = all_scraper.scrape()
        types_by_company = {j.company_name: j.job_type for j in all_jobs}
        self.assertEqual(types_by_company["TeknoLab"], "Stajyer")
        self.assertEqual(types_by_company["İngilizce Fırsatım"], "Genç Yetenek Programı")
        self.assertEqual(types_by_company["Veri Akademi"], "Genç Yetenek Programı")

        intern_scraper = MicrofonScraper(
            max_pages=1, fetch_details=False, only_internships=True, request_delay=0
        )
        with patch.object(intern_scraper, "fetch_page", return_value=html):
            intern_jobs = intern_scraper.scrape()
        self.assertEqual(len(intern_jobs), 1)
        self.assertEqual(intern_jobs[0].company_name, "TeknoLab")
        self.assertEqual(intern_jobs[0].job_type, "Stajyer")

    def test_senior_and_noise_filtering_and_duplicate_pagination_stops(self):
        page_html = _make_listing_html(
            ssr_ads=[SAMPLE_AD_OPEN_ONLINE, SAMPLE_AD_SENIOR_SPAM, SAMPLE_AD_NOISE_PRIZE],
        )
        calls = []

        def fake_fetch(url: str):
            calls.append(url)
            return page_html

        # max_pages=3 verilse bile 2. sayfa aynı ID'leri döndürdüğü için durmalı
        scraper = MicrofonScraper(max_pages=3, fetch_details=False, request_delay=0)
        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], "https://microfon.co/program")
        self.assertEqual(calls[1], "https://microfon.co/program?page=2")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].company_name, "İngilizce Fırsatım")

    def test_detail_closed_overrides_listing_open(self):
        listing_html = _make_listing_html(
            ssr_ads=[SAMPLE_AD_OPEN_ONLINE],
            anchors=[
                "/program/hayirli-sabanci-destegiyle-ingilizce-firsatim-programi-2027-104197"
            ],
        )
        detail_closed_html = _make_detail_html(
            company={"title": "İngilizce Fırsatım"},
            form={"isOpen": False},
        )

        def fake_fetch(url: str):
            return listing_html if url == "https://microfon.co/program" else detail_closed_html

        scraper = MicrofonScraper(max_pages=1, fetch_details=True, request_delay=0)
        with patch.object(scraper, "fetch_page", side_effect=fake_fetch):
            results = scraper.scrape()

        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(results, [])


if __name__ == "__main__":
    unittest.main()
