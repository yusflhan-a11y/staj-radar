from unittest.mock import MagicMock

import pytest

from src.models.job import RawJobListing
from src.scrapers.isinolsun_scraper import IsinOlsunScraper

SAMPLE_LISTING_HTML = """
<html>
  <body>
    <article class="qwNd7a_card" data-job-id="1">
      <div class="qwNd7a_body">
        <img class="qwNd7a_logo" src="https://upload-isinolsun-com.mncdn.com/logo1.jpg" alt="Jimmy's" />
        <div class="qwNd7a_content">
          <h2 class="qwNd7a_title">
            <a class="qwNd7a_link" data-job-link="" href="/is-ilani/stajyer-asci-jimmys-0ioj1?utm_source=list&ref=abc">Stajyer Aşçı</a>
          </h2>
          <p class="qwNd7a_company" data-preview="company">Jimmy's Food&amp;Drink</p>
          <p class="qwNd7a_address" data-preview="address">Çankaya, Ankara, Türkiye</p>
          <div class="qwNd7a_tags"><span>Yarı Zamanlı</span></div>
        </div>
      </div>
      <span class="qwNd7a_status" data-card-status="true">15+ gün</span>
    </article>

    <article class="qwNd7a_card" data-job-id="2">
      <div class="qwNd7a_body">
        <img class="qwNd7a_logo" src="https://upload-isinolsun-com.mncdn.com/logo2.jpg" alt="Tech A.Ş." />
        <div class="qwNd7a_content">
          <h2 class="qwNd7a_title">
            <a class="qwNd7a_link" data-job-link="" href="/is-ilani/yazilim-stajyeri-tech-0ioj2">Yazılım Stajyeri</a>
          </h2>
          <p class="qwNd7a_company" data-preview="company">Tech A.Ş.</p>
          <p class="qwNd7a_address" data-preview="address">İstanbul (Asya)</p>
          <div class="qwNd7a_tags"><span>Hibrit</span></div>
        </div>
      </div>
      <time datetime="2026-12-10">10 Aralık 2026</time>
    </article>

    <!-- Mavi yaka / deneyimli ilanlar elenmeli -->
    <article class="qwNd7a_card" data-job-id="3">
      <h2 class="qwNd7a_title"><a data-job-link="" href="/is-ilani/ascibasi-0ioj3">Aşçıbaşı</a></h2>
      <p class="qwNd7a_company" data-preview="company">Restoran X</p>
    </article>
    <article class="qwNd7a_card" data-job-id="4">
      <h2 class="qwNd7a_title"><a data-job-link="" href="/is-ilani/yetistirilmek-uzere-garson-0ioj4">Yetiştirilmek Üzere Garson</a></h2>
      <p class="qwNd7a_company" data-preview="company">Kafe Y</p>
    </article>
    <article class="qwNd7a_card" data-job-id="5">
      <h2 class="qwNd7a_title"><a data-job-link="" href="/is-ilani/aday-sofor-0ioj5">Aday Şoför</a></h2>
      <p class="qwNd7a_company" data-preview="company">Lojistik Z</p>
    </article>
    <article class="qwNd7a_card" data-job-id="6">
      <h2 class="qwNd7a_title"><a data-job-link="" href="/is-ilani/muhasebe-uzmani-yeni-mezun-0ioj6">Muhasebe Uzmanı - Yeni Mezun</a></h2>
      <p class="qwNd7a_company" data-preview="company">Mali A.Ş.</p>
    </article>

    <!-- Yinelenen bağlantı tekilleştirilmeli -->
    <article class="qwNd7a_card" data-job-id="2-dup">
      <h2 class="qwNd7a_title"><a data-job-link="" href="/is-ilani/yazilim-stajyeri-tech-0ioj2?foo=bar">Yazılım Stajyeri</a></h2>
      <p class="qwNd7a_company" data-preview="company">Tech A.Ş.</p>
    </article>

    <!-- İlan dışı bağlantı elenmeli -->
    <a href="/is-ilanlari/ankara">Ankara İlanları</a>
    <a href="/firma-profil/tech-as-c123">Tech Profil</a>
  </body>
</html>
"""

SAMPLE_DETAIL_HTML = """
<html>
  <head>
    <meta property="og:image" content="https://isinolsun.com/images/logo-og.png" />
  </head>
  <body>
    <article class="_8UXHXa_detail">
      <header class="_8UXHXa_head">
        <img class="_8UXHXa_logo" src="https://upload-isinolsun-com.mncdn.com/tech-detail-logo.jpg" />
        <h1 class="_8UXHXa_titles" id="job-detail-title">
          <span class="_8UXHXa_title">Uzun Dönem Yazılım Stajyeri</span>
          <a class="_8UXHXa_company" href="/firma-profil/tech-as-c123">Tech Bilişim A.Ş.</a>
        </h1>
        <p class="_8UXHXa_address">
          <span class="_8UXHXa_addressText">İstanbul Avr., Türkiye</span>
          <a class="_8UXHXa_mapLink">Haritada Gör</a>
        </p>
      </header>
      <div class="_8UXHXa_description">
        <p>Python ve FastAPI projelerinde görev alacak üniversite öğrencisi arıyoruz.</p>
        <p>Haftada en az 3 gün hibrit çalışma imkanı sunulmaktadır.</p>
      </div>
      <dl>
        <dt>Çalışma Türü</dt>
        <dd>Uzaktan</dd>
        <dt>Yayınlanma Tarihi</dt>
        <dd>12 Aralık 2026</dd>
        <dt>Son Başvuru Tarihi</dt>
        <dd>2027-01-15</dd>
      </dl>
    </article>
  </body>
</html>
"""


def test_parse_page_filters_blue_collar_and_deduplicates():
    scraper = IsinOlsunScraper(fetch_details=False)
    jobs = scraper._parse_page(SAMPLE_LISTING_HTML)

    assert len(jobs) == 2
    urls = [str(j.job_url) for j in jobs]
    assert "https://isinolsun.com/is-ilani/stajyer-asci-jimmys-0ioj1" in urls
    assert "https://isinolsun.com/is-ilani/yazilim-stajyeri-tech-0ioj2" in urls

    first = jobs[0]
    assert first.title == "Stajyer Aşçı"
    assert first.company_name == "Jimmy's Food&Drink"
    assert first.location == "Çankaya, Ankara"
    assert first.all_locations == ["Çankaya", "Ankara"]
    assert first.published_at is None  # '15+ gün' göreli değer -> None
    assert first.job_type == "Yarı Zamanlı"
    assert first.source_platform == "İşin Olsun"

    second = jobs[1]
    assert second.location == "İstanbul (Anadolu)"
    assert "Asya" not in (second.location or "")
    assert second.all_locations == ["İstanbul"]
    assert second.work_model == "Hibrit"
    assert second.published_at == "10.12.2026"
    assert second.job_type == "Stajyer"


@pytest.mark.parametrize(
    "title,expected",
    [
        ("Stajyer Aşçı", True),
        ("Uzun Dönem Stajyer", True),
        ("Yazılım Stajyeri", True),
        ("Stajyer Doktor", True),
        ("Muhasebe Stajyeri", True),
        ("Backend Intern", True),
        ("Yetiştirilmek Üzere Yazılım Destek", True),
        ("Garson (Öğrenci)", True),
        ("Kurye Stajyeri", True),
        ("Usta", False),
        ("Kalfa", False),
        ("Şoför", False),
        ("Kıdemli Muhasebe Uzmanı", False),
        ("Senior Python Developer", False),
        ("Mağaza Müdürü", False),
        ("Aşçıbaşı", False),
        ("Yetiştirilmek Üzere Garson", False),
        ("Bulaşıkçı", False),
        ("Temizlik Görevlisi", False),
        ("Güvenlik Görevlisi", False),
        ("Depocu", False),
        ("Forklift Operatörü", False),
        ("Yetiştirilmek Üzere Sekreter", False),
        ("Muhasebe Uzmanı - Yeni Mezun", False),
        ("Aday Kurye", False),
    ],
)
def test_student_title_filter(title, expected):
    assert IsinOlsunScraper._is_valid_student_title(title) is expected


@pytest.mark.parametrize(
    "raw_loc,expected_display,expected_cities",
    [
        ("İstanbul Anadolu", "İstanbul (Anadolu)", ["İstanbul"]),
        ("İstanbul (Asya)", "İstanbul (Anadolu)", ["İstanbul"]),
        ("İstanbul Asya / Türkiye", "İstanbul (Anadolu)", ["İstanbul"]),
        ("İstanbul Avrupa", "İstanbul (Avrupa)", ["İstanbul"]),
        ("İstanbul (Avr.)", "İstanbul (Avrupa)", ["İstanbul"]),
        ("İstanbul Avr, Türkiye", "İstanbul (Avrupa)", ["İstanbul"]),
        ("Kadıköy, İstanbul (Asya), Türkiye", "Kadıköy, İstanbul (Anadolu)", ["Kadıköy", "İstanbul"]),
        ("Ankara, Türkiye", "Ankara", ["Ankara"]),
        ("Türkiye Geneli", "Tüm Türkiye", []),
    ],
)
def test_istanbul_and_country_location_normalization(raw_loc, expected_display, expected_cities):
    display, cities = IsinOlsunScraper._normalize_location_text(raw_loc)
    assert display == expected_display
    assert cities == expected_cities
    assert "Asya" not in (display or "")
    assert all("Asya" not in c for c in cities)


def test_parse_detail_page_enriches_fields():
    scraper = IsinOlsunScraper(fetch_details=True)
    base_job = RawJobListing(
        title="Yazılım Stajyeri",
        company_name="Tech A.Ş.",
        job_url="https://isinolsun.com/is-ilani/yazilim-stajyeri-tech-0ioj2",
        location="İstanbul (Anadolu)",
        all_locations=["İstanbul"],
        source_platform="İşin Olsun",
    )
    enriched = scraper._parse_detail_page(SAMPLE_DETAIL_HTML, base_job)

    assert enriched.title == "Uzun Dönem Yazılım Stajyeri"
    assert enriched.company_name == "Tech Bilişim A.Ş."
    assert str(enriched.company_logo_url) == "https://upload-isinolsun-com.mncdn.com/tech-detail-logo.jpg"
    assert enriched.location == "İstanbul (Avrupa)"
    assert enriched.all_locations == ["İstanbul"]
    assert enriched.work_model == "Uzaktan"
    assert enriched.published_at == "12.12.2026"
    assert enriched.application_deadline == "15.01.2027"
    assert "FastAPI" in (enriched.full_description or "")
    assert enriched.short_summary is not None


def test_scrape_skips_known_urls_and_sets_completed():
    scraper = IsinOlsunScraper(
        max_pages=1,
        fetch_details=True,
        request_delay=0,
        known_urls={"https://isinolsun.com/is-ilani/stajyer-asci-jimmys-0ioj1"},
    )
    responses = {
        "https://isinolsun.com/is-ilanlari/stajyer": SAMPLE_LISTING_HTML,
        "https://isinolsun.com/is-ilani/yazilim-stajyeri-tech-0ioj2": SAMPLE_DETAIL_HTML,
    }
    scraper.fetch_page = MagicMock(side_effect=lambda url: responses.get(url))
    scraper.close = MagicMock()

    results = scraper.scrape()

    assert scraper.last_scrape_completed is True
    assert len(results) == 1
    assert results[0].title == "Uzun Dönem Yazılım Stajyeri"
    assert scraper.fetch_page.call_count == 2
    scraper.close.assert_called_once()


def test_scrape_marks_incomplete_when_listing_fetch_fails():
    scraper = IsinOlsunScraper(max_pages=1, fetch_details=False, request_delay=0)
    scraper.fetch_page = MagicMock(return_value=None)
    scraper.close = MagicMock()

    results = scraper.scrape()

    assert results == []
    assert scraper.last_scrape_completed is False
    scraper.close.assert_called_once()
