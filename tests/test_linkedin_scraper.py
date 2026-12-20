import unittest
from unittest.mock import MagicMock, patch

import httpx

from src.models.job import RawJobListing
from src.scrapers.linkedin_scraper import LinkedInScraper

LISTING_KEYWORD_STAJYER_HTML = """
<!doctype html>
<html lang="tr">
<body>
  <ul class="jobs-search__results-list">
    <li>
      <div class="base-card">
        <a class="base-card__full-link" href="https://tr.linkedin.com/jobs/view/yazilim-stajyeri-at-teknolab-4001001?position=1&amp;refId=abc123&amp;trackingId=xyz#details">
          <span>Yazılım Stajyeri</span>
        </a>
        <div class="search-entity-media">
          <img data-delayed-url="https://media.licdn.com/dms/image/teknolab-logo.jpg" src="data:image/gif;base64,R0lGODlh" alt="TeknoLab" />
        </div>
        <h3 class="base-search-card__title">Yazılım Stajyeri</h3>
        <h4 class="base-search-card__subtitle">TeknoLab A.Ş.</h4>
        <span class="job-search-card__location">İstanbul Asya, Türkiye</span>
        <time datetime="2026-12-15">2 gün önce</time>
      </div>
    </li>
    <li>
      <div class="base-card">
        <a class="base-card__full-link" href="https://tr.linkedin.com/jobs/view/senior-software-engineer-at-mega-4001002?refId=def456">
          <span>Senior Software Engineer</span>
        </a>
        <h3 class="base-search-card__title">Senior Software Engineer</h3>
        <h4 class="base-search-card__subtitle">MegaCorp</h4>
        <span class="job-search-card__location">İstanbul Avrupa, Türkiye</span>
        <time datetime="2026-12-14">3 gün önce</time>
      </div>
    </li>
    <li>
      <div class="base-card">
        <a class="base-card__full-link" href="https://www.linkedin.com/jobs/view/ustasi-4001003?refId=ghi789">
          <span>Elektrik Usta</span>
        </a>
        <h3 class="base-search-card__title">Elektrik Usta</h3>
        <h4 class="base-search-card__subtitle">Atölye Ltd.</h4>
        <span class="job-search-card__location">Ankara, Türkiye</span>
        <time datetime="2026-12-13">4 gün önce</time>
      </div>
    </li>
    <li>
      <div class="base-card">
        <a class="base-card__full-link" href="https://example.com/jobs/view/fake-9999999">
          <span>Fake External Intern</span>
        </a>
        <h3 class="base-search-card__title">Fake External Intern</h3>
        <h4 class="base-search-card__subtitle">Fake Co</h4>
      </div>
    </li>
    <li>
      <div class="base-card">
        <a class="base-card__full-link" href="https://tr.linkedin.com/company/some-company">
          <span>Not a Job View</span>
        </a>
        <h3 class="base-search-card__title">Not a Job View Intern</h3>
        <h4 class="base-search-card__subtitle">Some Co</h4>
      </div>
    </li>
  </ul>
</body>
</html>
"""

LISTING_KEYWORD_INTERN_HTML = """
<!doctype html>
<html lang="tr">
<body>
  <ul class="jobs-search__results-list">
    <li>
      <!-- Aynı ilan kimliği (4001001) farklı alt alan adı / slug ile tekilleştirilmeli -->
      <div class="base-card">
        <a class="base-card__full-link" href="https://www.linkedin.com/jobs/view/software-intern-4001001?trackingId=dup">
          <span>Yazılım Stajyeri</span>
        </a>
        <h3 class="base-search-card__title">Yazılım Stajyeri</h3>
        <h4 class="base-search-card__subtitle">TeknoLab A.Ş.</h4>
        <span class="job-search-card__location">İstanbul(Asya) / Türkiye</span>
        <time datetime="2026-12-15">2 gün önce</time>
      </div>
    </li>
    <li>
      <div class="base-card">
        <a class="base-card__full-link" href="https://tr.linkedin.com/jobs/view/financial-control-intern-at-fintech-4002002?refId=fin123">
          <span>Financial Control Intern</span>
        </a>
        <div class="search-entity-media">
          <img data-delayed-url="data:image/gif;base64,R0lGODlh" src="https://media.licdn.com/dms/image/fintech.png" alt="FinTech" />
        </div>
        <h3 class="base-search-card__title">Financial Control Intern</h3>
        <h4 class="base-search-card__subtitle">FinTech TR</h4>
        <span class="job-search-card__location">İstanbul(Avr.), Turkey</span>
        <time datetime="2026-12-16">1 gün önce</time>
      </div>
    </li>
    <li>
      <div class="base-card">
        <a class="base-card__full-link" href="https://tr.linkedin.com/jobs/view/satis-muduru-4002003?refId=mud123">
          <span>Bölge Müdürü</span>
        </a>
        <h3 class="base-search-card__title">Bölge Müdürü</h3>
        <h4 class="base-search-card__subtitle">Holding A.Ş.</h4>
        <span class="job-search-card__location">İzmir, Türkiye</span>
      </div>
    </li>
  </ul>
</body>
</html>
"""

DETAIL_JSONLD_DICT_LOCATION_HTML = """
<!doctype html>
<html lang="tr">
<head>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    "title": "Financial Control Intern",
    "description": "&lt;p&gt;Join our finance team in Istanbul.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Monthly reporting support&lt;/li&gt;&lt;li&gt;Excel and SQL basics&lt;/li&gt;&lt;/ul&gt;",
    "datePosted": "2026-12-16T08:00:00.000Z",
    "validThrough": "2027-01-15T23:59:59.000Z",
    "employmentType": "INTERN",
    "industry": "Financial Services",
    "jobLocationType": "TELECOMMUTE",
    "image": "https://media.licdn.com/dms/image/fintech-banner.png",
    "hiringOrganization": {
      "@type": "Organization",
      "name": "FinTech TR A.Ş.",
      "logo": "https://media.licdn.com/dms/image/fintech-org.png"
    },
    "jobLocation": {
      "@type": "Place",
      "address": {
        "@type": "PostalAddress",
        "addressLocality": "İstanbul (Avr.)",
        "addressRegion": "İstanbul",
        "addressCountry": "TR"
      }
    }
  }
  </script>
</head>
<body></body>
</html>
"""

DETAIL_JSONLD_LIST_LOCATION_HTML = """
<!doctype html>
<html lang="tr">
<head>
  <script type="application/ld+json">
  {
    "@graph": [
      {
        "@type": "BreadcrumbList"
      },
      {
        "@type": "JobPosting",
        "title": "Yazılım Stajyeri",
        "description": "<p>Python ve TypeScript ekiplerimizle <b>hibrit</b> çalışma düzeninde proje geliştirin.</p>",
        "datePosted": "2026-12-15",
        "validThrough": "2027-01-10",
        "employmentType": ["INTERN", "PART_TIME"],
        "industry": ["Software Development", "Information Technology"],
        "hiringOrganization": {
          "@type": "Organization",
          "name": "TeknoLab Bilişim",
          "logo": "https://media.licdn.com/dms/image/teknolab-hd.png"
        },
        "jobLocation": [
          {
            "@type": "Place",
            "address": {
              "@type": "PostalAddress",
              "addressLocality": "İstanbul Asya",
              "addressRegion": "İstanbul"
            }
          },
          {
            "@type": "Place",
            "address": {
              "@type": "PostalAddress",
              "addressLocality": "Ankara",
              "addressRegion": "Türkiye"
            }
          }
        ]
      }
    ]
  }
  </script>
</head>
<body></body>
</html>
"""

DETAIL_FALLBACK_MARKUP_HTML = """
<!doctype html>
<html lang="tr">
<head>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    "title": "Marketing Intern",
    "employmentType": "INTERN",
    "hiringOrganization": {
      "@type": "Organization",
      "name": "Brand Studio"
    }
  }
  </script>
</head>
<body>
  <div class="show-more-less-html__markup">
    <p>Sosyal medya içerik üretimi ve kampanya analizi konusunda destek olacak stajyer arıyoruz.</p>
    <ul>
      <li>İletişim becerisi yüksek</li>
      <li>Haftada 3 gün uygun</li>
    </ul>
  </div>
</body>
</html>
"""


class TestLinkedInScraper(unittest.TestCase):
    def test_search_url_uses_public_ssr_not_guest_api(self):
        url = LinkedInScraper._search_url("stajyer")
        self.assertEqual(
            url,
            "https://www.linkedin.com/jobs/search?keywords=stajyer&location=T%C3%BCrkiye",
        )
        self.assertNotIn("seeMoreJobPostings", url)
        self.assertNotIn("jobs-guest", url)

    def test_listing_card_extraction_and_canonical_url_stripping(self):
        scraper = LinkedInScraper(max_pages=1, fetch_details=False, request_delay=0)
        cards = scraper._parse_listing_page(LISTING_KEYWORD_STAJYER_HTML)

        # Fake external link ve /company/ linki elenmeli; 3 LinkedIn job-view kartı kalmalı
        self.assertEqual(len(cards), 3)

        first = cards[0]
        self.assertIsInstance(first, RawJobListing)
        self.assertEqual(
            str(first.job_url),
            "https://tr.linkedin.com/jobs/view/yazilim-stajyeri-at-teknolab-4001001",
        )
        self.assertNotIn("?", str(first.job_url))
        self.assertNotIn("#", str(first.job_url))
        self.assertEqual(first.title, "Yazılım Stajyeri")
        self.assertEqual(first.company_name, "TeknoLab A.Ş.")
        self.assertEqual(first.location, "İstanbul (Anadolu)")
        self.assertNotIn("Asya", first.location or "")
        self.assertEqual(first.all_locations, ["İstanbul"])
        self.assertEqual(first.published_at, "15.12.2026")
        self.assertEqual(
            str(first.company_logo_url),
            "https://media.licdn.com/dms/image/teknolab-logo.jpg",
        )
        self.assertEqual(first.source_platform, "LinkedIn")
        self.assertEqual(first.job_type, "Stajyer")

    def test_logo_ignores_data_uri_and_falls_back_to_src(self):
        scraper = LinkedInScraper(max_pages=1, fetch_details=False, request_delay=0)
        cards = scraper._parse_listing_page(LISTING_KEYWORD_INTERN_HTML)
        fintech_card = next(c for c in cards if "Financial Control" in c.title)
        self.assertEqual(
            str(fintech_card.company_logo_url),
            "https://media.licdn.com/dms/image/fintech.png",
        )
        self.assertIsNone(scraper._clean_logo_url("data:image/png;base64,AAAA"))
        self.assertIsNone(scraper._clean_logo_url("javascript:alert(1)"))
        self.assertIsNone(scraper._clean_logo_url("not-a-valid-scheme:123"))

    def test_jsonld_detail_parsing_dict_location_and_telecommute(self):
        scraper = LinkedInScraper(fetch_details=True, request_delay=0)
        base_job = RawJobListing(
            title="Financial Control Intern",
            company_name="FinTech TR",
            job_url="https://tr.linkedin.com/jobs/view/financial-control-intern-at-fintech-4002002",
            location="İstanbul (Avrupa)",
            all_locations=["İstanbul"],
            source_platform="LinkedIn",
        )

        enriched, raw_emp = scraper._parse_detail_with_meta(
            DETAIL_JSONLD_DICT_LOCATION_HTML, base_job
        )
        self.assertEqual(raw_emp, "INTERN")
        self.assertEqual(enriched.company_name, "FinTech TR A.Ş.")
        self.assertEqual(
            str(enriched.company_logo_url),
            "https://media.licdn.com/dms/image/fintech-banner.png",
        )
        self.assertEqual(enriched.work_model, "Uzaktan")
        self.assertEqual(enriched.job_type, "Stajyer")
        self.assertEqual(enriched.source_department, "Financial Services")
        self.assertEqual(enriched.published_at, "16.12.2026")
        self.assertEqual(enriched.application_deadline, "15.01.2027")
        self.assertEqual(enriched.location, "İstanbul (Avrupa)")
        self.assertEqual(enriched.all_locations, ["İstanbul"])
        self.assertIn("Join our finance team in Istanbul.", enriched.full_description or "")
        self.assertIn("Monthly reporting support", enriched.full_description or "")
        self.assertNotIn("<p>", enriched.full_description or "")
        self.assertNotIn("&lt;", enriched.full_description or "")
        self.assertTrue(enriched.short_summary)

    def test_jsonld_detail_parsing_list_location_and_graph(self):
        scraper = LinkedInScraper(fetch_details=True, request_delay=0)
        base_job = RawJobListing(
            title="Yazılım Stajyeri",
            company_name="TeknoLab A.Ş.",
            job_url="https://tr.linkedin.com/jobs/view/yazilim-stajyeri-at-teknolab-4001001",
            source_platform="LinkedIn",
        )

        enriched, raw_emp = scraper._parse_detail_with_meta(
            DETAIL_JSONLD_LIST_LOCATION_HTML, base_job
        )
        self.assertEqual(raw_emp, "INTERN, PART_TIME")
        self.assertEqual(enriched.job_type, "Stajyer")
        self.assertEqual(enriched.work_model, "Hibrit")
        self.assertEqual(enriched.location, "İstanbul (Anadolu), Ankara")
        self.assertNotIn("Asya", enriched.location or "")
        self.assertEqual(enriched.all_locations, ["İstanbul", "Ankara"])
        self.assertEqual(
            enriched.source_department,
            "Software Development, Information Technology",
        )
        self.assertEqual(
            str(enriched.company_logo_url),
            "https://media.licdn.com/dms/image/teknolab-hd.png",
        )
        self.assertEqual(enriched.published_at, "15.12.2026")
        self.assertEqual(enriched.application_deadline, "10.01.2027")

    def test_employment_type_mapping(self):
        cases = [
            ("INTERN", "Analyst", "Stajyer"),
            ("PART_TIME", "Öğrenci Asistan", "Yarı Zamanlı"),
            ("FULL_TIME", "Yeni Mezun Mühendis", "Tam Zamanlı"),
            ("TEMPORARY", "Dönemsel Destek", "Dönemsel"),
            ("CONTRACTOR", "Junior Developer", "Proje Bazlı"),
            ("VOLUNTEER", "Student Volunteer", "Gönüllü"),
            (None, "Marketing Intern", "Stajyer"),
            (None, "İnsan Kaynakları Stajyeri", "Stajyer"),
            ("FULL_TIME", "Yazılım Stajyeri", "Stajyer"),
        ]
        for raw_emp, title, expected in cases:
            with self.subTest(raw_emp=raw_emp, title=title):
                mapped, _ = LinkedInScraper._normalize_job_type(raw_emp, title=title)
                self.assertEqual(mapped, expected)

    def test_fallback_to_show_more_less_markup_when_jsonld_lacks_description(self):
        scraper = LinkedInScraper(fetch_details=True, request_delay=0)
        base_job = RawJobListing(
            title="Marketing Intern",
            company_name="Brand Studio",
            job_url="https://tr.linkedin.com/jobs/view/marketing-intern-4003003",
            source_platform="LinkedIn",
        )
        enriched, _ = scraper._parse_detail_with_meta(DETAIL_FALLBACK_MARKUP_HTML, base_job)
        self.assertIn("Sosyal medya içerik üretimi", enriched.full_description or "")
        self.assertIn("Haftada 3 gün uygun", enriched.full_description or "")
        self.assertNotIn("<p>", enriched.full_description or "")
        self.assertIsNotNone(enriched.short_summary)

    def test_detail_429_graceful_fallback_and_stops_further_detail_requests(self):
        listing_html = """
        <html><body>
          <div class="base-card">
            <a class="base-card__full-link" href="https://tr.linkedin.com/jobs/view/yazilim-stajyeri-5001"></a>
            <h3 class="base-search-card__title">Yazılım Stajyeri</h3>
            <h4 class="base-search-card__subtitle">Alpha Co</h4>
            <span class="job-search-card__location">İstanbul Asya, Türkiye</span>
          </div>
          <div class="base-card">
            <a class="base-card__full-link" href="https://tr.linkedin.com/jobs/view/veri-stajyeri-5002"></a>
            <h3 class="base-search-card__title">Veri Bilimi Stajyeri</h3>
            <h4 class="base-search-card__subtitle">Beta Co</h4>
            <span class="job-search-card__location">Ankara, Türkiye</span>
          </div>
          <div class="base-card">
            <a class="base-card__full-link" href="https://tr.linkedin.com/jobs/view/finans-intern-5003"></a>
            <h3 class="base-search-card__title">Finance Intern</h3>
            <h4 class="base-search-card__subtitle">Gamma Co</h4>
            <span class="job-search-card__location">İzmir, Türkiye</span>
          </div>
        </body></html>
        """

        scraper = LinkedInScraper(max_pages=1, fetch_details=True, request_delay=0)

        rate_limit_response = MagicMock(spec=httpx.Response)
        rate_limit_response.status_code = 429

        mock_client = MagicMock()
        mock_client.is_closed = False
        mock_client.get.return_value = rate_limit_response
        scraper._client = mock_client

        with patch.object(scraper, "fetch_page", return_value=listing_html):
            jobs = scraper.scrape()

        # İlk detay isteğinde 429 alınmalı ve kalan 2 kart için detay isteği ATILMAMALI
        self.assertEqual(mock_client.get.call_count, 1)
        self.assertTrue(scraper._detail_rate_limited)
        # Tarama çökmemeli ve liste kartı verisiyle 3 ilan dönmeli
        self.assertTrue(scraper.last_scrape_completed)
        self.assertEqual(len(jobs), 3)
        self.assertEqual([j.company_name for j in jobs], ["Alpha Co", "Beta Co", "Gamma Co"])
        self.assertEqual(jobs[0].location, "İstanbul (Anadolu)")
        mock_client.close.assert_called_once()

    def test_istanbul_normalization_never_outputs_asya(self):
        cases = [
            ("İstanbul Asya", "İstanbul (Anadolu)", ["İstanbul"]),
            ("İstanbul(Asya)", "İstanbul (Anadolu)", ["İstanbul"]),
            ("İstanbul (Asya), Türkiye", "İstanbul (Anadolu)", ["İstanbul"]),
            ("İstanbul, Asya, Turkey", "İstanbul (Anadolu)", ["İstanbul"]),
            ("İstanbul Anadolu / Türkiye", "İstanbul (Anadolu)", ["İstanbul"]),
            ("İstanbul Avrupa", "İstanbul (Avrupa)", ["İstanbul"]),
            ("İstanbul(Avr.)", "İstanbul (Avrupa)", ["İstanbul"]),
            ("İstanbul (Avr.), Türkiye", "İstanbul (Avrupa)", ["İstanbul"]),
            ("İstanbul, Turkey", "İstanbul", ["İstanbul"]),
            ("Ankara, Türkiye", "Ankara", ["Ankara"]),
            ("İzmir / Türkiye", "İzmir", ["İzmir"]),
            ("Türkiye", "Tüm Türkiye", []),
        ]
        for raw, expected_loc, expected_cities in cases:
            with self.subTest(raw=raw):
                loc, cities = LinkedInScraper._normalize_location_text(raw)
                self.assertEqual(loc, expected_loc)
                self.assertEqual(cities, expected_cities)
                self.assertNotIn("Asya", loc or "")
                self.assertTrue(all("Asya" not in c for c in cities))

    def test_relevance_filtering_rejects_senior_and_keeps_student_roles(self):
        # Varsayılan mod (only_internships=False)
        self.assertTrue(LinkedInScraper._is_relevant_listing("Financial Control Intern"))
        self.assertTrue(LinkedInScraper._is_relevant_listing("Yazılım Stajyeri"))
        self.assertTrue(LinkedInScraper._is_relevant_listing("Yeni Mezun Mühendis"))
        self.assertTrue(LinkedInScraper._is_relevant_listing("Pazarlama Uzman Yardımcısı"))
        self.assertTrue(LinkedInScraper._is_relevant_listing("Junior Backend Developer"))
        self.assertTrue(LinkedInScraper._is_relevant_listing("Marketing Manager Intern"))
        self.assertTrue(
            LinkedInScraper._is_relevant_listing("Data Analyst", raw_employment_type="INTERN")
        )

        # Reddedilmesi gereken kıdemli / alakasız roller
        self.assertFalse(LinkedInScraper._is_relevant_listing("Senior Software Engineer"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("Sr. Product Designer"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("Kıdemli Muhasebe Uzmanı"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("Müdür"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("Usta"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("Internal Audit Specialist"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("International Sales Manager"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("Team Lead"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("Software Architect"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("Marketing Director"))
        self.assertFalse(LinkedInScraper._is_relevant_listing("Software Engineer"))

        # Strict mod (only_internships=True)
        self.assertTrue(
            LinkedInScraper._is_relevant_listing("Yazılım Stajyeri", only_internships=True)
        )
        self.assertTrue(
            LinkedInScraper._is_relevant_listing("Data Science Trainee", only_internships=True)
        )
        self.assertTrue(
            LinkedInScraper._is_relevant_listing(
                "Business Analyst", raw_employment_type="INTERN", only_internships=True
            )
        )
        self.assertFalse(
            LinkedInScraper._is_relevant_listing("Pazarlama Uzman Yardımcısı", only_internships=True)
        )
        self.assertFalse(
            LinkedInScraper._is_relevant_listing("Yeni Mezun Mühendis", only_internships=True)
        )

    def test_known_urls_skipping_and_cross_keyword_deduplication(self):
        # 4002002 önceden kayıtlı -> atlanmalı
        known = {
            "https://tr.linkedin.com/jobs/view/financial-control-intern-at-fintech-4002002?refId=old"
        }
        scraper = LinkedInScraper(
            max_pages=2,
            fetch_details=True,
            request_delay=0,
            known_urls=known,
        )

        def fake_fetch(url: str):
            if "keywords=stajyer" in url:
                return LISTING_KEYWORD_STAJYER_HTML
            if "keywords=intern" in url:
                return LISTING_KEYWORD_INTERN_HTML
            return None

        detail_response = MagicMock(spec=httpx.Response)
        detail_response.status_code = 200
        detail_response.text = DETAIL_JSONLD_LIST_LOCATION_HTML
        detail_response.raise_for_status.return_value = None

        mock_client = MagicMock()
        mock_client.is_closed = False
        mock_client.get.return_value = detail_response
        scraper._client = mock_client

        with patch.object(scraper, "fetch_page", side_effect=fake_fetch) as mock_listing:
            jobs = scraper.scrape()

        # Her iki anahtar kelime sorgulandı
        self.assertEqual(mock_listing.call_count, 2)
        self.assertTrue(scraper.last_scrape_completed)

        # 4001001 tekilleştirildi, 4002002 known_urls ile atlandı, senior/usta/müdür elendi
        self.assertEqual(len(jobs), 1)
        self.assertEqual(
            str(jobs[0].job_url),
            "https://tr.linkedin.com/jobs/view/yazilim-stajyeri-at-teknolab-4001001",
        )
        # Sadece 4001001 için 1 detay isteği atılmalı (kıdemli/usta için istek atılmaz)
        self.assertEqual(mock_client.get.call_count, 1)
        mock_client.close.assert_called_once()

    def test_last_scrape_completed_flag_behavior(self):
        # Başarılı liste taraması -> True
        ok_scraper = LinkedInScraper(max_pages=1, fetch_details=False, request_delay=0)
        with patch.object(ok_scraper, "fetch_page", return_value=LISTING_KEYWORD_STAJYER_HTML):
            ok_jobs = ok_scraper.scrape()
        self.assertTrue(ok_scraper.last_scrape_completed)
        self.assertEqual(len(ok_jobs), 1)

        # Liste indirme hatası -> False
        fail_scraper = LinkedInScraper(max_pages=1, fetch_details=False, request_delay=0)
        with patch.object(fail_scraper, "fetch_page", return_value=None):
            fail_jobs = fail_scraper.scrape()
        self.assertFalse(fail_scraper.last_scrape_completed)
        self.assertEqual(fail_jobs, [])

        # İki keyword'den biri başarısızsa -> False
        partial_scraper = LinkedInScraper(max_pages=2, fetch_details=False, request_delay=0)
        with patch.object(
            partial_scraper,
            "fetch_page",
            side_effect=[LISTING_KEYWORD_STAJYER_HTML, None],
        ):
            partial_jobs = partial_scraper.scrape()
        self.assertFalse(partial_scraper.last_scrape_completed)
        self.assertEqual(len(partial_jobs), 1)

        # Boş / 0 kart dönen HTML -> False
        empty_scraper = LinkedInScraper(max_pages=1, fetch_details=False, request_delay=0)
        with patch.object(empty_scraper, "fetch_page", return_value="<html><body></body></html>"):
            empty_jobs = empty_scraper.scrape()
        self.assertFalse(empty_scraper.last_scrape_completed)
        self.assertEqual(empty_jobs, [])

    def test_neutral_title_kept_when_jsonld_employment_type_is_intern(self):
        listing_html = """
        <html><body>
          <div class="base-card">
            <a class="base-card__full-link" href="https://tr.linkedin.com/jobs/view/business-analyst-6001"></a>
            <h3 class="base-search-card__title">Business Analyst</h3>
            <h4 class="base-search-card__subtitle">Global Corp</h4>
            <span class="job-search-card__location">İstanbul, Türkiye</span>
          </div>
        </body></html>
        """
        detail_html = """
        <html><head>
          <script type="application/ld+json">
          {
            "@type": "JobPosting",
            "title": "Business Analyst",
            "employmentType": "INTERN",
            "description": "<p>6 month internship program.</p>"
          }
          </script>
        </head><body></body></html>
        """
        scraper = LinkedInScraper(
            max_pages=1, only_internships=True, fetch_details=True, request_delay=0
        )
        detail_response = MagicMock(spec=httpx.Response)
        detail_response.status_code = 200
        detail_response.text = detail_html
        detail_response.raise_for_status.return_value = None

        mock_client = MagicMock()
        mock_client.is_closed = False
        mock_client.get.return_value = detail_response
        scraper._client = mock_client

        with patch.object(scraper, "fetch_page", return_value=listing_html):
            jobs = scraper.scrape()

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].job_type, "Stajyer")


if __name__ == "__main__":
    unittest.main()
