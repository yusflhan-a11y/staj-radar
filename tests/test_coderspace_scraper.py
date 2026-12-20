from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest

from src.models.job import RawJobListing
from src.scrapers.coderspace_scraper import CoderspaceScraper

FUTURE_START = (date.today() + timedelta(days=5)).isoformat()
FUTURE_END = (date.today() + timedelta(days=30)).isoformat()
PAST_START = (date.today() - timedelta(days=40)).isoformat()
PAST_END = (date.today() - timedelta(days=10)).isoformat()

SAMPLE_LISTING_HTML = """
<html>
  <body>
    <!-- Kategori kökleri kesinlikle elenmeli -->
    <a href="/etkinlikler/">Tümü</a>
    <a href="/etkinlikler/bootcamp/">Bootcamp</a>
    <a href="/etkinlikler/hackathon/">Hackathon</a>
    <a href="/etkinlikler/hiring-challenge/">Hiring Challenge</a>
    <a href="/etkinlikler/meetup/">Meetup</a>
    <a href="/etkinlikler/meet-up/">Meet-up</a>
    <a href="/etkinlikler/etkinlik/">Etkinlik</a>
    <a href="/etkinlikler/etkinlikler/">Etkinlikler</a>
    <a href="/etkinlikler/yetenek-programi/">Yetenek Programı</a>
    <a href="/etkinlikler/web3/">Web3</a>

    <!-- Kart 1: partner şirketi olan aktif bootcamp -->
    <div class="card">
      <a href="/etkinlikler/garanti-cloud-bootcamp?utm_source=test">
        <img src="https://cdn.coderspace.io/garanti.webp" alt="Garanti BBVA Cloud Bootcamp" />
      </a>
      <span class="company-name">Garanti BBVA</span>
      <h3><a href="/etkinlikler/garanti-cloud-bootcamp/">Garanti BBVA Cloud Bootcamp</a></h3>
      <p>Bulut teknolojilerini uygulamalı öğrenin.</p>
    </div>

    <!-- Kart 2: staj programı -->
    <div class="card">
      <a href="/etkinlikler/turkcell-internship-program/">Turkcell Internship Program</a>
      <span class="partner-badge">Turkcell</span>
      <p>Uzun dönem yazılım stajı.</p>
    </div>

    <!-- Kart 3: geçmiş etkinlik -->
    <div class="card">
      <a href="/etkinlikler/denizbank-past-hackathon/">DenizBank Data Hackathon</a>
      <span class="company">DenizBank</span>
    </div>

    <!-- Alt yol (/basvur/) elenmeli -->
    <a href="/etkinlikler/garanti-cloud-bootcamp/basvur/">Başvur</a>
  </body>
</html>
"""


def _make_detail_html(
    *,
    name: str,
    start_date: str,
    end_date: str,
    attendance_mode: str = "https://schema.org/OnlineEventAttendanceMode",
    location_json: str = '{"@type": "VirtualLocation", "url": "https://coderspace.io/test"}',
    organizer_name: str = "Coderspace",
    description: str = "Program açıklaması burada yer alıyor.",
    image_json: str = '["https://cdn.coderspace.io/logo-150x150.jpg", "https://cdn.coderspace.io/hero.jpg"]',
    wrap_graph: bool = False,
    wrap_list: bool = False,
    extra_html: str = "",
) -> str:
    event_obj = (
        "{"
        f'"@context": "https://schema.org", "@type": "Event", "name": "{name}", '
        f'"startDate": "{start_date}T09:00+00:00", "endDate": "{end_date}T18:00+00:00", '
        f'"eventAttendanceMode": "{attendance_mode}", '
        f'"location": {location_json}, '
        f'"organizer": {{"@type": "Organization", "name": "{organizer_name}"}}, '
        f'"description": "{description}", '
        f'"image": {image_json}'
        "}"
    )
    if wrap_graph:
        payload = f'{{"@context": "https://schema.org", "@graph": [{event_obj}]}}'
    elif wrap_list:
        payload = f"[{event_obj}]"
    else:
        payload = event_obj

    return f"""
    <html>
      <head>
        <meta property="og:image" content="https://cdn.coderspace.io/og-fallback.png" />
        <script type="application/ld+json">{payload}</script>
      </head>
      <body>
        <main>
          <h1>{name}</h1>
          {extra_html}
          <p>Detaylı başvuru ve değerlendirme süreci hakkında kapsamlı bilgiler yer almaktadır.</p>
        </main>
      </body>
    </html>
    """


def test_parse_page_excludes_categories_and_extracts_partner_companies():
    scraper = CoderspaceScraper(fetch_details=False)
    jobs = scraper._parse_page(SAMPLE_LISTING_HTML)

    assert len(jobs) == 3
    by_url = {str(j.job_url): j for j in jobs}

    garanti = by_url["https://coderspace.io/etkinlikler/garanti-cloud-bootcamp/"]
    assert garanti.title == "Garanti BBVA Cloud Bootcamp"
    assert garanti.company_name == "Garanti BBVA"
    assert garanti.job_type == "Bootcamp"

    turkcell = by_url["https://coderspace.io/etkinlikler/turkcell-internship-program/"]
    assert turkcell.company_name == "Turkcell"
    assert turkcell.job_type == "Stajyer"

    deniz = by_url["https://coderspace.io/etkinlikler/denizbank-past-hackathon/"]
    assert deniz.company_name == "DenizBank"
    assert deniz.job_type == "Genç Yetenek Programı"


@pytest.mark.parametrize(
    "attendance_mode,location_json,expected_model,expected_loc,expected_cities,wrap_graph,wrap_list",
    [
        (
            "https://schema.org/OnlineEventAttendanceMode",
            '{"@type": "VirtualLocation", "url": "https://coderspace.io/ev/"}',
            "Uzaktan",
            "Türkiye (Uzaktan)",
            [],
            False,
            False,
        ),
        (
            "https://schema.org/OfflineEventAttendanceMode",
            '{"@type": "Place", "address": {"addressRegion": "İstanbul", "addressLocality": "Asya"}}',
            "Ofiste",
            "İstanbul (Anadolu)",
            ["İstanbul"],
            True,
            False,
        ),
        (
            "https://schema.org/MixedEventAttendanceMode",
            '{"@type": "Place", "address": "İstanbul (Avr.), Türkiye"}',
            "Hibrit",
            "İstanbul (Avrupa)",
            ["İstanbul"],
            False,
            True,
        ),
    ],
)
def test_parse_detail_jsonld_variants_and_attendance_modes(
    attendance_mode,
    location_json,
    expected_model,
    expected_loc,
    expected_cities,
    wrap_graph,
    wrap_list,
):
    scraper = CoderspaceScraper(fetch_details=True)
    base_job = RawJobListing(
        title="Fallback Title",
        company_name="Garanti BBVA",
        job_url="https://coderspace.io/etkinlikler/garanti-cloud-bootcamp/",
        source_platform="Coderspace",
    )
    html_doc = _make_detail_html(
        name="Garanti BBVA Cloud Bootcamp",
        start_date=FUTURE_START,
        end_date=FUTURE_END,
        attendance_mode=attendance_mode,
        location_json=location_json,
        organizer_name="Coderspace",
        wrap_graph=wrap_graph,
        wrap_list=wrap_list,
    )
    enriched, is_past = scraper._parse_detail_with_status(html_doc, base_job)

    assert is_past is False
    assert enriched.title == "Garanti BBVA Cloud Bootcamp"
    # Partner şirketi jenerik organizer 'Coderspace' ile ezilmemeli
    assert enriched.company_name == "Garanti BBVA"
    assert enriched.work_model == expected_model
    assert enriched.location == expected_loc
    assert "Asya" not in (enriched.location or "")
    assert enriched.all_locations == expected_cities
    assert enriched.job_type == "Bootcamp"
    assert enriched.published_at == date.fromisoformat(FUTURE_START).strftime("%d.%m.%Y")
    assert enriched.application_deadline == date.fromisoformat(FUTURE_END).strftime("%d.%m.%Y")
    assert str(enriched.company_logo_url) == "https://cdn.coderspace.io/logo-150x150.jpg"


def test_parse_detail_uses_organizer_and_og_image_fallback():
    scraper = CoderspaceScraper(fetch_details=True)
    base_job = RawJobListing(
        title="Test",
        company_name="Coderspace",
        job_url="https://coderspace.io/etkinlikler/aktek-talent/",
        source_platform="Coderspace",
    )
    html_doc = _make_detail_html(
        name="Aktek Bilişim Hiring Challenge",
        start_date=FUTURE_START,
        end_date=FUTURE_END,
        organizer_name="Aktek Bilişim",
        image_json="[]",
    )
    enriched, is_past = scraper._parse_detail_with_status(html_doc, base_job)
    assert is_past is False
    assert enriched.company_name == "Aktek Bilişim"
    assert str(enriched.company_logo_url) == "https://cdn.coderspace.io/og-fallback.png"
    assert enriched.job_type == "Genç Yetenek Programı"


@pytest.mark.parametrize(
    "end_date,extra_html,expected_ended",
    [
        (PAST_END, "", True),
        (FUTURE_END, "<span>Sona Erdi</span>", True),
        (FUTURE_END, "<div>Başvurular Kapandı</div>", True),
        (FUTURE_END, "<div>Etkinlik Tamamlandı</div>", True),
        (FUTURE_END, "<div>Başvurular Tamamlandı</div>", True),
        (FUTURE_END, "<div>Başvurular Açık</div>", False),
    ],
)
def test_past_and_status_marker_detection(end_date, extra_html, expected_ended):
    scraper = CoderspaceScraper(fetch_details=True)
    base_job = RawJobListing(
        title="Event",
        company_name="Coderspace",
        job_url="https://coderspace.io/etkinlikler/sample-event/",
        source_platform="Coderspace",
    )
    html_doc = _make_detail_html(
        name="Sample Event",
        start_date=PAST_START,
        end_date=end_date,
        extra_html=extra_html,
    )
    _, is_past = scraper._parse_detail_with_status(html_doc, base_job)
    assert is_past is expected_ended


def test_scrape_include_past_flag_and_known_urls():
    detail_garanti = _make_detail_html(
        name="Garanti BBVA Cloud Bootcamp",
        start_date=FUTURE_START,
        end_date=FUTURE_END,
    )
    detail_deniz_past = _make_detail_html(
        name="DenizBank Data Hackathon",
        start_date=PAST_START,
        end_date=PAST_END,
    )

    pages = {
        "https://coderspace.io/etkinlikler": SAMPLE_LISTING_HTML,
        "https://coderspace.io/etkinlikler/garanti-cloud-bootcamp/": detail_garanti,
        "https://coderspace.io/etkinlikler/denizbank-past-hackathon/": detail_deniz_past,
    }

    known = {"https://coderspace.io/etkinlikler/turkcell-internship-program/"}

    # include_past=False -> geçmiş etkinlik atlanmalı
    scraper_active = CoderspaceScraper(
        max_pages=1,
        fetch_details=True,
        request_delay=0,
        known_urls=known,
        include_past=False,
    )
    scraper_active.fetch_page = MagicMock(side_effect=lambda url: pages.get(url))
    scraper_active.close = MagicMock()

    active_results = scraper_active.scrape()
    assert scraper_active.last_scrape_completed is True
    assert [r.title for r in active_results] == ["Garanti BBVA Cloud Bootcamp"]
    scraper_active.close.assert_called_once()

    # include_past=True -> geçmiş etkinlik dahil edilmeli
    scraper_all = CoderspaceScraper(
        max_pages=1,
        fetch_details=True,
        request_delay=0,
        known_urls=known,
        include_past=True,
    )
    scraper_all.fetch_page = MagicMock(side_effect=lambda url: pages.get(url))
    scraper_all.close = MagicMock()

    all_results = scraper_all.scrape()
    assert scraper_all.last_scrape_completed is True
    assert {r.title for r in all_results} == {
        "Garanti BBVA Cloud Bootcamp",
        "DenizBank Data Hackathon",
    }
    scraper_all.close.assert_called_once()


def test_listing_urls_respect_max_pages():
    s1 = CoderspaceScraper(max_pages=1)
    assert s1._get_listing_urls() == ["https://coderspace.io/etkinlikler"]

    s2 = CoderspaceScraper(max_pages=2)
    assert s2._get_listing_urls() == [
        "https://coderspace.io/etkinlikler",
        "https://coderspace.io/etkinlikler/bootcamp/",
        "https://coderspace.io/etkinlikler/hiring-challenge/",
    ]


def test_only_internships_filter():
    scraper = CoderspaceScraper(max_pages=1, fetch_details=False, only_internships=True)
    scraper.fetch_page = MagicMock(return_value=SAMPLE_LISTING_HTML)
    scraper.close = MagicMock()

    results = scraper.scrape()
    assert [r.title for r in results] == ["Turkcell Internship Program"]
    assert results[0].job_type == "Stajyer"


def test_scrape_marks_incomplete_when_primary_listing_fails():
    scraper = CoderspaceScraper(max_pages=1, fetch_details=False, request_delay=0)
    scraper.fetch_page = MagicMock(return_value=None)
    scraper.close = MagicMock()

    results = scraper.scrape()
    assert results == []
    assert scraper.last_scrape_completed is False
    scraper.close.assert_called_once()
