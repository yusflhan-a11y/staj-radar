import html
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag
from loguru import logger
from pydantic import ValidationError

from src.models.job import RawJobListing
from src.scrapers.base_scraper import BaseScraper

WORK_MODEL_MAP: Dict[str, str] = {
    "uzaktan": "Uzaktan",
    "uzaktan çalışma": "Uzaktan",
    "remote": "Uzaktan",
    "evden": "Uzaktan",
    "evden çalışma": "Uzaktan",
    "online": "Uzaktan",
    "hibrit": "Hibrit",
    "hybrid": "Hibrit",
    "karma": "Hibrit",
    "ofiste": "Ofiste",
    "ofisten": "Ofiste",
    "ofis": "Ofiste",
    "iş yerinde": "Ofiste",
    "işyerinde": "Ofiste",
    "yerinde": "Ofiste",
    "on-site": "Ofiste",
    "onsite": "Ofiste",
    "in-office": "Ofiste",
}

EMPLOYMENT_TYPE_MAP: Dict[str, str] = {
    "intern": "Stajyer",
    "internship": "Stajyer",
    "staj": "Stajyer",
    "stajyer": "Stajyer",
    "part_time": "Yarı Zamanlı",
    "part time": "Yarı Zamanlı",
    "part-time": "Yarı Zamanlı",
    "yarı zamanlı": "Yarı Zamanlı",
    "full_time": "Tam Zamanlı",
    "full time": "Tam Zamanlı",
    "full-time": "Tam Zamanlı",
    "tam zamanlı": "Tam Zamanlı",
    "sürekli / tam zamanlı": "Tam Zamanlı",
    "temporary": "Dönemsel",
    "dönemsel": "Dönemsel",
    "contractor": "Proje Bazlı",
    "contract": "Proje Bazlı",
    "proje bazlı": "Proje Bazlı",
    "freelance": "Serbest Zamanlı",
    "serbest zamanlı": "Serbest Zamanlı",
    "volunteer": "Gönüllü",
    "gönüllü": "Gönüllü",
}

_DATE_PLACEHOLDERS: Set[str] = {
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

_JOB_URL_RE = re.compile(r"^/is-ilani/[^/?#]+/?$", re.IGNORECASE)
_GENERIC_ANCHOR_TEXTS: Set[str] = {
    "incele",
    "detay",
    "detaylar",
    "başvur",
    "hemen başvur",
    "ilanı incele",
    "ilan detayı",
}

# İşin Olsun sıkça mavi yaka / deneyimli ilanları stajyer sonuçlarına karıştırır.
_EXPLICIT_STUDENT_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|öğrenci)",
    re.IGNORECASE,
)
_STUDENT_SIGNAL_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|\btrainee\b|öğrenci|yeni\s+mezun|\baday\b|yetiştirilmek\s+üzere)",
    re.IGNORECASE,
)
_BLUE_COLLAR_OR_EXPERIENCED_BLOCKLIST = re.compile(
    r"(?<![a-zçğıöşü])(?:"
    r"usta(?:sı|başı)?|kalfa(?:sı)?|şoför(?:ü)?|kurye(?:si)?|kıdemli|senior|"
    r"müdür(?:ü)?|aşçıbaşı|garson|bulaşıkçı|temizlik|güvenlik\s+görevlisi|"
    r"depocu|forklift|sekreter|muhasebe\s+uzmanı"
    r")(?![a-zçğıöşü])",
    re.IGNORECASE,
)


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') Unicode birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def _valid_dmy(day: int, month: int, year: int) -> Optional[str]:
    """Geçerli takvim tarihini DD.MM.YYYY biçimine çevirir; geçersizse None döner."""
    try:
        dt = datetime(year, month, day)
        return dt.strftime("%d.%m.%Y")
    except ValueError:
        return None


class IsinOlsunScraper(BaseScraper):
    """
    İşin Olsun (isinolsun.com) üzerindeki stajyer ilanlarını toplayan scraper.
    Liste sayfalarındaki `/is-ilani/...` bağlantılarını tarar, sıkı öğrenci/staj
    filtresi uygular ve isteğe bağlı olarak detay sayfalarından açıklama, çalışma
    türü/modeli, şirket, konum ve tarih alanlarını zenginleştirir.
    """

    LISTING_PATH = "/is-ilanlari/stajyer"

    def __init__(
        self,
        max_pages: Optional[int] = 2,
        only_internships: bool = False,
        fetch_details: bool = True,
        request_delay: float = 0.5,
        known_urls: Optional[Set[str]] = None,
    ):
        super().__init__(platform_name="İşin Olsun", base_url="https://isinolsun.com")
        self.start_url = urljoin(self.base_url, self.LISTING_PATH)
        self.max_pages = max_pages
        self.only_internships = only_internships
        self.fetch_details = fetch_details
        self.request_delay = request_delay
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
    def _clean_str(value: Optional[str]) -> Optional[str]:
        """Metin içindeki HTML karakter kodlarını ve fazla boşlukları temizler."""
        if not value or not isinstance(value, str):
            return None
        unescaped = html.unescape(value)
        cleaned = " ".join(unescaped.split()).strip()
        return cleaned or None

    @staticmethod
    def _page_url(base_start_url: str, page_num: int) -> str:
        """Sayfa numarasına karşılık gelen İşin Olsun liste URL'sini üretir."""
        if page_num <= 1:
            return base_start_url
        parts = urlsplit(base_start_url)
        query_items = [(k, v) for k, v in parse_qsl(parts.query) if k != "page"]
        query_items.append(("page", str(page_num)))
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_items), ""))

    @staticmethod
    def _clean_job_url(raw_href: str, base_url: str) -> Optional[str]:
        """
        İlan bağlantısını mutlak URL'ye çevirir; takip query parametrelerini temizler
        ve yalnızca `/is-ilani/...` ilan detay bağlantılarını kabul eder.
        """
        href = (raw_href or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            return None

        full = urljoin(base_url, href)
        parts = urlsplit(full)
        if parts.scheme not in ("http", "https"):
            return None
        if "isinolsun.com" not in parts.netloc.lower():
            return None

        path = parts.path or ""
        if not _JOB_URL_RE.match(path):
            return None

        return urlunsplit((parts.scheme, parts.netloc, path.rstrip("/"), "", ""))

    @staticmethod
    def _normalize_date(raw_value: Optional[str]) -> Optional[str]:
        """
        ISO (YYYY-MM-DD...), DD.MM.YYYY / DD/MM/YYYY / DD-MM-YYYY veya Türkçe ay adlı
        tarih metinlerini DD.MM.YYYY biçimine çevirir. Eksik, yer tutucu veya göreli
        ('15+ gün' gibi) değerlerde None döner.
        """
        cleaned = IsinOlsunScraper._clean_str(raw_value)
        if not cleaned:
            return None

        lowered = _tr_lower(cleaned)
        if lowered in _DATE_PLACEHOLDERS:
            return None

        iso_match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})(?:[T\s].*)?", cleaned)
        if iso_match:
            y, m, d = map(int, iso_match.groups())
            return _valid_dmy(d, m, y)

        dmy_match = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", cleaned)
        if dmy_match:
            d, m, y = map(int, dmy_match.groups())
            return _valid_dmy(d, m, y)

        tr_match = re.search(r"\b(\d{1,2})\s+([a-zçğıöşü]+)\.?\s+(\d{4})\b", lowered)
        if tr_match:
            day_str, month_name, year_str = tr_match.groups()
            month_num = _TR_MONTH_MAP.get(month_name)
            if month_num:
                return _valid_dmy(int(day_str), month_num, int(year_str))

        return None

    @staticmethod
    def _make_short_summary(full_text: Optional[str], max_length: int = 220) -> Optional[str]:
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
    def _clean_description_html(raw_desc: Optional[str]) -> Optional[str]:
        """HTML entity ve etiketlerini temizleyerek okunaklı düz metin üretir."""
        if not raw_desc or not isinstance(raw_desc, str):
            return None

        unescaped = html.unescape(raw_desc)
        if "&lt;" in unescaped or "&gt;" in unescaped:
            unescaped = html.unescape(unescaped)

        soup = BeautifulSoup(unescaped, "html.parser")
        lines = [
            " ".join(line.split())
            for line in soup.get_text("\n").splitlines()
            if line.strip()
        ]
        cleaned = "\n".join(lines).strip()
        return cleaned or None

    @staticmethod
    def _is_valid_student_title(title: Optional[str]) -> bool:
        """
        İşin Olsun başlık filtresi:
        Başlıkta açık bir öğrenci/staj sinyali bulunmalı; mavi yaka / deneyimli
        engelleme listesine giren ilanlar açıkça `staj`/`intern`/`öğrenci`
        etiketi taşımadığı sürece elenir.
        """
        if not title:
            return False

        tr_low = _tr_lower(title)
        en_low = title.lower()
        has_signal = bool(
            _STUDENT_SIGNAL_RE.search(tr_low) or _STUDENT_SIGNAL_RE.search(en_low)
        )
        if not has_signal:
            return False

        has_explicit = bool(
            _EXPLICIT_STUDENT_RE.search(tr_low) or _EXPLICIT_STUDENT_RE.search(en_low)
        )
        if not has_explicit and (
            _BLUE_COLLAR_OR_EXPERIENCED_BLOCKLIST.search(tr_low)
            or _BLUE_COLLAR_OR_EXPERIENCED_BLOCKLIST.search(en_low)
        ):
            return False

        return True

    @staticmethod
    def _strip_country_suffix(text: str) -> str:
        """Sondaki `, Türkiye` veya `/ Türkiye` gibi ülke eklerini temizler."""
        cleaned = re.sub(
            r"(?:\s*[,/\-–]\s*|\s+)t[üu]rkiye\s*$",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip(" -–,/")
        return cleaned

    @staticmethod
    def _normalize_city_part(raw_text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Tek bir şehir/bölge metnini `(görünen_ad, temel_şehir)` çiftine çevirir.
        İstanbul yakası kesin olarak `İstanbul (Anadolu)` veya `İstanbul (Avrupa)`
        biçiminde standartlanır (asla `Asya` üretilmez).
        """
        cleaned = IsinOlsunScraper._strip_country_suffix(" ".join(raw_text.split()))
        if not cleaned:
            return None, None

        lowered = _tr_lower(cleaned)
        if "tüm türkiye" in lowered or lowered in ("türkiye", "turkiye", "türkiye geneli"):
            return "Tüm Türkiye", None

        if "istanbul" in lowered and ("anadolu" in lowered or "asya" in lowered):
            return "İstanbul (Anadolu)", "İstanbul"
        if "istanbul" in lowered and ("avrupa" in lowered or re.search(r"\bavr\.?\b", lowered)):
            return "İstanbul (Avrupa)", "İstanbul"

        # Herhangi bir nedenle '(Asya)' kaldıysa '(Anadolu)' olarak düzelt
        cleaned = re.sub(r"\(\s*asya\s*\)", "(Anadolu)", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\(\s*avr\.?\s*\)", "(Avrupa)", cleaned, flags=re.IGNORECASE)

        base_city = re.sub(r"\([^)]*\)", "", cleaned).strip(" -–,/")
        return cleaned, (base_city or cleaned)

    @staticmethod
    def _normalize_location_text(raw_text: Optional[str]) -> Tuple[Optional[str], List[str]]:
        """Lokasyon metnini temiz `location` ve `all_locations` alanlarına çevirir."""
        cleaned = IsinOlsunScraper._clean_str(raw_text)
        if not cleaned:
            return None, []

        cleaned = IsinOlsunScraper._strip_country_suffix(cleaned)
        if not cleaned:
            return None, []

        lowered_full = _tr_lower(cleaned)
        if "tüm türkiye" in lowered_full or lowered_full in ("türkiye", "turkiye", "türkiye geneli"):
            return "Tüm Türkiye", []

        display_parts: List[str] = []
        seen_display: Set[str] = set()
        cities: List[str] = []
        seen_cities: Set[str] = set()
        is_nationwide = False

        for part in re.split(r"[,;/]+", cleaned):
            display_name, base_city = IsinOlsunScraper._normalize_city_part(part)
            if display_name == "Tüm Türkiye":
                is_nationwide = True
                break
            if display_name:
                disp_key = _tr_lower(display_name)
                if disp_key not in seen_display:
                    seen_display.add(disp_key)
                    display_parts.append(display_name)
            if base_city:
                city_key = _tr_lower(base_city)
                if city_key not in seen_cities:
                    seen_cities.add(city_key)
                    cities.append(base_city)

        if is_nationwide:
            return "Tüm Türkiye", []
        if not display_parts:
            return None, []
        if len(cities) > 20:
            return "Tüm Türkiye", []
        if len(display_parts) > 3:
            return f"{', '.join(display_parts[:2])} (+{len(display_parts) - 2} şehir)", cities
        return ", ".join(display_parts), cities

    @staticmethod
    def _normalize_work_model_text(raw_text: Optional[str]) -> Optional[str]:
        """Çalışma şekli metnini (`Uzaktan`, `Hibrit`, `Ofiste`) standartlar."""
        cleaned = IsinOlsunScraper._clean_str(raw_text)
        if not cleaned:
            return None

        models: List[str] = []
        seen: Set[str] = set()
        for part in re.split(r"[,/|•:]+", cleaned):
            raw_part = part.strip()
            mapped = WORK_MODEL_MAP.get(_tr_lower(raw_part)) or WORK_MODEL_MAP.get(raw_part.lower())
            if mapped and mapped not in seen:
                seen.add(mapped)
                models.append(mapped)

        return " / ".join(models) if models else None

    @staticmethod
    def _extract_work_model_from_soup(soup: BeautifulSoup) -> Optional[str]:
        """HTML rozetleri, etiketler ve bilgi bloklarından çalışma modelini çıkarır."""
        models: List[str] = []
        seen: Set[str] = set()
        selectors = (
            '[class*="badge"]',
            '[class*="tag"]',
            '[class*="chip"]',
            '[class*="label"]',
            '[class*="work"]',
            '[class*="model"]',
            '[class*="calisma"]',
            '[class*="meta"]',
            "ul li",
            "dt",
            "dd",
        )
        for selector in selectors:
            for el in soup.select(selector):
                txt = IsinOlsunScraper._clean_text(el)
                if not txt or len(txt) > 60:
                    continue
                normalized = IsinOlsunScraper._normalize_work_model_text(txt)
                if normalized:
                    for model in normalized.split(" / "):
                        if model not in seen:
                            seen.add(model)
                            models.append(model)

        return " / ".join(models) if models else None

    @staticmethod
    def _normalize_job_type(raw_text: Optional[str], title: Optional[str] = None) -> Optional[str]:
        """Çalışma türü bilgisini standart `job_type` değerine çevirir."""
        cleaned = IsinOlsunScraper._clean_str(raw_text)
        if cleaned:
            tr_low = _tr_lower(cleaned)
            ascii_low = cleaned.lower()
            mapped = EMPLOYMENT_TYPE_MAP.get(tr_low) or EMPLOYMENT_TYPE_MAP.get(ascii_low)
            if not mapped:
                for key, val in EMPLOYMENT_TYPE_MAP.items():
                    if key in tr_low or key in ascii_low:
                        mapped = val
                        break
            if mapped:
                return mapped

        if title and (
            "staj" in _tr_lower(title)
            or re.search(r"\bintern(?:ship|s)?\b", title, re.IGNORECASE)
        ):
            return "Stajyer"
        return None

    @staticmethod
    def _is_valid_logo_url(url: Optional[str]) -> bool:
        """Genel site logosu / data URI olmayan gerçek şirket logo URL'sini doğrular."""
        if not url or not url.startswith(("http://", "https://")):
            return False
        lowered = url.lower()
        if "logo-og.png" in lowered or "isinolsun-next" in lowered or "trust-stamp" in lowered:
            return False
        if "app-store" in lowered or "google-play" in lowered or "iskur-logo" in lowered:
            return False
        return True

    def _find_card_container(self, anchor: Tag) -> Tag:
        """İlan bağlantısını çevreleyen en yakın kart (`<article>` veya tek ilan kapsayıcısı) öğesini bulur."""
        article = anchor.find_parent("article")
        if isinstance(article, Tag):
            return article

        current: Optional[Tag] = anchor
        for _ in range(4):
            parent = current.parent if current else None
            if not isinstance(parent, Tag) or parent.name in ("body", "html", "[document]"):
                break
            job_links = {
                u
                for a in parent.select("a[href]")
                if (u := self._clean_job_url(a.get("href", ""), self.base_url))
            }
            if len(job_links) <= 1:
                current = parent
            else:
                break
        return current or anchor

    def _parse_card_anchor(self, anchor: Tag, job_url: str) -> Optional[RawJobListing]:
        """Liste sayfasındaki bir ilan kartından temel `RawJobListing` oluşturur."""
        card = self._find_card_container(anchor)

        title: Optional[str] = None
        for sel in (
            "h2",
            "h3",
            "h4",
            '[class*="title"]',
            '[class*="baslik"]',
            '[class*="position"]',
        ):
            el = anchor.select_one(sel) or card.select_one(sel)
            txt = self._clean_text(el)
            if txt and _tr_lower(txt) not in _GENERIC_ANCHOR_TEXTS:
                title = txt
                break

        if not title:
            anchor_text = self._clean_text(anchor)
            anchor_attr_title = self._clean_str(anchor.get("title"))
            if anchor_text and _tr_lower(anchor_text) not in _GENERIC_ANCHOR_TEXTS:
                title = anchor_text
            elif anchor_attr_title:
                title = anchor_attr_title

        if not title:
            return None

        # Mavi yaka / deneyimli ilanları erken aşamada ele
        if not self._is_valid_student_title(title):
            return None

        company_name: Optional[str] = None
        for sel in (
            '[data-preview="company"]',
            '[class*="company"]',
            '[class*="firma"]',
            '[class*="kurum"]',
            "[data-company]",
        ):
            el = card.select_one(sel)
            txt = self._clean_text(el)
            if txt and txt != title:
                company_name = txt
                break
        if not company_name:
            company_name = "Bilinmiyor"

        logo_url: Optional[str] = None
        for img in card.select("img"):
            candidate = (img.get("src") or img.get("data-src") or "").strip()
            if candidate and not candidate.startswith("data:"):
                resolved_logo = urljoin(self.base_url, candidate)
                if self._is_valid_logo_url(resolved_logo):
                    logo_url = resolved_logo
                    break

        location_str: Optional[str] = None
        all_locations: List[str] = []
        addr_el = card.select_one('[data-preview="address"], [class*="address"], [class*="location"], [class*="city"], [class*="sehir"]')
        if addr_el:
            loc_raw = self._clean_text(addr_el) or self._clean_str(addr_el.get("data-city"))
            if loc_raw:
                location_str, all_locations = self._normalize_location_text(loc_raw)

        work_model = self._extract_work_model_from_soup(card)

        published_at: Optional[str] = None
        for sel in ("time", '[class*="date"]', '[class*="tarih"]', '[class*="published"]', '[data-card-status]'):
            date_el = card.select_one(sel)
            if not date_el:
                continue
            date_txt = self._clean_str(date_el.get("datetime")) or self._clean_text(date_el)
            norm_date = self._normalize_date(date_txt)
            if norm_date:
                published_at = norm_date
                break

        job_type = self._normalize_job_type(None, title=title)
        for sel in ('[class*="tags"]', '[class*="type"]', '[class*="tur"]', '[class*="badge"]'):
            tag_txt = self._clean_text(card.select_one(sel))
            if tag_txt:
                jt = self._normalize_job_type(tag_txt, title=title)
                if jt:
                    job_type = jt
                    break

        try:
            return RawJobListing(
                title=title,
                company_name=company_name,
                company_logo_url=logo_url,
                job_url=job_url,
                location=location_str,
                all_locations=all_locations,
                work_model=work_model,
                job_type=job_type,
                published_at=published_at,
                source_platform=self.platform_name,
            )
        except ValidationError as e:
            logger.debug(f"[{self.platform_name}] Kart doğrulama hatası ({job_url}): {e}")
            return None

    def _parse_page(self, html_content: str) -> List[RawJobListing]:
        """Liste sayfasındaki tüm geçerli ve filtreden geçen `/is-ilani/...` kartlarını ayrıştırır."""
        soup = BeautifulSoup(html_content, "html.parser")
        listings_by_url: Dict[str, RawJobListing] = {}
        ordered_urls: List[str] = []

        for anchor in soup.select("a[href]"):
            job_url = self._clean_job_url(anchor.get("href", ""), self.base_url)
            if not job_url:
                continue

            parsed = self._parse_card_anchor(anchor, job_url)
            if not parsed:
                continue

            if job_url not in listings_by_url:
                listings_by_url[job_url] = parsed
                ordered_urls.append(job_url)
            else:
                existing = listings_by_url[job_url]
                if existing.company_name == "Bilinmiyor" and parsed.company_name != "Bilinmiyor":
                    listings_by_url[job_url] = parsed

        return [listings_by_url[u] for u in ordered_urls]

    @staticmethod
    def _extract_labeled_field(soup: BeautifulSoup, labels: Tuple[str, ...]) -> Optional[str]:
        """Detay sayfasındaki 'Çalışma Türü', 'Son Başvuru' gibi etiket-değer çiftlerini okur."""
        label_set = {_tr_lower(lbl) for lbl in labels}

        for dt in soup.find_all("dt"):
            dt_text = _tr_lower(IsinOlsunScraper._clean_text(dt) or "").rstrip(":")
            if dt_text in label_set:
                dd = dt.find_next_sibling("dd")
                val = IsinOlsunScraper._clean_text(dd)
                if val:
                    return val

        for heading in soup.find_all(["h3", "h4", "span", "strong", "div", "p"]):
            # Alt eleman çok uzun veya birden fazla çocuk içeriyorsa atla
            if heading.find(["p", "div", "section", "article"]):
                continue
            txt = _tr_lower(IsinOlsunScraper._clean_text(heading) or "").rstrip(":")
            if txt in label_set:
                sib = heading.find_next_sibling()
                if sib:
                    val = IsinOlsunScraper._clean_text(sib)
                    if val:
                        return val
        return None

    def _parse_detail_page(self, detail_html: str, base_job: RawJobListing) -> RawJobListing:
        """Detay sayfasından başlık, şirket, konum, açıklama, tarih ve çalışma bilgilerini zenginleştirir."""
        soup = BeautifulSoup(detail_html, "html.parser")

        title = base_job.title
        company_name = base_job.company_name

        h1 = soup.select_one("h1#job-detail-title, h1")
        if h1:
            title_span = h1.select_one('[class*="title"]')
            company_el = h1.select_one('a[class*="company"], [class*="company"]')
            if title_span:
                parsed_title = self._clean_text(title_span)
                if parsed_title:
                    title = parsed_title
            elif not company_el:
                parsed_title = self._clean_text(h1)
                if parsed_title:
                    title = parsed_title

            if company_el:
                parsed_company = self._clean_text(company_el)
                if parsed_company:
                    company_name = parsed_company

        if company_name == "Bilinmiyor":
            for sel in ('a[href*="/firma-profil/"]', '[class*="company"]', '[class*="firma"]'):
                el = soup.select_one(sel)
                txt = self._clean_text(el)
                if txt and txt != title:
                    company_name = txt
                    break

        company_logo_url = base_job.company_logo_url
        for sel in ('img[class*="logo"]', "article img", "main img"):
            for img in soup.select(sel):
                candidate = (img.get("src") or img.get("data-src") or "").strip()
                if candidate and not candidate.startswith("data:"):
                    resolved_logo = urljoin(self.base_url, candidate)
                    if self._is_valid_logo_url(resolved_logo):
                        company_logo_url = resolved_logo
                        break
            if company_logo_url and company_logo_url != base_job.company_logo_url:
                break

        location_str = base_job.location
        all_locations = list(base_job.all_locations)
        for sel in ('[class*="addressText"]', '[class*="companyAddress"]', '[class*="address"]', '[class*="location"]'):
            el = soup.select_one(sel)
            if not el:
                continue
            loc_raw = self._clean_text(el)
            if loc_raw and "haritada gör" not in _tr_lower(loc_raw):
                norm_loc, norm_all = self._normalize_location_text(loc_raw)
                if norm_loc:
                    location_str = norm_loc
                    all_locations = norm_all
                    break

        full_description: Optional[str] = None
        for sel in (
            '[class*="description"]',
            '[itemprop="description"]',
            ".job-description",
            "#job-description",
            ".ilan-aciklama",
        ):
            desc_el = soup.select_one(sel)
            if desc_el:
                candidate_desc = self._clean_description_html(str(desc_el))
                if candidate_desc:
                    full_description = candidate_desc
                    break

        short_summary = (
            self._make_short_summary(full_description, max_length=220) or base_job.short_summary
        )

        raw_work_type = self._extract_labeled_field(
            soup, ("çalışma türü", "çalışma şekli", "pozisyon tipi", "job type")
        )
        work_model = (
            self._normalize_work_model_text(raw_work_type)
            or self._extract_work_model_from_soup(soup)
            or base_job.work_model
        )
        job_type = self._normalize_job_type(raw_work_type, title=title) or base_job.job_type

        published_at = base_job.published_at
        raw_pub = self._extract_labeled_field(
            soup, ("yayınlanma tarihi", "yayın tarihi", "güncelleme tarihi", "ilan tarihi")
        )
        if raw_pub:
            norm_pub = self._normalize_date(raw_pub)
            if norm_pub:
                published_at = norm_pub
        if not published_at:
            for sel in ("time", '[class*="published"]', '[class*="date"]', '[class*="tarih"]'):
                date_el = soup.select_one(sel)
                if not date_el:
                    continue
                date_raw = self._clean_str(date_el.get("datetime")) or self._clean_text(date_el)
                norm_pub = self._normalize_date(date_raw)
                if norm_pub:
                    published_at = norm_pub
                    break

        application_deadline = base_job.application_deadline
        raw_deadline = self._extract_labeled_field(
            soup, ("son başvuru", "son başvuru tarihi", "başvuru bitiş tarihi")
        )
        if raw_deadline:
            norm_deadline = self._normalize_date(raw_deadline)
            if norm_deadline:
                application_deadline = norm_deadline

        try:
            payload: Dict[str, Any] = base_job.model_dump()
            payload.update(
                {
                    "title": title,
                    "company_name": company_name,
                    "company_logo_url": company_logo_url,
                    "location": location_str,
                    "all_locations": all_locations,
                    "work_model": work_model,
                    "job_type": job_type,
                    "published_at": published_at,
                    "application_deadline": application_deadline,
                    "full_description": full_description or base_job.full_description,
                    "short_summary": short_summary,
                }
            )
            return RawJobListing.model_validate(payload)
        except ValidationError as e:
            logger.debug(
                f"[{self.platform_name}] Detay doğrulama hatası ({base_job.job_url}): {e}"
            )
            return base_job

    def _matches_only_internships(self, job: RawJobListing) -> bool:
        """`only_internships=True` açıkken sıkı staj/öğrenci kontrolü uygular."""
        if not self._is_valid_student_title(job.title):
            return False
        if job.job_type == "Stajyer":
            return True
        tr_low = _tr_lower(job.title or "")
        return bool(_STUDENT_SIGNAL_RE.search(tr_low) or _STUDENT_SIGNAL_RE.search((job.title or "").lower()))

    def scrape(self) -> List[RawJobListing]:
        """İşin Olsun stajyer ilanlarını sayfa sayfa tarar ve liste olarak döndürür."""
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
                page_html = self.fetch_page(url)
                if not page_html:
                    had_fetch_or_parse_error = True
                    logger.warning(
                        f"[{self.platform_name}] Sayfa {page_num} indirilemedi; tarama kısmi kaldı."
                    )
                    break

                page_listings = self._parse_page(page_html)
                if not page_listings:
                    if page_num == 1:
                        had_fetch_or_parse_error = True
                        logger.warning(
                            f"[{self.platform_name}] Sayfa 1 indirildi fakat 0 ilan ayrıştırıldı; "
                            "tarama kısmi işaretlendi."
                        )
                    else:
                        logger.info(
                            f"[{self.platform_name}] Sayfa {page_num} boş döndü; sayfalama sonlandırıldı."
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

                if added_count == 0:
                    logger.info(
                        f"[{self.platform_name}] Sayfa {page_num} yeni benzersiz ilan içermiyor; "
                        "sayfalama sonlandırıldı."
                    )
                    break

                page_num += 1
                if (self.max_pages is None or page_num <= self.max_pages) and self.request_delay > 0:
                    time.sleep(self.request_delay)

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
                    updated_job = (
                        self._parse_detail_page(detail_html, job) if detail_html else job
                    )

                    if not self._is_valid_student_title(updated_job.title):
                        continue
                    if not self.only_internships or self._matches_only_internships(updated_job):
                        enriched.append(updated_job)

                    if idx % 10 == 0 or idx == len(all_listings):
                        logger.info(
                            f"[{self.platform_name}] Detay tarama ilerlemesi: {idx}/{len(all_listings)}"
                        )

                    if idx < len(all_listings) and self.request_delay > 0:
                        time.sleep(self.request_delay)

                all_listings = enriched
            elif self.only_internships:
                all_listings = [
                    job for job in all_listings if self._matches_only_internships(job)
                ]
        finally:
            self.close()

        logger.success(
            f"[{self.platform_name}] Tarama bitti! Toplam {len(all_listings)} benzersiz ilan toplandı."
        )
        return all_listings
