import json
import re
import time
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup, Tag
from loguru import logger
from pydantic import ValidationError

from src.models.job import RawJobListing
from src.scrapers.base_scraper import BaseScraper

WORK_MODEL_MAP: Dict[str, str] = {
    "iş yerinde": "Ofiste",
    "isyeri": "Ofiste",
    "ofiste": "Ofiste",
    "ofisten": "Ofiste",
    "yerinde": "Ofiste",
    "on-site": "Ofiste",
    "onsite": "Ofiste",
    "in-office": "Ofiste",
    "hibrit": "Hibrit",
    "hybrid": "Hibrit",
    "uzaktan": "Uzaktan",
    "online": "Uzaktan",
    "remote": "Uzaktan",
    "evden": "Uzaktan",
}

JOB_TYPE_MAP: Dict[str, str] = {
    "stajyer": "Stajyer",
    "staj": "Stajyer",
    "intern": "Stajyer",
    "tam zamanlı": "Tam Zamanlı",
    "sürekli / tam zamanlı": "Tam Zamanlı",
    "yarı zamanlı": "Yarı Zamanlı",
    "part time": "Yarı Zamanlı",
    "part-time": "Yarı Zamanlı",
    "dönemsel": "Dönemsel",
    "proje bazlı": "Proje Bazlı",
    "serbest zamanlı": "Serbest Zamanlı",
    "freelance": "Serbest Zamanlı",
    "gönüllü": "Gönüllü",
}

_IGNORED_FEATURE_TAGS: Set[str] = {
    "yeni",
    "acil",
    "sponsorlu ilan",
    "güncel",
}

_DEADLINE_PLACEHOLDERS: Set[str] = {
    "",
    "-",
    "--",
    "yok",
    "none",
    "null",
    "undefined",
    "bilinmiyor",
    "belirtilmemiş",
    "belirtilmedi",
    "n/a",
    "na",
}

_TR_MONTH_MAP: Dict[str, int] = {
    "ocak": 1,
    "oca": 1,
    "şubat": 2,
    "subat": 2,
    "şub": 2,
    "mart": 3,
    "mar": 3,
    "nisan": 4,
    "nis": 4,
    "mayıs": 5,
    "mayis": 5,
    "may": 5,
    "haziran": 6,
    "haz": 6,
    "temmuz": 7,
    "tem": 7,
    "ağustos": 8,
    "agustos": 8,
    "ağu": 8,
    "eylül": 9,
    "eylul": 9,
    "eyl": 9,
    "ekim": 10,
    "eki": 10,
    "kasım": 11,
    "kasim": 11,
    "kas": 11,
    "aralık": 12,
    "aralik": 12,
    "ara": 12,
}


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') Unicode birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


class KariyerScraper(BaseScraper):
    """
    Kariyer.net üzerindeki staj ve genç yetenek ilanlarını toplayan scraper.
    Liste sayfasındaki kartları (`a[data-test="ad-card-item"]`) ve isteğe bağlı olarak
    detay sayfalarını ayrıştırır.
    """

    def __init__(
        self,
        category_path: str = "/is-ilanlari/stajyer",
        max_pages: Optional[int] = 2,
        delay_seconds: float = 1.2,
        fetch_details: bool = True,
        detail_delay_seconds: float = 1.2,
        known_urls: Optional[Set[str]] = None,
        request_delay: Optional[float] = None,
    ):
        super().__init__(platform_name="Kariyer.net", base_url="https://www.kariyer.net")
        self.category_path = category_path
        self.start_url = urljoin(self.base_url, category_path)
        self.max_pages = max_pages
        if request_delay is not None:
            delay_seconds = request_delay
            detail_delay_seconds = request_delay
        self.delay_seconds = delay_seconds
        self.fetch_details = fetch_details
        self.detail_delay_seconds = detail_delay_seconds
        self.request_delay = detail_delay_seconds
        self.known_urls = known_urls
        self.last_scrape_completed: bool = False
        self.headers.update(
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": self.start_url,
            }
        )

    @staticmethod
    def _clean_text(element: Optional[Tag]) -> Optional[str]:
        """HTML etiketindeki fazla boşluk ve satır sonlarını temizler."""
        if not element:
            return None
        cleaned = " ".join(element.get_text(" ", strip=True).split())
        return cleaned or None

    @staticmethod
    def _clean_job_url(raw_href: str, base_url: str) -> Optional[str]:
        """İlan bağlantısını mutlak URL'ye çevirir ve takip query parametrelerini temizler."""
        href = (raw_href or "").strip()
        if not href or "/is-ilani/" not in href:
            return None
        full = urljoin(base_url, href)
        parts = urlsplit(full)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))

    @staticmethod
    def _page_url(base_start_url: str, page_num: int) -> str:
        """Sayfa numarasına karşılık gelen Kariyer.net liste URL'sini üretir."""
        if page_num <= 1:
            return base_start_url
        parts = urlsplit(base_start_url)
        query_items = [(k, v) for k, v in parse_qsl(parts.query) if k != "cp"]
        query_items.append(("cp", str(page_num)))
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_items), ""))

    @staticmethod
    def _make_short_summary(full_text: Optional[str], max_length: int = 240) -> Optional[str]:
        """Tam açıklamadan kelime bölmeden 1–2 cümlelik kısa özet çıkarır."""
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
    def _normalize_closing_date(raw_value: Optional[str]) -> Optional[str]:
        """Tarih metnini temizler; boş/yer tutucu değerleri eler ve DD.MM.YYYY biçimine normalize eder."""
        if not raw_value or not isinstance(raw_value, str):
            return None

        cleaned = " ".join(raw_value.split()).strip()
        lowered = _tr_lower(cleaned)
        if lowered in _DEADLINE_PLACEHOLDERS:
            return None

        # ISO tarih (YYYY-MM-DD...) -> DD.MM.YYYY
        iso_match = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[Tt].*)?$", cleaned)
        if iso_match:
            y, m, d = iso_match.groups()
            return f"{d}.{m}.{y}"

        # DD.MM.YYYY / DD/MM/YYYY / DD-MM-YYYY (tek haneli gün/ay dahil) -> DD.MM.YYYY
        dmy_match = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", cleaned)
        if dmy_match:
            d, m, y = map(int, dmy_match.groups())
            return f"{d:02d}.{m:02d}.{y:04d}"

        # Türkçe ay isimli tarih ("26 Aralık 2026") -> DD.MM.YYYY
        tr_match = re.fullmatch(r"(\d{1,2})\s+([a-zçğıöşü]+)\.?\s+(\d{4})", lowered)
        if tr_match:
            day_str, month_name, year_str = tr_match.groups()
            month_num = _TR_MONTH_MAP.get(month_name)
            if month_num:
                return f"{int(day_str):02d}.{month_num:02d}.{int(year_str):04d}"

        return cleaned

    @staticmethod
    def _extract_closing_date(
        soup: BeautifulSoup,
        raw_html: str,
        jsonld: Dict,
    ) -> Optional[str]:
        """
        Kariyer.net detay sayfasından son başvuru tarihini sırasıyla:
        1) [closingdate] HTML niteliği
        2) Gizli span/metin içindeki closingDate:DD.MM.YYYY
        3) Nuxt SSR script yükündeki closingDate:"..."
        4) JSON-LD validThrough
        5) Görünür Türkçe/İngilizce metin ("Son Başvuru: 15 Ocak 2027" vb.)
        kaynaklarından çıkarır.
        """
        # 1. <div closingdate="26.12.2026" ...>
        for el in soup.select("[closingdate]"):
            attr_val = el.get("closingdate")
            if isinstance(attr_val, str):
                normalized = KariyerScraper._normalize_closing_date(attr_val)
                if normalized:
                    return normalized

        # 2. <span style="display:none;">closingDate:26.12.2026</span>
        if raw_html:
            for match in re.finditer(r"closingDate:\s*(\d{1,2}\.\d{1,2}\.\d{4})", raw_html):
                normalized = KariyerScraper._normalize_closing_date(match.group(1))
                if normalized:
                    return normalized

            # 3. Nuxt SSR payload: closingDate:"26 Aralık 2026"
            for match in re.finditer(r'(?:"closingDate"|closingDate)\s*:\s*"([^"]+)"', raw_html):
                normalized = KariyerScraper._normalize_closing_date(match.group(1))
                if normalized:
                    return normalized

        # 4. JSON-LD validThrough fallback
        if isinstance(jsonld, dict) and isinstance(jsonld.get("validThrough"), str):
            normalized = KariyerScraper._normalize_closing_date(jsonld.get("validThrough"))
            if normalized:
                return normalized

        # 5. Görünür Türkçe/İngilizce metin fallback (örn. "Son Başvuru: 15 Ocak 2027")
        visible_text = _tr_lower(" ".join(soup.get_text(" ", strip=True).split()))
        if visible_text:
            text_match = re.search(
                r"(?:son\s+başvuru(?:\s+tarihi)?|başvuru\s+bitiş(?:\s+tarihi)?|application\s+deadline|closing\s+date)"
                r"\s*[:\-]\s*"
                r"(\d{4}-\d{2}-\d{2}(?:t[^\s,;|]+)?|\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2}\s+[a-zçğıöşü]+\.?\s+\d{4})",
                visible_text,
            )
            if text_match:
                normalized = KariyerScraper._normalize_closing_date(text_match.group(1))
                if normalized:
                    return normalized

        return None

    @staticmethod
    def _normalize_work_model(raw_text: Optional[str]) -> Optional[str]:
        """Kariyer.net çalışma modeli metnini standart biçime çevirir."""
        if not raw_text:
            return None
        parts = [p.strip() for p in re.split(r"[,/|]+", raw_text) if p.strip()]
        models: List[str] = []
        seen: Set[str] = set()
        for part in parts:
            mapped = WORK_MODEL_MAP.get(_tr_lower(part))
            if mapped and mapped not in seen:
                seen.add(mapped)
                models.append(mapped)
        return " / ".join(models) if models else None

    @staticmethod
    def _normalize_job_type(raw_text: Optional[str]) -> Optional[str]:
        """Kariyer.net ilan türü metnini standart biçime çevirir."""
        if not raw_text:
            return None
        cleaned = _tr_lower(" ".join(raw_text.split()))
        if cleaned in JOB_TYPE_MAP:
            return JOB_TYPE_MAP[cleaned]
        for key, val in JOB_TYPE_MAP.items():
            if key in cleaned:
                return val
        return None

    @staticmethod
    def _normalize_published_at(raw_text: Optional[str]) -> Optional[str]:
        """Yayınlanma / güncellenme metnini okunaklı biçime getirir."""
        if not raw_text:
            return None
        cleaned = " ".join(raw_text.split()).strip()
        if not cleaned:
            return None
        lowered = _tr_lower(cleaned)
        if re.fullmatch(r"\d+\s+(dakika|saat|gün|hafta|ay)", lowered) or lowered in ("bugün", "dün"):
            return cleaned if lowered in ("bugün", "dün") else f"{cleaned} önce"
        return cleaned

    @staticmethod
    def _normalize_locations(raw_text: Optional[str]) -> Tuple[Optional[str], List[str], bool]:
        """
        Kariyer.net lokasyon metninden (`İstanbul(Asya)`, `İstanbul(Avr.)`,
        `İstanbul(Asya) (Ümraniye)`, `Ankara +2`, `İzmir, Manisa`) temiz şehir listesi
        ve kısa ekran metni üretir.

        Dönüş: (gorunen_lokasyon, temiz_sehirler_listesi, coklu_ek_var_mi)
        """
        if not raw_text:
            return None, [], False

        text = " ".join(raw_text.split()).strip()
        if not text:
            return None, [], False

        lowered_full = _tr_lower(text)
        if "tüm türkiye" in lowered_full or lowered_full == "türkiye":
            return "Tüm Türkiye", [], False

        plus_match = re.search(r"\s*\+\s*(\d+)(?:\s+il(?:\s+daha)?)?\s*$", text, flags=re.IGNORECASE)
        extra_count = plus_match.group(1) if plus_match else None
        if plus_match:
            text = text[: plus_match.start()].strip(" ,/")

        raw_parts = [p.strip() for p in re.split(r"[,;/]+", text) if p.strip()]
        cities: List[str] = []
        seen_cities: Set[str] = set()
        display_parts: List[str] = []

        for part in raw_parts:
            # Yaka bilgisini okunaklı koru (`İstanbul(Asya)` -> `İstanbul (Anadolu)`, `İstanbul(Avr.)` -> `İstanbul (Avrupa)`)
            side_match = re.search(r"\((asya|anadolu|avr\.?|avrupa)\)", part, flags=re.IGNORECASE)
            side_label = None
            if side_match:
                raw_side = _tr_lower(side_match.group(1))
                side_label = "Anadolu" if raw_side in ("asya", "anadolu") else "Avrupa"

            base_city = re.sub(r"\([^)]*\)", "", part).strip(" -–,/")
            if not base_city:
                continue

            city_key = _tr_lower(base_city)
            if city_key not in seen_cities:
                seen_cities.add(city_key)
                cities.append(base_city)

            if side_label and len(raw_parts) == 1:
                display_parts.append(f"{base_city} ({side_label})")
            elif base_city not in display_parts:
                display_parts.append(base_city)

        if not cities:
            return None, [], bool(extra_count)

        if len(cities) > 20:
            location_str = "Tüm Türkiye"
        elif extra_count:
            location_str = f"{display_parts[0]} (+{extra_count})"
        elif len(display_parts) > 3:
            location_str = f"{', '.join(display_parts[:2])} (+{len(display_parts) - 2} şehir)"
        else:
            location_str = ", ".join(display_parts)

        return location_str, cities, bool(extra_count)

    def _parse_card(self, card: Tag) -> Optional[RawJobListing]:
        """Tek bir Kariyer.net ilan kartından temel alanları ayrıştırır."""
        job_url = self._clean_job_url(card.get("href", ""), self.base_url)
        if not job_url:
            return None

        title = self._clean_text(card.select_one('[data-test="ad-card-title"]'))
        company_name = self._clean_text(card.select_one('[data-test="subtitle"]'))
        if not title or not company_name:
            return None

        logo_url: Optional[str] = None
        logo_img = card.select_one('img[data-test="company-image"]')
        if logo_img:
            candidate = (logo_img.get("src") or logo_img.get("data-src") or "").strip()
            if candidate.startswith(("http://", "https://")):
                logo_url = candidate

        raw_location = self._clean_text(card.select_one('[data-test="location"]'))
        location_str, cities, _ = self._normalize_locations(raw_location)

        raw_work_model = self._clean_text(card.select_one('[data-test="work-model"]'))
        work_model = self._normalize_work_model(raw_work_model)

        raw_badge = self._clean_text(
            card.select_one('[data-test="mapped-badges"] [data-test="text"]')
        )
        job_type = self._normalize_job_type(raw_badge)
        if not job_type and ("staj" in _tr_lower(title) or "staj" in _tr_lower(self.category_path)):
            job_type = "Stajyer"

        published_at = self._normalize_published_at(
            self._clean_text(card.select_one('[data-test="ad-date"]'))
        )

        try:
            return RawJobListing(
                title=title,
                company_name=company_name,
                job_url=job_url,
                company_logo_url=logo_url,
                location=location_str,
                all_locations=cities,
                work_model=work_model,
                job_type=job_type,
                published_at=published_at,
                source_platform=self.platform_name,
            )
        except ValidationError as e:
            logger.debug(f"[{self.platform_name}] Kart doğrulama hatası ({job_url}): {e}")
            return None

    def _parse_page(self, html: str) -> List[RawJobListing]:
        """Bir liste sayfasındaki tüm Kariyer.net ilan kartlarını ayıklar."""
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select('a[data-test="ad-card-item"][href*="/is-ilani/"]')
        if not cards:
            cards = soup.select('a.k-ad-card[href*="/is-ilani/"]')

        listings: List[RawJobListing] = []
        for card in cards:
            parsed = self._parse_card(card)
            if parsed:
                listings.append(parsed)
        return listings

    def _parse_detail_page(self, html: str, base_job: RawJobListing) -> RawJobListing:
        """Kariyer.net ilan detay sayfasından açıklama, kriterler, departman ve tarih bilgilerini tamamlar."""
        soup = BeautifulSoup(html, "html.parser")
        jsonld = self._extract_job_posting_jsonld(soup)

        # Lokasyon zenginleştirme (+N çoklu şehir veya detaydaki ilçe/şehir bilgisi)
        location_str = base_job.location
        all_locations = list(base_job.all_locations)
        detail_loc_raw = self._clean_text(soup.select_one('[data-test="company-location"]'))
        if detail_loc_raw:
            det_loc_str, det_cities, _ = self._normalize_locations(detail_loc_raw)
            if det_cities and (not all_locations or "(+" in (location_str or "")):
                all_locations = det_cities
                location_str = det_loc_str or location_str
            elif not location_str and det_loc_str:
                location_str = det_loc_str

        # Yayınlanma / güncellenme tarihi
        published_at = base_job.published_at
        detail_pub = self._normalize_published_at(
            self._clean_text(soup.select_one('[data-test="updated-date"]'))
        )
        if detail_pub:
            published_at = detail_pub
        elif not published_at and isinstance(jsonld.get("datePosted"), str):
            published_at = jsonld["datePosted"].strip() or None

        # Son başvuru tarihi ([closingdate], gizli span, Nuxt closingDate, JSON-LD validThrough)
        application_deadline = base_job.application_deadline
        if not application_deadline:
            application_deadline = self._extract_closing_date(soup, html, jsonld)

        # Özellik çipleri: çalışma şekli, ilan türü, departman/alan
        work_models: List[str] = []
        job_types: List[str] = []
        dept_candidates: List[str] = []

        for item in soup.select('[data-test="job-feature-item"]'):
            text = self._clean_text(item)
            if not text:
                continue
            lowered = _tr_lower(text)
            if lowered in _IGNORED_FEATURE_TAGS:
                continue

            wm = self._normalize_work_model(text)
            if wm:
                for m in wm.split(" / "):
                    if m not in work_models:
                        work_models.append(m)
                continue

            jt = self._normalize_job_type(text)
            if jt:
                if jt not in job_types:
                    job_types.append(jt)
                continue

            if text not in dept_candidates:
                dept_candidates.append(text)

        work_model = " / ".join(work_models) if work_models else base_job.work_model

        if "Stajyer" in job_types:
            job_type = "Stajyer"
        elif job_types:
            job_type = job_types[0]
        else:
            job_type = base_job.job_type

        source_department = (
            ", ".join(dept_candidates) if dept_candidates else base_job.source_department
        )

        # İş ilanı açıklaması + aday kriterleri
        desc_el = (
            soup.select_one('[data-test="qualifications-and-job-description"]')
            or soup.select_one(".job-detail-qualifications")
            or soup.select_one(".job-detail-container-description")
            or soup.select_one(".job-detail-content")
        )
        desc_text = ""
        if desc_el:
            lines = [
                " ".join(line.split())
                for line in desc_el.get_text("\n").splitlines()
                if line.strip()
            ]
            desc_text = "\n".join(lines).strip()

        criteria_lines: List[str] = []
        titles = soup.select('[data-test="alignment-list-title"]')
        values = soup.select('[data-test="alignment-list-value"]')
        for t_el, v_el in zip(titles, values):
            t_txt = (self._clean_text(t_el) or "").lstrip("•").strip()
            v_txt = self._clean_text(v_el)
            if t_txt and v_txt:
                criteria_lines.append(f"- {t_txt}: {v_txt}")

        full_description = desc_text
        if criteria_lines:
            criteria_block = "Aday Kriterleri:\n" + "\n".join(criteria_lines)
            full_description = (
                f"{desc_text}\n\n{criteria_block}" if desc_text else criteria_block
            )

        short_summary = self._make_short_summary(desc_text) or base_job.short_summary

        return base_job.model_copy(
            update={
                "location": location_str,
                "all_locations": all_locations,
                "work_model": work_model,
                "job_type": job_type,
                "source_department": source_department,
                "published_at": published_at,
                "application_deadline": application_deadline,
                "full_description": full_description or base_job.full_description,
                "short_summary": short_summary,
            }
        )

    def _fetch_detail_page(self, url: str) -> Tuple[Optional[str], Optional[int]]:
        """
        Detay sayfasını HTTP durum koduyla birlikte indirir.
        403/429 gibi engel veya rate-limit yanıtlarını çağıran tarafın ayırt edip
        taramayı güvenle durdurabilmesi için `(html_veya_None, status_code_veya_None)` döndürür.
        """
        logger.info(f"[{self.platform_name}] Sayfaya bağlanılıyor: {url}")
        try:
            client = self._get_client()
            response = client.get(url)
            status_code = response.status_code
            if status_code in (403, 429):
                logger.warning(
                    f"[{self.platform_name}] HTTP {status_code} alındı: {url}"
                )
                return None, status_code
            response.raise_for_status()
            logger.success(
                f"[{self.platform_name}] Sayfa başarıyla indirildi ({status_code})"
            )
            return response.text, status_code
        except httpx.HTTPStatusError as e:
            status_code = e.response.status_code
            logger.error(f"[{self.platform_name}] HTTP Hatası ({status_code}): {url}")
            return None, status_code
        except httpx.RequestError as e:
            logger.error(f"[{self.platform_name}] Bağlantı Hatası: {url} -> {e}")
        except Exception as e:
            logger.error(f"[{self.platform_name}] Beklenmeyen Hata: {e}")

        return None, None

    def scrape(self) -> List[RawJobListing]:
        """Kariyer.net ilanlarını sayfa sayfa tarar ve liste olarak döndürür."""
        all_listings: List[RawJobListing] = []
        seen_urls: Set[str] = set()
        had_fetch_or_parse_error = False
        self.last_scrape_completed = False

        page_num = 1
        try:
            while True:
                if self.max_pages is not None and page_num > self.max_pages:
                    break

                url = self._page_url(self.start_url, page_num)
                logger.info(f"[{self.platform_name}] Sayfa {page_num} taranıyor...")
                html = self.fetch_page(url)
                if not html:
                    had_fetch_or_parse_error = True
                    logger.warning(
                        f"[{self.platform_name}] Sayfa {page_num} indirilemedi; tarama kısmi kaldı."
                    )
                    break

                page_listings = self._parse_page(html)
                if not page_listings:
                    if page_num == 1:
                        had_fetch_or_parse_error = True
                        logger.warning(
                            f"[{self.platform_name}] Sayfa 1 indirildi fakat 0 ilan ayrıştırıldı "
                            "(site HTML yapısı değişmiş olabilir); tarama kısmi işaretlendi."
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
                    logger.info(
                        f"[{self.platform_name}] Sayfa {page_num} yeni benzersiz ilan içermiyor; sayfalama sonlandırıldı."
                    )
                    break

                page_num += 1
                if (self.max_pages is None or page_num <= self.max_pages) and self.delay_seconds > 0:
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
                    detail_html, status_code = self._fetch_detail_page(str(job.job_url))
                    if status_code in (403, 429):
                        logger.warning(
                            f"[{self.platform_name}] Detay taraması HTTP {status_code} nedeniyle "
                            f"durduruldu ({idx}/{len(all_listings)}: {job.job_url}). "
                            "Kalan ve zenginleştirilmemiş ilanlar atlandı."
                        )
                        self.last_scrape_completed = False
                        break

                    if detail_html:
                        enriched.append(self._parse_detail_page(detail_html, job))
                    else:
                        logger.warning(
                            f"[{self.platform_name}] Detay sayfası indirilemedi "
                            f"(HTTP {status_code}): {job.job_url}; zenginleştirilmemiş kart eklenmedi."
                        )
                        self.last_scrape_completed = False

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
