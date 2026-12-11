import json
import re
import time
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from loguru import logger
from pydantic import ValidationError

from src.models.job import RawJobListing
from src.scrapers.base_scraper import BaseScraper

# Çalışma şekli olarak ayrıştırılacak etiketler -> standart karşılıkları
WORK_MODEL_MAP: Dict[str, str] = {
    "hibrit": "Hibrit",
    "hybrid": "Hibrit",
    "uzaktan": "Uzaktan",
    "online": "Uzaktan",
    "remote": "Uzaktan",
    "ofiste": "Ofiste",
    "ofisten": "Ofiste",
    "yerinde": "Ofiste",
    "on-site": "Ofiste",
    "onsite": "Ofiste",
    "in-office": "Ofiste",
}


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') Unicode birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


class YouthallScraper(BaseScraper):
    """
    Youthall üzerindeki iş ve staj ilanlarını toplayan scraper.
    İsteğe bağlı olarak her ilanın kendi detay sayfasına da girip tam açıklama,
    şehir, çalışma şekli, yayınlanma tarihi ve departman bilgilerini tamamlar.
    """

    def __init__(
        self,
        category_path: str = "/tr/is-ilanlari/",
        max_pages: Optional[int] = 3,
        delay_seconds: float = 0.4,
        fetch_details: bool = True,
        detail_delay_seconds: float = 0.2,
        known_urls: Optional[Set[str]] = None,
    ):
        super().__init__(platform_name="Youthall", base_url="https://www.youthall.com")
        self.start_url = urljoin(self.base_url, category_path)
        self.max_pages = max_pages
        self.delay_seconds = delay_seconds
        self.fetch_details = fetch_details
        self.detail_delay_seconds = detail_delay_seconds
        self.known_urls = known_urls
        self.last_scrape_completed: bool = False

    @staticmethod
    def _clean_text(element: Optional[Tag]) -> Optional[str]:
        """HTML etiketindeki fazla boşluk ve satır sonlarını temizler."""
        if not element:
            return None
        cleaned = " ".join(element.get_text(" ", strip=True).split())
        return cleaned or None

    @staticmethod
    def _make_short_summary(full_text: Optional[str], max_length: int = 220) -> Optional[str]:
        """
        Tam açıklamadan yarım kelime kesmeden 1-2 cümlelik temiz bir özet çıkarır.
        """
        if not full_text:
            return None

        normalized = " ".join(full_text.split())
        if len(normalized) <= max_length:
            return normalized

        # Cümle sınırlarından böl (Türkçe '3. sınıf' gibi sıra sayılarını cümle sonu sanma)
        sentences = re.split(r"(?<=[.!?])(?<!\d\.)\s+", normalized)
        summary_parts: List[str] = []
        total_len = 0

        for sentence in sentences:
            if not sentence:
                continue
            projected = total_len + len(sentence) + (1 if summary_parts else 0)
            if projected <= max_length:
                summary_parts.append(sentence)
                total_len = projected
                if len(summary_parts) >= 2:
                    break
            elif not summary_parts or total_len < 60:
                # İlk cümle tek başına çok kısa bir başlıksa (ör. 'a Yetenek 3 Nedir?'),
                # sonraki cümlenin de başını ekleyip kelime sınırında kes
                remaining = max_length - total_len - (1 if summary_parts else 0)
                if remaining > 40:
                    truncated = sentence[:remaining].rsplit(" ", 1)[0].rstrip(" ,;:-")
                    summary_parts.append(f"{truncated}...")
                break
            else:
                break

        return " ".join(summary_parts) if summary_parts else normalized[:max_length]

    @staticmethod
    def _extract_job_posting_jsonld(soup: BeautifulSoup) -> Dict:
        """Sayfadaki schema.org JobPosting JSON-LD verisini okur."""
        for script in soup.find_all("script", type="application/ld+json"):
            raw = script.get_text(strip=True)
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue

            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                return data
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict) and item.get("@type") == "JobPosting":
                        return item
        return {}

    @staticmethod
    def _split_locations_and_work_models(
        raw_tokens: List[str],
    ) -> Tuple[Optional[str], List[str], Optional[str]]:
        """
        Lokasyon listesindeki şehir adlarını ve çalışma şekillerini (Hibrit/Ofiste/Uzaktan)
        birbirinden ayırır.
        Dönüş: (gorunen_kisa_lokasyon, tum_sehirler_listesi, calisma_sekli)
        """
        cities: List[str] = []
        work_models: List[str] = []
        seen_cities: set[str] = set()
        seen_models: set[str] = set()

        for token in raw_tokens:
            cleaned = token.strip(" ,|")
            if not cleaned:
                continue
            lowered = _tr_lower(cleaned)
            if lowered in WORK_MODEL_MAP:
                model = WORK_MODEL_MAP[lowered]
                if model not in seen_models:
                    seen_models.add(model)
                    work_models.append(model)
            else:
                if lowered not in seen_cities:
                    seen_cities.add(lowered)
                    cities.append(cleaned)

        location_str: Optional[str] = None
        if len(cities) > 20:
            location_str = "Tüm Türkiye"
        elif len(cities) > 3:
            location_str = f"{', '.join(cities[:2])} (+{len(cities) - 2} şehir)"
        elif cities:
            location_str = ", ".join(cities)

        work_model_str: Optional[str] = None
        if work_models:
            # Hem Hibrit hem diğerleri yazıyorsa temiz şekilde birleştir
            work_model_str = " / ".join(work_models)

        return location_str, cities, work_model_str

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
                lowered = _tr_lower(text)
                if lowered in WORK_MODEL_MAP:
                    work_model = WORK_MODEL_MAP[lowered]
                else:
                    location = text

        row_cities = [location.rstrip(" +").strip()] if location else []

        try:
            return RawJobListing(
                title=title,
                company_name=company_name,
                company_logo_url=company_logo_url,
                job_url=job_url,
                location=location,
                all_locations=row_cities,
                work_model=work_model,
                job_type=job_type,
                short_summary=short_summary,
                application_deadline=application_deadline,
                source_platform=self.platform_name,
            )
        except ValidationError as e:
            logger.warning(f"[{self.platform_name}] İlan doğrulama hatası ({job_url}): {e}")
            return None

    def _parse_detail_page(self, html: str, job: RawJobListing) -> RawJobListing:
        """
        İlanın kendi detay sayfasındaki bilgilerle RawJobListing kaydını zenginleştirir:
        - Tam açıklama ve kesiksiz kısa özet
        - Şehir ve çalışma şeklinin ayrı ayrı çıkarılması
        - Kaynak departman, yayınlanma tarihi, ilan türü ve son başvuru tarihi
        """
        soup = BeautifulSoup(html, "html.parser")
        jsonld = self._extract_job_posting_jsonld(soup)

        # 1. Bilgi kutusundaki (<dl class="jd-facts">) satırları oku
        facts: Dict[str, str] = {}
        raw_location_tokens: List[str] = []

        for row in soup.select(".jd-facts__row"):
            dt = row.find("dt")
            dd = row.find("dd")
            if not dt or not dd:
                continue

            label = _tr_lower(" ".join(dt.get_text(" ", strip=True).split()))

            if any(k in label for k in ("lokasyon", "location")):
                # '+80 şehir daha' yazan <summary> etiketini ayıklayıp parçaları virgülle birleştir
                dd_copy = BeautifulSoup(str(dd), "html.parser")
                for summary_el in dd_copy.select("summary"):
                    summary_el.decompose()
                # <details> öncesi ve sonrası metinleri ayrı okuyup virgülle böl
                parts: List[str] = []
                for text_chunk in dd_copy.stripped_strings:
                    parts.extend(p.strip() for p in text_chunk.split(",") if p.strip())
                raw_location_tokens.extend(parts)
            else:
                val = self._clean_text(dd)
                if val:
                    facts[label] = val

        # JSON-LD içindeki şehir/remote bilgisiyle eksikleri tamamla
        if not raw_location_tokens and isinstance(jsonld.get("jobLocation"), list):
            for place in jsonld["jobLocation"]:
                if isinstance(place, dict):
                    addr = place.get("address") or {}
                    city = addr.get("addressLocality") or addr.get("addressRegion")
                    if city:
                        raw_location_tokens.append(str(city))

        detail_location, detail_all_locations, detail_work_model = self._split_locations_and_work_models(
            raw_location_tokens
        )
        if not detail_work_model and jsonld.get("jobLocationType") == "TELECOMMUTE":
            detail_work_model = "Uzaktan"

        # 2. Tam açıklamayı (.jd-prose veya JSON-LD description) oku
        prose_el = soup.select_one(".jd-prose")
        full_description = self._clean_text(prose_el)
        if not full_description and isinstance(jsonld.get("description"), str):
            desc_soup = BeautifulSoup(jsonld["description"], "html.parser")
            full_description = self._clean_text(desc_soup)

        clean_short_summary = self._make_short_summary(full_description) or job.short_summary

        # 3. Departman, yayınlanma tarihi, ilan türü ve son başvuru tarihi
        source_department: Optional[str] = None
        published_at: Optional[str] = None
        detail_deadline: Optional[str] = None
        detail_job_type: Optional[str] = None

        for label, val in facts.items():
            if "departman" in label or "department" in label:
                source_department = val
            elif "yayınlanma" in label or "publish" in label or "posted" in label:
                published_at = val
            elif "son başvuru" in label or "deadline" in label:
                detail_deadline = val
            elif "ilan türü" in label or "job type" in label or "working type" in label:
                detail_job_type = val

        if not published_at and isinstance(jsonld.get("datePosted"), str):
            published_at = jsonld["datePosted"]

        return job.model_copy(
            update={
                "location": detail_location or job.location,
                "all_locations": detail_all_locations or job.all_locations,
                "work_model": detail_work_model or job.work_model,
                "job_type": detail_job_type or job.job_type,
                "short_summary": clean_short_summary,
                "full_description": full_description,
                "published_at": published_at,
                "application_deadline": detail_deadline or job.application_deadline,
                "source_department": source_department,
            }
        )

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
        """Sayfaları gezip tüm benzersiz Youthall ilanlarını (ve istenirse detaylarını) toplar."""
        all_listings: List[RawJobListing] = []
        seen_urls: set[str] = set()
        self.last_scrape_completed = False
        had_fetch_or_parse_error = False

        current_url: Optional[str] = self.start_url
        page_num = 1

        try:
            while current_url:
                if self.max_pages is not None and page_num > self.max_pages:
                    break

                logger.info(f"[{self.platform_name}] Sayfa {page_num} taranıyor...")
                html = self.fetch_page(current_url)
                if not html:
                    had_fetch_or_parse_error = True
                    logger.warning(
                        f"[{self.platform_name}] Sayfa {page_num} indirilemedi; tarama kısmi kaldı."
                    )
                    break

                page_listings, next_url = self._parse_page(html)
                if not page_listings:
                    if page_num == 1:
                        had_fetch_or_parse_error = True
                        logger.warning(
                            f"[{self.platform_name}] Sayfa 1 indirildi fakat 0 ilan ayrıştırıldı "
                            "(site HTML yapısı değişmiş olabilir); tarama güvenli şekilde kısmi işaretlendi."
                        )
                    else:
                        logger.info(
                            f"[{self.platform_name}] Sayfa {page_num} boş döndü; liste sonuna ulaşıldı."
                        )
                    break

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

            # Yalnızca hiçbir indirme/ayrıştırma hatası yaşanmadıysa ve en az 1 ilan okunduysa
            # tarama eksiksiz sayılır.
            self.last_scrape_completed = (not had_fetch_or_parse_error) and len(all_listings) > 0

            if self.known_urls is not None:
                new_listings = [
                    job for job in all_listings if str(job.job_url) not in self.known_urls
                ]
                skipped = len(all_listings) - len(new_listings)
                logger.info(
                    f"[{self.platform_name}] Hızlı kontrol: {len(new_listings)} yepyeni ilan bulundu "
                    f"({skipped} kayıtlı ilan atlandı)."
                )
                all_listings = new_listings

            if self.fetch_details and all_listings:
                logger.info(
                    f"[{self.platform_name}] {len(all_listings)} ilanın detay sayfaları okunuyor..."
                )
                enriched: List[RawJobListing] = []
                for idx, job in enumerate(all_listings, start=1):
                    detail_html = self.fetch_page(str(job.job_url))
                    if detail_html:
                        enriched.append(self._parse_detail_page(detail_html, job))
                    else:
                        enriched.append(job)

                    if idx % 10 == 0 or idx == len(all_listings):
                        logger.info(
                            f"[{self.platform_name}] Detay tarama ilerlemesi: {idx}/{len(all_listings)}"
                        )

                    if idx < len(all_listings) and self.detail_delay_seconds > 0:
                        time.sleep(self.detail_delay_seconds)

                all_listings = enriched
        finally:
            self.close()

        logger.success(
            f"[{self.platform_name}] Tarama bitti! Toplam {len(all_listings)} benzersiz ilan toplandı."
        )
        return all_listings
