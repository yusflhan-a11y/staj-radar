import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

from src.scrapers.youthall_scraper import YouthallScraper, _tr_lower

SAMPLE_PAGE_1_HTML = """
<!doctype html>
<html>
<body>
  <div class="jobs-list">
    <div class="jobs-row">
      <a class="jobs-row__link" href="/tr/job/alpha-backend-staj">
        <img class="jobs-row__logo" src="/assets/logos/alpha.png" alt="Alpha Tech" />
        <div class="jobs-row__title"><h5>Backend Stajyeri</h5></div>
        <div class="jobs-row__company">Alpha Tech</div>
        <div class="jobs-row__desc">Kısa liste açıklaması.</div>
        <span class="jobs-tag"><i class="fa fa-briefcase"></i> Stajyer</span>
        <span class="jobs-tag"><i class="fa fa-clock"></i> 31.12.2026</span>
        <span class="jobs-tag"><i class="fa fa-map-marker"></i> HİBRİT</span>
      </a>
    </div>
    <div class="jobs-row">
      <a class="jobs-row__link" href="/tr/job/beta-veri-staj">
        <div class="jobs-row__title"><h5>Veri Analitiği Stajyeri</h5></div>
        <div class="jobs-row__company">Beta Finans</div>
        <span class="jobs-tag"><i class="fa fa-map-marker"></i> İSTANBUL</span>
      </a>
    </div>
    <div class="jobs-row">
      <a class="jobs-row__link" href="/tr/job/broken-row">
        <div class="jobs-row__title"><h5>Şirketsiz Satır</h5></div>
      </a>
    </div>
  </div>
  <ul class="pagination">
    <li><a rel="next" href="/tr/is-ilanlari/?page=2">Sonraki</a></li>
  </ul>
</body>
</html>
"""

SAMPLE_PAGE_2_EMPTY_HTML = """
<!doctype html>
<html>
<body>
  <div class="jobs-list"></div>
</body>
</html>
"""

SAMPLE_PAGE_SINGLE_LAST_HTML = """
<!doctype html>
<html>
<body>
  <div class="jobs-row">
    <a class="jobs-row__link" href="/tr/job/gamma-son">
      <div class="jobs-row__title"><h5>Son Sayfa İlanı</h5></div>
      <div class="jobs-row__company">Gamma A.Ş.</div>
    </a>
  </div>
</body>
</html>
"""

SAMPLE_DETAIL_HTML = """
<!doctype html>
<html>
<head>
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "JobPosting",
  "datePosted": "2026-12-01"
}
</script>
</head>
<body>
  <dl class="jd-facts">
    <div class="jd-facts__row">
      <dt>LOKASYON</dt>
      <dd>
        İSTANBUL, Ankara, İzmir, istanbul, HİBRİT, UZAKTAN
        <details>
          <summary>+2 şehir daha</summary>
          Bursa, Antalya
        </details>
      </dd>
    </div>
    <div class="jd-facts__row">
      <dt>İLAN TÜRÜ</dt>
      <dd>Uzun Dönem Staj</dd>
    </div>
    <div class="jd-facts__row">
      <dt>DEPARTMAN</dt>
      <dd>Bilgi Teknolojileri</dd>
    </div>
    <div class="jd-facts__row">
      <dt>YAYINLANMA TARİHİ</dt>
      <dd>02.12.2026</dd>
    </div>
    <div class="jd-facts__row">
      <dt>SON BAŞVURU</dt>
      <dd>15 Ocak 2027</dd>
    </div>
  </dl>
  <div class="jd-prose">
    <p>3. sınıf ve 4. sınıf mühendislik öğrencileri başvurabilir. Python ve SQL bilen takım arkadaşları arıyoruz.</p>
    <p>Hibrit çalışma düzeninde haftada 2 gün ofise katılım beklenmektedir.</p>
  </div>
</body>
</html>
"""

SAMPLE_DETAIL_JSONLD_FALLBACK_HTML = """
<!doctype html>
<html>
<head>
<script type="application/ld+json">
[
  {
    "@type": "JobPosting",
    "description": "<p>JSON-LD üzerinden gelen açıklama metni.</p>",
    "datePosted": "2026-12-05",
    "jobLocationType": "TELECOMMUTE",
    "jobLocation": [
      {"@type": "Place", "address": {"addressLocality": "İzmir"}},
      {"@type": "Place", "address": {"addressRegion": "Ankara"}}
    ]
  }
]
</script>
</head>
<body>
  <dl class="jd-facts"></dl>
</body>
</html>
"""


class TestYouthallScraper(unittest.TestCase):
    def test_turkish_lowercase_and_split_locations_and_work_models(self) -> None:
        self.assertEqual(_tr_lower("İSTANBUL HİBRİT IĞDIR"), "istanbul hibrit ığdır")

        loc, cities, model = YouthallScraper._split_locations_and_work_models(
            ["HİBRİT", "İSTANBUL", "istanbul", "Ankara", "İzmir", "Bursa", "UZAKTAN", "Ofiste"]
        )
        # 'İSTANBUL' ve 'istanbul' aynı şehir olarak tekilleştirilmeli
        self.assertEqual(cities, ["İSTANBUL", "Ankara", "İzmir", "Bursa"])
        self.assertEqual(loc, "İSTANBUL, Ankara (+2 şehir)")
        self.assertEqual(model, "Hibrit / Uzaktan / Ofiste")

        # 20'den fazla şehir -> 'Tüm Türkiye'
        many_cities = [f"Şehir{i}" for i in range(1, 22)]
        loc_all, cities_all, model_all = YouthallScraper._split_locations_and_work_models(many_cities)
        self.assertEqual(loc_all, "Tüm Türkiye")
        self.assertEqual(len(cities_all), 21)
        self.assertIsNone(model_all)

    def test_parse_row_handles_turkish_tags_and_invalid_rows(self) -> None:
        scraper = YouthallScraper()
        soup = BeautifulSoup(SAMPLE_PAGE_1_HTML, "html.parser")
        rows = soup.select(".jobs-row")

        first = scraper._parse_row(rows[0])
        self.assertIsNotNone(first)
        self.assertEqual(first.title, "Backend Stajyeri")
        self.assertEqual(first.company_name, "Alpha Tech")
        self.assertEqual(str(first.job_url), "https://www.youthall.com/tr/job/alpha-backend-staj")
        self.assertEqual(
            str(first.company_logo_url),
            "https://www.youthall.com/assets/logos/alpha.png",
        )
        self.assertEqual(first.job_type, "Stajyer")
        self.assertEqual(first.application_deadline, "31.12.2026")
        # 'HİBRİT' Türkçe İ küçültme ile work_model='Hibrit' olmalı, location olmamalı
        self.assertEqual(first.work_model, "Hibrit")
        self.assertIsNone(first.location)

        second = scraper._parse_row(rows[1])
        self.assertIsNotNone(second)
        self.assertEqual(second.location, "İSTANBUL")
        self.assertEqual(second.all_locations, ["İSTANBUL"])

        # Şirketi eksik satır None döndürmeli
        self.assertIsNone(scraper._parse_row(rows[2]))

    def test_parse_detail_page_facts_summary_and_jsonld_fallback(self) -> None:
        scraper = YouthallScraper()
        base_row = BeautifulSoup(SAMPLE_PAGE_1_HTML, "html.parser").select(".jobs-row")[1]
        base_job = scraper._parse_row(base_row)
        self.assertIsNotNone(base_job)

        enriched = scraper._parse_detail_page(SAMPLE_DETAIL_HTML, base_job)
        self.assertEqual(enriched.work_model, "Hibrit / Uzaktan")
        self.assertEqual(enriched.all_locations, ["İSTANBUL", "Ankara", "İzmir", "Bursa", "Antalya"])
        self.assertEqual(enriched.location, "İSTANBUL, Ankara (+3 şehir)")
        self.assertEqual(enriched.job_type, "Uzun Dönem Staj")
        self.assertEqual(enriched.source_department, "Bilgi Teknolojileri")
        self.assertEqual(enriched.published_at, "02.12.2026")
        self.assertEqual(enriched.application_deadline, "15 Ocak 2027")
        self.assertIn("3. sınıf ve 4. sınıf", enriched.full_description)
        # '3.' sıra sayısı yüzünden cümle erken bölünmemeli
        self.assertIn("4. sınıf mühendislik öğrencileri", enriched.short_summary)

        # JSON-LD fallback testi
        jsonld_enriched = scraper._parse_detail_page(SAMPLE_DETAIL_JSONLD_FALLBACK_HTML, base_job)
        self.assertEqual(jsonld_enriched.work_model, "Uzaktan")
        self.assertEqual(jsonld_enriched.all_locations, ["İzmir", "Ankara"])
        self.assertEqual(jsonld_enriched.location, "İzmir, Ankara")
        self.assertEqual(jsonld_enriched.published_at, "2026-12-05")
        self.assertEqual(jsonld_enriched.full_description, "JSON-LD üzerinden gelen açıklama metni.")

    def test_parse_page_extracts_listings_and_next_link(self) -> None:
        scraper = YouthallScraper()
        listings, next_url = scraper._parse_page(SAMPLE_PAGE_1_HTML)
        self.assertEqual(len(listings), 2)
        self.assertEqual(next_url, "https://www.youthall.com/tr/is-ilanlari/?page=2")

        last_listings, last_next = scraper._parse_page(SAMPLE_PAGE_SINGLE_LAST_HTML)
        self.assertEqual(len(last_listings), 1)
        self.assertIsNone(last_next)

    def test_scrape_pagination_empty_page_and_known_urls_behavior(self) -> None:
        # 1. Sayfa 1 boşsa -> last_scrape_completed=False
        s_empty_p1 = YouthallScraper(max_pages=None, delay_seconds=0, fetch_details=False)
        with patch.object(s_empty_p1, "fetch_page", return_value=SAMPLE_PAGE_2_EMPTY_HTML):
            jobs_p1 = s_empty_p1.scrape()
        self.assertEqual(jobs_p1, [])
        self.assertFalse(s_empty_p1.last_scrape_completed)

        # 2. Sayfa 1 dolu, sayfa 2 boş döndüyse -> normal liste sonu, last_scrape_completed=True
        s_empty_p2 = YouthallScraper(max_pages=None, delay_seconds=0, fetch_details=False)
        with patch.object(
            s_empty_p2,
            "fetch_page",
            side_effect=[SAMPLE_PAGE_1_HTML, SAMPLE_PAGE_2_EMPTY_HTML],
        ):
            jobs_p2 = s_empty_p2.scrape()
        self.assertEqual(len(jobs_p2), 2)
        self.assertTrue(s_empty_p2.last_scrape_completed)

        # 3. Sayfa 2 HTTP hatası (None) dönerse -> kısmi tarama, last_scrape_completed=False
        s_err_p2 = YouthallScraper(max_pages=None, delay_seconds=0, fetch_details=False)
        with patch.object(
            s_err_p2,
            "fetch_page",
            side_effect=[SAMPLE_PAGE_1_HTML, None],
        ):
            jobs_err = s_err_p2.scrape()
        self.assertEqual(len(jobs_err), 2)
        self.assertFalse(s_err_p2.last_scrape_completed)

        # 4. known_urls verilen ilanlar için detay sayfası çekilmez
        known = {"https://www.youthall.com/tr/job/alpha-backend-staj"}
        s_known = YouthallScraper(
            max_pages=1,
            delay_seconds=0,
            detail_delay_seconds=0,
            fetch_details=True,
            known_urls=known,
        )
        with patch.object(
            s_known,
            "fetch_page",
            side_effect=[SAMPLE_PAGE_1_HTML, SAMPLE_DETAIL_HTML],
        ) as mock_fetch:
            new_only = s_known.scrape()
        self.assertEqual(len(new_only), 1)
        self.assertEqual(str(new_only[0].job_url), "https://www.youthall.com/tr/job/beta-veri-staj")
        self.assertEqual(mock_fetch.call_count, 2)


if __name__ == "__main__":
    unittest.main()
