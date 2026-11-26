import time
from typing import List, Optional, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from loguru import logger
from pydantic import ValidationError

from src.models.job import RawJobListing
from src.scrapers.base_scraper import BaseScraper

# Youthall'da konum etiketi alanında şehir yerine çalışma şekli yazabiliyor
WORK_MODEL_KEYWORDS = {"hibrit", "uzaktan", "remote", "online", "ofiste", "yerinde"}


class YouthallScraper(BaseScraper):
    """
    Youthall üzerindeki iş ve staj ilanlarını toplayan scraper.
    BaseScraper sınıfından miras alır ve standart RawJobListing listesi döndürür.
    """

    def __init__(
        self,
        category_path: str = "/tr/is-ilanlari/",
        max_pages: Optional[int] = 3,
        delay_seconds: float = 0.5,
    ):
        super().__init__(platform_name="Youthall", base_url="https://www.youthall.com")
        self.start_url = urljoin(self.base_url, category_path)
        self.max_pages = max_pages
        self.delay_seconds = delay_seconds

    @staticmethod
    def _clean_text(element: Optional[Tag]) -> Optional[str]:
        """HTML etiketindeki fazla boşluk ve satır sonlarını temizler."""
        if not element:
            return None
        cleaned = " ".join(element.get_text().split())
        return cleaned or None

    def _parse_row(self, row: Tag) -> Optional[RawJobListing]:
        """Tek bir ilan satırını (.jobs-row) RawJobListing modeline çevirir."""
        link_el = row.select_one("a.jobs-row__link")
        if not link_el or not link_el.get("href"):
            return None

        job_url = urljoin(self.base_url, str(link_el["href"]).strip())
        title = self._clean_text(row.select_one(".jobs-row__title h5"))
        company_name = self._clean_text(row.select_one(".jobs-row__company"))

        if not title or not company_name:
            return None

        logo_el = row.select_one("img.jobs-row__logo")
        logo_src = str(logo_el["src"]).strip() if logo_el and logo_el.get("src") else None
        company_logo_url = urljoin(self.base_url, logo_src) if logo_src else None

        short_summary = self._clean_text(row.select_one(".jobs-row__desc"))

        job_type: Optional[str] = None
        application_deadline: Optional[str] = None
        location: Optional[str] = None
        work_model: Optional[str] = None

        for tag in row.select(".jobs-tag"):
            icon = tag.find("i")
            icon_classes = " ".join(icon.get("class", [])) if icon else ""
            text = self._clean_text(tag)
            if not text:
                continue

            if "fa-briefcase" in icon_classes:
                job_type = text
            elif "fa-clock" in icon_classes:
                application_deadline = text
            elif "fa-map-marker" in icon_classes:
                if text.lower() in WORK_MODEL_KEYWORDS:
                    work_model = text
                else:
                    location = text

        try:
            return RawJobListing(
                title=title,
                company_name=company_name,
                company_logo_url=company_logo_url,
                job_url=job_url,
                location=location,
                work_model=work_model,
                job_type=job_type,
                short_summary=short_summary,
                application_deadline=application_deadline,
                source_platform=self.platform_name,
            )
        except ValidationError as e:
            logger.warning(f"[{self.platform_name}] İlan doğrulama hatası ({job_url}): {e}")
            return None

    def _parse_page(self, html: str) -> Tuple[List[RawJobListing], Optional[str]]:
        """Bir sayfanın HTML içeriğinden ilanları ve varsa sonraki sayfa linkini çıkarır."""
        soup = BeautifulSoup(html, "html.parser")
        listings: List[RawJobListing] = []

        for row in soup.select(".jobs-row"):
            listing = self._parse_row(row)
            if listing:
                listings.append(listing)

        next_link = soup.select_one('ul.pagination a[rel="next"]')
        next_url: Optional[str] = None
        if next_link and next_link.get("href"):
            next_url = urljoin(self.base_url, str(next_link["href"]).strip())

        return listings, next_url

    def scrape(self) -> List[RawJobListing]:
        """Sayfaları sırayla gezip tüm benzersiz Youthall ilanlarını toplar."""
        all_listings: List[RawJobListing] = []
        seen_urls: set[str] = set()

        current_url: Optional[str] = self.start_url
        page_num = 1

        while current_url:
            if self.max_pages is not None and page_num > self.max_pages:
                break

            logger.info(f"[{self.platform_name}] Sayfa {page_num} taranıyor...")
            html = self.fetch_page(current_url)
            if not html:
                break

            page_listings, next_url = self._parse_page(html)
            added_count = 0
            for job in page_listings:
                url_key = str(job.job_url)
                if url_key not in seen_urls:
                    seen_urls.add(url_key)
                    all_listings.append(job)
                    added_count += 1

            logger.info(
                f"[{self.platform_name}] Sayfa {page_num} tamamlandı: "
                f"{added_count} yeni ilan eklendi (toplam: {len(all_listings)})."
            )

            current_url = next_url
            page_num += 1

            if current_url and (self.max_pages is None or page_num <= self.max_pages):
                time.sleep(self.delay_seconds)

        logger.success(
            f"[{self.platform_name}] Tarama bitti! Toplam {len(all_listings)} benzersiz ilan toplandı."
        )
        return all_listings
