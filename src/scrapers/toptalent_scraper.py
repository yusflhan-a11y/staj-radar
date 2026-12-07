from datetime import date, datetime, timedelta
import html
import json
import re
import time
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
import httpx
from loguru import logger
from pydantic import ValidationError

from src.models.job import RawJobListing
from src.scrapers.base_scraper import BaseScraper
from src.scrapers.youthall_scraper import WORK_MODEL_MAP

# Toptalent Staj / Yeni Mezun / Öğrenci pozisyon seviyesi kimlikleri
STAJ_POSITION_LEVEL_IDS: List[int] = [3, 5, 6, 7, 8, 9, 10]

EMPLOYMENT_TYPE_MAP: Dict[str, str] = {
    "INTERN": "Stajyer",
    "PART_TIME": "Yarı Zamanlı",
    "FULL_TIME": "Tam Zamanlı",
    "CONTRACTOR": "Proje Bazlı",
    "TEMPORARY": "Dönemsel",
    "VOLUNTEER": "Gönüllü",
}

_STUDENT_ONLY_AUDIENCE_TOKENS: Set[str] = {
    "1. sınıf",
    "2. sınıf",
    "3. sınıf",
    "4. sınıf",
    "hazırlık",
    "master öğrencisi",
    "doktora öğrencisi",
}

_SON_GUN_RE = re.compile(r"\bson\s+(\d+)\s+gün\b", re.IGNORECASE)


def _tr_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


class ToptalentScraper(BaseScraper):
    """
    Toptalent (toptalent.co) üzerindeki iş, staj ve genç yetenek programlarını toplayan scraper.
    Liste verisini /Job/SearchJob AJAX ucundan alır; ardından her ilanın detay sayfasını
    (normal ilan veya yetenek programı akordeonu) okuyarak verileri zenginleştirir.
    """

    SEARCH_ENDPOINT = "https://toptalent.co/Job/SearchJob"

    def __init__(
        self,
        only_internships: bool = False,
        max_pages: Optional[int] = 3,
        page_size: int = 20,
        delay_seconds: float = 0.4,
        fetch_details: bool = True,
        detail_delay_seconds: float = 0.2,
        known_urls: Optional[Set[str]] = None,
    ):
        super().__init__(platform_name="Toptalent", base_url="https://toptalent.co")
        self.only_internships = only_internships
        self.max_pages = max_pages
        self.page_size = page_size
        self.delay_seconds = delay_seconds
        self.fetch_details = fetch_details
        self.detail_delay_seconds = detail_delay_seconds
        self.known_urls = known_urls
        self.last_scrape_completed: bool = False

    def fetch_search_page(self, page_number: int) -> Optional[str]:
        """Toptalent /Job/SearchJob ucuna POST isteği atarak ilgili sayfanın HTML kartlarını döndürür."""
        payload = {
            "PageSize": self.page_size,
            "PageNumber": page_number,
            "IsCardView": False,
            "SearchKey": "",
            "DepartmentIds": [],
            "CityIds": [],
            "PositionLevelIds": list(STAJ_POSITION_LEVEL_IDS) if self.only_internships else [],
            "OrderBy": "newests",
            "FilterTags": [],
            "DepartmentSeo": None,
            "CitySeo": None,
        }
        logger.info(f"[{self.platform_name}] Sayfa {page_number} isteniyor: {self.SEARCH_ENDPOINT}")
        try:
            client = self._get_client()
            response = client.post(
                self.SEARCH_ENDPOINT,
                json=payload,
                headers={"X-Requested-With": "XMLHttpRequest"},
            )
            response.raise_for_status()
            logger.success(
                f"[{self.platform_name}] Sayfa {page_number} indirildi ({response.status_code})"
            )
            return response.text
        except httpx.HTTPStatusError as e:
            logger.error(
                f"[{self.platform_name}] HTTP Hatası ({e.response.status_code}): Sayfa {page_number}"
            )
        except httpx.RequestError as e:
            logger.error(f"[{self.platform_name}] Bağlantı Hatası (Sayfa {page_number}): {e}")
        except Exception as e:
            logger.error(f"[{self.platform_name}] Beklenmeyen Hata (Sayfa {page_number}): {e}")
        return None

    @staticmethod
    def _clean_text(element: Optional[Tag]) -> Optional[str]:
        """HTML etiketindeki fazla boşluk ve satır sonlarını temizler."""
        if not element:
            return None
        cleaned = " ".join(element.get_text(" ", strip=True).split())
        return cleaned or None

    @staticmethod
    def _unescape_text(raw: Optional[str]) -> Optional[str]:
        """Çift kodlanmış (&amp;uuml; -> ü) HTML entity'lerini temiz metne çevirir."""
        if not raw:
            return None
        unescaped = html.unescape(html.unescape(raw))
        cleaned = " ".join(unescaped.split())
        return cleaned or None

    @staticmethod
    def _make_short_summary(full_text: Optional[str], max_length: int = 220) -> Optional[str]:
        """Tam açıklamadan kelime bölmeden 1-2 cümlelik kısa özet çıkarır."""
        if not full_text:
            return None

        normalized = " ".join(full_text.split())
        if len(normalized) <= max_length:
            return normalized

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
                remaining = max_length - total_len - (1 if summary_parts else 0)
                if remaining > 40:
                    truncated = sentence[:remaining].rsplit(" ", 1)[0].rstrip(" ,;:-")
                    summary_parts.append(f"{truncated}...")
                break
            else:
                break

        return " ".join(summary_parts) if summary_parts else normalized[:max_length]

    @staticmethod
    def _normalize_deadline(
        raw_text: Optional[str],
        reference_date: Optional[date] = None,
    ) -> Optional[str]:
        """
        'Son 12 Gün' ve 'Son Gün' ifadelerini gerçek son başvuru tarihine (DD.MM.YYYY)
        çevirir; '1 Ocak 2027' gibi açık tarihleri temizleyip olduğu gibi korur.
        """
        if not raw_text:
            return None
        cleaned = " ".join(raw_text.strip().split())
        if not cleaned:
            return None

        today = reference_date or date.today()
        lowered = cleaned.replace("İ", "i").replace("I", "ı").lower()

        days_match = _SON_GUN_RE.search(lowered)
        if days_match:
            days_left = int(days_match.group(1))
            return (today + timedelta(days=days_left)).strftime("%d.%m.%Y")

        if "bugün son gün" in lowered or lowered == "son gün":
            return today.strftime("%d.%m.%Y")

        return cleaned

    @staticmethod
    def _normalize_iso_date(iso_str: Optional[str]) -> Optional[str]:
        """ISO tarih değerini (ör. 2026-11-04T11:08:07.07Z) DD.MM.YYYY biçimine çevirir."""
        if not iso_str:
            return None
        match = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", iso_str.strip())
        if not match:
            return iso_str.strip() or None
        year, month, day = map(int, match.groups())
        try:
            return datetime(year, month, day).strftime("%d.%m.%Y")
        except ValueError:
            return iso_str.strip() or None

    @staticmethod
    def _extract_job_posting_jsonld(soup: BeautifulSoup) -> Dict:
        """
        Sayfadaki schema.org JobPosting JSON-LD verisini okur.
        Toptalent JSON-LD string içinde ham satır sonları barındırabildiği için strict=False kullanılır.
        """
        for script in soup.find_all("script", type="application/ld+json"):
            raw = script.get_text(strip=True)
            if not raw:
                continue
            try:
                data = json.loads(raw, strict=False)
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
    def _parse_locations(raw_tokens: List[str]) -> Tuple[Optional[str], List[str], Optional[str]]:
        """
        Lokasyon listesindeki şehir ve çalışma şekillerini ayrıştırır.
        'İstanbul Avrupa' / 'İstanbul Anadolu' yazımlarında şehir filtresinin yakalaması
        için all_locations içine 'İstanbul' da eklenir.
        """
        cities: List[str] = []
        work_models: List[str] = []
        seen_cities: Set[str] = set()
        seen_models: Set[str] = set()
        is_nationwide = False

        for token in raw_tokens:
            cleaned = token.strip(" ,|•")
            if not cleaned:
                continue
            lowered = cleaned.replace("İ", "i").replace("I", "ı").lower()

            if lowered in WORK_MODEL_MAP:
                model = WORK_MODEL_MAP[lowered]
                if model not in seen_models:
                    seen_models.add(model)
                    work_models.append(model)
                continue

            if lowered in ("tüm türkiye", "turkiye geneli", "türkiye geneli"):
                is_nationwide = True
                continue

            if lowered not in seen_cities:
                seen_cities.add(lowered)
                cities.append(cleaned)

            if lowered.startswith("istanbul") or lowered.startswith("i̇stanbul"):
                if "istanbul" not in seen_cities:
                    seen_cities.add("istanbul")
                    cities.append("İstanbul")

        work_model_str = " / ".join(work_models) if work_models else None

        if is_nationwide:
            return "Tüm Türkiye", [], work_model_str

        location_str: Optional[str] = None
        # Display için İstanbul tekrarını saymadan temiz şehir adlarını göster
        display_cities = [
            c
            for c in cities
            if not (
                c == "İstanbul"
                and any(x in cities for x in ("İstanbul Avrupa", "İstanbul Anadolu"))
            )
        ] or cities

        if len(display_cities) > 20:
            location_str = "Tüm Türkiye"
        elif len(display_cities) > 3:
            location_str = f"{', '.join(display_cities[:2])} (+{len(display_cities) - 2} şehir)"
        elif display_cities:
            location_str = ", ".join(display_cities)

        return location_str, cities, work_model_str

    def _infer_work_model(
        self,
        existing: Optional[str],
        full_description: Optional[str],
    ) -> Optional[str]:
        """Lokasyon alanından gelmediyse tam açıklamadan çalışma şeklini yakalar."""
        if existing:
            return existing
        if not full_description:
            return None

        lowered = full_description.replace("İ", "i").replace("I", "ı").lower()
        found: List[str] = []
        if any(k in lowered for k in ("hibrit", "hybrid")):
            found.append("Hibrit")
        if any(k in lowered for k in ("uzaktan çalışma", "remote work", "fully remote", "evden çalışma")):
            found.append("Uzaktan")
        if any(k in lowered for k in ("ofisten çalışma", "ofiste çalışma", "on-site", "onsite")):
            found.append("Ofiste")
        return " / ".join(found) if found else None

    @staticmethod
    def _infer_job_type(
        title: str,
        employment_type: Optional[str],
        audience_tags: List[str],
        is_talent_program: bool = False,
    ) -> Optional[str]:
        """Başlık, JSON-LD employmentType ve aday seviyesi etiketlerinden ilan türünü belirler."""
        lowered_title = title.replace("İ", "i").replace("I", "ı").lower()

        if any(k in lowered_title for k in ("staj", "intern")):
            return "Stajyer"
        if is_talent_program or any(
            k in lowered_title for k in ("yetenek", "management trainee", "fellowship")
        ) or re.search(r"\bmt\b", lowered_title):
            return "Management Trainee"
        if any(k in lowered_title for k in ("yarı zamanlı", "part-time", "part time")):
            return "Yarı Zamanlı"

        if employment_type:
            mapped = EMPLOYMENT_TYPE_MAP.get(employment_type.strip().upper())
            if mapped:
                return mapped

        if audience_tags:
            normalized_tags = {
                t.strip().replace("İ", "i").replace("I", "ı").lower() for t in audience_tags if t.strip()
            }
            if normalized_tags and normalized_tags.issubset(_STUDENT_ONLY_AUDIENCE_TOKENS):
                return "Stajyer"

        return None

    def _parse_card(self, card: Tag) -> Optional[RawJobListing]:
        """Tek bir a.position liste kartını RawJobListing modeline çevirir."""
        href = card.get("href")
        if not href:
            return None

        job_url = urljoin(self.base_url, str(href).strip())
        title = self._clean_text(card.select_one("h5.card-title"))

        location_text: Optional[str] = None
        company_name: Optional[str] = None

        p_card = card.select_one("p.card-text")
        if p_card:
            p_copy = BeautifulSoup(str(p_card), "html.parser")
            loc_span = p_copy.select_one("span.text-grey-l")
            if loc_span:
                location_text = self._clean_text(loc_span)
                loc_span.decompose()
            company_name = self._clean_text(p_copy)

        logo_el = card.select_one("img.comp-logo")
        if not company_name and logo_el and logo_el.get("alt"):
            company_name = str(logo_el["alt"]).strip() or None

        if not title or not company_name:
            return None

        company_logo_url: Optional[str] = None
        if logo_el and logo_el.get("src"):
            src = str(logo_el["src"]).strip()
            if src and "/assets/img/logo/business" not in src.lower():
                company_logo_url = urljoin(self.base_url, src)

        raw_tokens = [p.strip() for p in location_text.split(",")] if location_text else []
        location, all_locations, work_model = self._parse_locations(raw_tokens)

        deadline_el = card.select_one(".badge-circle-green, .badge-circle-orange")
        application_deadline = self._normalize_deadline(self._clean_text(deadline_el))

        try:
            return RawJobListing(
                title=title,
                company_name=company_name,
                company_logo_url=company_logo_url,
                job_url=job_url,
                location=location,
                all_locations=all_locations,
                work_model=work_model,
                job_type=self._infer_job_type(title, None, []),
                application_deadline=application_deadline,
                source_platform=self.platform_name,
            )
        except ValidationError as e:
            logger.warning(f"[{self.platform_name}] İlan doğrulama hatası ({job_url}): {e}")
            return None

    def _extract_regular_detail(
        self, soup: BeautifulSoup, jsonld: Dict, job: RawJobListing
    ) -> RawJobListing:
        """Standart Toptalent ilan detay sayfasını (.job-content + meta + JSON-LD) ayıklar."""
        source_department: Optional[str] = None
        raw_location_tokens: List[str] = []
        audience_tags: List[str] = []

        for h5 in soup.select("h5"):
            heading = (self._clean_text(h5) or "").replace("İ", "i").lower()
            if heading == "departman":
                p_el = h5.find_next_sibling("p")
                if p_el:
                    parts = [
                        chunk.lstrip("•").strip()
                        for chunk in p_el.stripped_strings
                        if chunk.lstrip("•").strip()
                    ]
                    if parts:
                        source_department = ", ".join(parts)
            elif heading == "lokasyon":
                p_el = h5.find_next_sibling("p")
                if p_el:
                    for chunk in p_el.stripped_strings:
                        raw_location_tokens.extend(
                            p.strip() for p in chunk.split(",") if p.strip()
                        )
            elif "kimler başvurabilir" in heading and h5.parent:
                for inp in h5.parent.select('input[type="button"].btn-ghost'):
                    val = str(inp.get("value", "")).strip()
                    if val:
                        audience_tags.append(val)

        if not raw_location_tokens:
            job_loc = jsonld.get("jobLocation")
            loc_list = job_loc if isinstance(job_loc, list) else ([job_loc] if isinstance(job_loc, dict) else [])
            for place in loc_list:
                if isinstance(place, dict):
                    addr = place.get("address") or {}
                    city = self._unescape_text(
                        addr.get("addressLocality") or addr.get("addressRegion")
                    )
                    if city:
                        raw_location_tokens.append(city)

        detail_location, detail_all_locations, detail_work_model = self._parse_locations(
            raw_location_tokens
        )

        # Tam açıklama (.job-content)
        full_description: Optional[str] = None
        content_el = soup.select_one(".job-content")
        if content_el:
            content_copy = BeautifulSoup(str(content_el), "html.parser")
            for bad in content_copy.select("style, script, .sharethis-inline-share-buttons"):
                bad.decompose()
            for div in content_copy.find_all("div", class_="text-center"):
                if "ilanı paylaş" in _tr_lower(div.get_text(" ", strip=True)):
                    div.decompose()
            for p_tag in content_copy.find_all("p", limit=2):
                txt = _tr_lower(p_tag.get_text(" ", strip=True))
                if txt in ("iş açıklaması", "job description"):
                    p_tag.decompose()
            full_description = self._clean_text(content_copy)

        if not full_description and isinstance(jsonld.get("description"), str):
            raw_desc = self._unescape_text(jsonld["description"])
            if raw_desc:
                full_description = self._clean_text(BeautifulSoup(raw_desc, "html.parser")) or raw_desc

        published_at = self._normalize_iso_date(
            jsonld.get("datePosted") if isinstance(jsonld.get("datePosted"), str) else None
        )
        employment_type = (
            str(jsonld.get("employmentType")) if jsonld.get("employmentType") else None
        )

        detail_deadline = job.application_deadline
        if not detail_deadline:
            badge_el = soup.select_one(".badge-circle-green, .badge-circle-orange")
            detail_deadline = self._normalize_deadline(self._clean_text(badge_el))

        work_model = self._infer_work_model(
            detail_work_model or job.work_model,
            full_description,
        )
        job_type = self._infer_job_type(job.title, employment_type, audience_tags) or job.job_type
        short_summary = self._make_short_summary(full_description) or job.short_summary

        return job.model_copy(
            update={
                "location": detail_location or job.location,
                "all_locations": detail_all_locations if detail_location else job.all_locations,
                "work_model": work_model,
                "job_type": job_type,
                "short_summary": short_summary,
                "full_description": full_description,
                "published_at": published_at or job.published_at,
                "application_deadline": detail_deadline,
                "source_department": source_department or job.source_department,
            }
        )

    def _extract_program_detail(self, soup: BeautifulSoup, job: RawJobListing) -> RawJobListing:
        """Yetenek Gelişim Programı sayfalarındaki (#acc .item) akordeon içeriklerini ayıklar."""
        qa_blocks: List[str] = []
        deadline_from_acc: Optional[str] = None

        for item in soup.select("#acc .item"):
            question_el = item.find("a")
            answer_el = item.find("p")
            question = self._clean_text(question_el)
            answer = self._clean_text(answer_el)
            if question and answer:
                qa_blocks.append(f"{question} {answer}")
                if "son başvuru" in question.replace("İ", "i").lower() and not deadline_from_acc:
                    deadline_from_acc = self._normalize_deadline(answer)
            elif answer:
                qa_blocks.append(answer)

        full_description = " ".join(qa_blocks).strip() if qa_blocks else None
        short_summary = self._make_short_summary(full_description) or job.short_summary
        work_model = self._infer_work_model(job.work_model, full_description)
        job_type = self._infer_job_type(job.title, None, [], is_talent_program=True)

        return job.model_copy(
            update={
                "work_model": work_model,
                "job_type": job_type or job.job_type,
                "short_summary": short_summary,
                "full_description": full_description,
                "application_deadline": deadline_from_acc or job.application_deadline,
            }
        )

    def _parse_detail_page(self, html_text: str, job: RawJobListing) -> RawJobListing:
        """Detay sayfasının normal ilan mı yoksa yetenek programı mı olduğunu seçip zenginleştirir."""
        soup = BeautifulSoup(html_text, "html.parser")
        jsonld = self._extract_job_posting_jsonld(soup)

        if soup.select_one(".job-content") or jsonld:
            return self._extract_regular_detail(soup, jsonld, job)
        if soup.select_one("#acc .item"):
            return self._extract_program_detail(soup, job)
        return job

    def _parse_page(self, html_text: str) -> List[RawJobListing]:
        """Liste/AJAX HTML yanıtındaki a.position kartlarını RawJobListing listesine çevirir."""
        soup = BeautifulSoup(html_text, "html.parser")
        listings: List[RawJobListing] = []
        for card in soup.select("a.position"):
            listing = self._parse_card(card)
            if listing:
                listings.append(listing)
        return listings

    def scrape(self) -> List[RawJobListing]:
        """Toptalent ilanlarını sayfalı olarak çeker ve istenirse detay sayfalarını işler."""
        all_listings: List[RawJobListing] = []
        seen_urls: Set[str] = set()
        self.last_scrape_completed = False
        had_fetch_or_parse_error = False

        page_num = 1
        try:
            while self.max_pages is None or page_num <= self.max_pages:
                logger.info(f"[{self.platform_name}] Sayfa {page_num} taranıyor...")
                html_text = self.fetch_search_page(page_num)
                if html_text is None:
                    had_fetch_or_parse_error = True
                    logger.warning(
                        f"[{self.platform_name}] Sayfa {page_num} indirilemedi; tarama kısmi kaldı."
                    )
                    break

                page_listings = self._parse_page(html_text)
                if not page_listings:
                    if page_num == 1:
                        had_fetch_or_parse_error = True
                        logger.warning(
                            f"[{self.platform_name}] Sayfa 1 indirildi fakat 0 ilan ayrıştırıldı; "
                            "tarama güvenli şekilde kısmi işaretlendi."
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

                if added_count == 0 and page_num > 1:
                    break

                page_num += 1
                if self.max_pages is None or page_num <= self.max_pages:
                    time.sleep(self.delay_seconds)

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
