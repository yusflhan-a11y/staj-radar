import html
import json
import re
import time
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

_JOB_URL_RE = re.compile(r"/is-ilani/.*-i\d+(?:/?$)", re.IGNORECASE)
_GENERIC_ANCHOR_TEXTS: Set[str] = {
    "incele",
    "detay",
    "detaylar",
    "başvur",
    "hemen başvur",
    "ilanı incele",
    "ilan detayı",
}
_INTERNSHIP_PATTERN = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|student|öğrenci|trainee|yeni\s+mezun|"
    r"yetiştirilmek\s+üzere|part[\s-]*time|yarı\s+zamanlı)",
    re.IGNORECASE,
)
_TITLE_STUDENT_EXPLICIT_PATTERN = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|student|öğrenci|yeni\s+mezun|trainee|\baday\b)",
    re.IGNORECASE,
)
_EXPERIENCED_TITLE_BLOCKLIST = re.compile(
    r"(?:(?<![a-zçğıöşü])(?:usta(?:sı|ba[sş]ı)?|kalfa(?:sı)?|şoför|kurye|kıdemli|senior|müdür(?:ü)?)(?![a-zçğıöşü]))",
    re.IGNORECASE,
)


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') Unicode birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


class ElemanScraper(BaseScraper):
    """
    Eleman.net üzerindeki staj ve genç yetenek ilanlarını toplayan scraper.
    Liste sayfalarındaki `/is-ilani/...-i<id>` bağlantılarını tarar ve isteğe bağlı
    olarak her ilanın detay sayfasındaki schema.org `JobPosting` JSON-LD ve HTML
    rozetlerini ayrıştırır.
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
        super().__init__(platform_name="Eleman.net", base_url="https://www.eleman.net")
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
        """Sayfa numarasına karşılık gelen Eleman.net liste URL'sini üretir."""
        if page_num <= 1:
            return base_start_url
        parts = urlsplit(base_start_url)
        query_items = [(k, v) for k, v in parse_qsl(parts.query) if k != "sayfa"]
        query_items.append(("sayfa", str(page_num)))
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_items), ""))

    @staticmethod
    def _clean_job_url(raw_href: str, base_url: str) -> Optional[str]:
        """
        İlan bağlantısını mutlak URL'ye çevirir; `/firma/is-ilani-ver` gibi ilan dışı
        bağlantıları eler ve takip query parametrelerini temizler.
        """
        href = (raw_href or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            return None

        full = urljoin(base_url, href)
        parts = urlsplit(full)
        if parts.scheme not in ("http", "https"):
            return None
        if "eleman.net" not in parts.netloc.lower():
            return None

        path = parts.path or ""
        if "/firma/" in path.lower():
            return None
        if not _JOB_URL_RE.search(path):
            return None

        return urlunsplit((parts.scheme, parts.netloc, path, "", ""))

    @staticmethod
    def _normalize_date(raw_value: Optional[str]) -> Optional[str]:
        """ISO (YYYY-MM-DD...) veya Türkçe tarih metnini DD.MM.YYYY biçimine çevirir."""
        cleaned = ElemanScraper._clean_str(raw_value)
        if not cleaned:
            return None

        lowered = _tr_lower(cleaned)
        if lowered in _DATE_PLACEHOLDERS:
            return None

        iso_match = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[T\s].*)?$", cleaned)
        if iso_match:
            y, m, d = iso_match.groups()
            return f"{d}.{m}.{y}"

        dmy_match = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", cleaned)
        if dmy_match:
            d, m, y = map(int, dmy_match.groups())
            return f"{d:02d}.{m:02d}.{y:04d}"

        tr_match = re.fullmatch(r"(\d{1,2})\s+([a-zçğıöşü]+)\.?\s+(\d{4})", lowered)
        if tr_match:
            day_str, month_name, year_str = tr_match.groups()
            month_num = _TR_MONTH_MAP.get(month_name)
            if month_num:
                return f"{int(day_str):02d}.{month_num:02d}.{int(year_str):04d}"

        return cleaned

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
        # Çift kaçışlı HTML (&amp;lt;p&amp;gt; gibi) olasılığına karşı ikinci tur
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
    def _extract_job_posting_jsonld(soup: BeautifulSoup) -> Dict[str, Any]:
        """Sayfadaki schema.org JobPosting JSON-LD verisini okur."""
        def _is_job_posting(node: Any) -> bool:
            if not isinstance(node, dict):
                return False
            node_type = node.get("@type")
            if node_type == "JobPosting":
                return True
            if isinstance(node_type, list) and "JobPosting" in node_type:
                return True
            return False

        for script in soup.find_all("script", type="application/ld+json"):
            raw = script.get_text(strip=True)
            if not raw:
                continue
            try:
                data = json.loads(raw, strict=False)
            except json.JSONDecodeError:
                continue

            if _is_job_posting(data):
                return data
            if isinstance(data, dict) and isinstance(data.get("@graph"), list):
                for item in data["@graph"]:
                    if _is_job_posting(item):
                        return item
            if isinstance(data, list):
                for item in data:
                    if _is_job_posting(item):
                        return item
        return {}

    @staticmethod
    def _normalize_city_part(raw_text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Tek bir şehir/bölge metnini (ör. `İstanbul Anadolu`, `İstanbul Avrupa`, `Ankara`)
        `(görünen_ad, temel_şehir)` çiftine çevirir.
        """
        cleaned = " ".join(raw_text.split()).strip(" -–,/")
        if not cleaned:
            return None, None

        lowered = _tr_lower(cleaned)
        if "tüm türkiye" in lowered or lowered in ("türkiye", "turkiye", "türkiye geneli"):
            return "Tüm Türkiye", None

        if "istanbul" in lowered and ("anadolu" in lowered or "asya" in lowered):
            return "İstanbul (Anadolu)", "İstanbul"
        if "istanbul" in lowered and ("avrupa" in lowered or "avr" in lowered):
            return "İstanbul (Avrupa)", "İstanbul"

        base_city = re.sub(r"\([^)]*\)", "", cleaned).strip(" -–,/")
        return cleaned, (base_city or cleaned)

    @staticmethod
    def _format_locations(display_parts: List[str], cities: List[str], is_nationwide: bool = False) -> Tuple[Optional[str], List[str]]:
        """Görünen lokasyon metni ile temiz şehir listesini birleştirir."""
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
    def _extract_locations_from_jsonld(job_location: Any) -> Tuple[Optional[str], List[str]]:
        """JSON-LD `jobLocation` alanından temiz `location` ve `all_locations` üretir."""
        if not job_location:
            return None, []

        items = job_location if isinstance(job_location, list) else [job_location]
        display_parts: List[str] = []
        seen_display: Set[str] = set()
        cities: List[str] = []
        seen_cities: Set[str] = set()
        is_nationwide = False

        for item in items:
            if not isinstance(item, dict):
                continue
            addr_raw = item.get("address")
            if isinstance(addr_raw, list):
                addr_entries = [a for a in addr_raw if isinstance(a, dict)]
            elif isinstance(addr_raw, dict):
                addr_entries = [addr_raw]
            else:
                addr_entries = [item]

            for addr in addr_entries:
                region = ElemanScraper._clean_str(addr.get("addressRegion"))
                locality = ElemanScraper._clean_str(addr.get("addressLocality"))

                candidate: Optional[str] = None
                if region and locality:
                    reg_low = _tr_lower(region)
                    loc_low = _tr_lower(locality)
                    if reg_low == "istanbul" and ("anadolu" in loc_low or "asya" in loc_low):
                        candidate = "İstanbul Anadolu"
                    elif reg_low == "istanbul" and ("avrupa" in loc_low or "avr" in loc_low):
                        candidate = "İstanbul Avrupa"
                    else:
                        candidate = region
                else:
                    candidate = region or locality

                if not candidate:
                    continue

                for piece in re.split(r"[,;/]+", candidate):
                    display_name, base_city = ElemanScraper._normalize_city_part(piece)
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

        return ElemanScraper._format_locations(display_parts, cities, is_nationwide)

    @staticmethod
    def _normalize_location_text(raw_text: Optional[str]) -> Tuple[Optional[str], List[str]]:
        """Liste kartındaki düz lokasyon metnini ayrıştırır."""
        cleaned = ElemanScraper._clean_str(raw_text)
        if not cleaned:
            return None, []

        display_parts: List[str] = []
        seen_display: Set[str] = set()
        cities: List[str] = []
        seen_cities: Set[str] = set()
        is_nationwide = False

        for part in re.split(r"[,;/]+", cleaned):
            display_name, base_city = ElemanScraper._normalize_city_part(part)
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

        return ElemanScraper._format_locations(display_parts, cities, is_nationwide)

    @staticmethod
    def _normalize_work_model_text(raw_text: Optional[str]) -> Optional[str]:
        """Tekil veya birleşik çalışma şekli metnini (`Uzaktan`, `Hibrit`, `Ofiste`) standartlar."""
        cleaned = ElemanScraper._clean_str(raw_text)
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
    def _extract_work_model_from_soup(soup: BeautifulSoup, jsonld: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """HTML rozetleri, liste öğeleri ve JSON-LD üzerinden çalışma şeklini çıkarır."""
        models: List[str] = []
        seen: Set[str] = set()

        if jsonld and isinstance(jsonld.get("jobLocationType"), str):
            if "telecommute" in jsonld["jobLocationType"].lower():
                seen.add("Uzaktan")
                models.append("Uzaktan")

        selectors = (
            '[class*="badge"]',
            '[class*="tag"]',
            '[class*="chip"]',
            '[class*="label"]',
            '[class*="work"]',
            '[class*="model"]',
            '[class*="calisma"]',
            '[class*="ozellik"]',
            '[class*="meta"]',
            '[class*="info"] li',
            '[class*="detail"] li',
            "ul li",
            "dt",
            "dd",
        )
        for selector in selectors:
            for el in soup.select(selector):
                txt = ElemanScraper._clean_text(el)
                if not txt or len(txt) > 70:
                    continue
                normalized = ElemanScraper._normalize_work_model_text(txt)
                if normalized:
                    for m in normalized.split(" / "):
                        if m not in seen:
                            seen.add(m)
                            models.append(m)

        return " / ".join(models) if models else None

    @staticmethod
    def _normalize_job_type(raw_employment: Any, title: Optional[str] = None) -> Tuple[Optional[str], str]:
        """
        JSON-LD `employmentType` (str veya list) değerini standart `job_type` değerine çevirir.
        Dönüş: (standart_job_type, ham_employment_metni)
        """
        tokens: List[str] = []
        if isinstance(raw_employment, str):
            cleaned = ElemanScraper._clean_str(raw_employment)
            if cleaned:
                tokens.append(cleaned)
        elif isinstance(raw_employment, list):
            for item in raw_employment:
                if isinstance(item, str):
                    cleaned = ElemanScraper._clean_str(item)
                    if cleaned:
                        tokens.append(cleaned)

        raw_joined = ", ".join(tokens)
        mapped_list: List[str] = []
        for token in tokens:
            tr_low = _tr_lower(token)
            ascii_low = token.lower()
            mapped = EMPLOYMENT_TYPE_MAP.get(tr_low) or EMPLOYMENT_TYPE_MAP.get(ascii_low)
            if not mapped:
                for key, val in EMPLOYMENT_TYPE_MAP.items():
                    if key in tr_low or key in ascii_low:
                        mapped = val
                        break
            if mapped and mapped not in mapped_list:
                mapped_list.append(mapped)

        if "Stajyer" in mapped_list:
            return "Stajyer", raw_joined
        if mapped_list:
            return mapped_list[0], raw_joined
        if tokens:
            return tokens[0], raw_joined
        if title and "staj" in _tr_lower(title):
            return "Stajyer", raw_joined
        return None, raw_joined

    @staticmethod
    def _matches_internship_filter(job: RawJobListing, raw_employment_type: str = "") -> bool:
        """`only_internships=True` açıkken ilan başlığı, çalışma türü veya açıklamasını kontrol eder."""
        title_tr = _tr_lower(job.title or "")
        title_en = (job.title or "").lower()
        has_explicit_student_title = bool(
            _TITLE_STUDENT_EXPLICIT_PATTERN.search(title_tr)
            or _TITLE_STUDENT_EXPLICIT_PATTERN.search(title_en)
        )
        if not has_explicit_student_title and (
            _EXPERIENCED_TITLE_BLOCKLIST.search(title_tr)
            or _EXPERIENCED_TITLE_BLOCKLIST.search(title_en)
        ):
            return False

        if has_explicit_student_title:
            return True

        haystack = " ".join(
            part
            for part in (
                job.title,
                job.job_type or "",
                raw_employment_type,
                job.full_description or "",
                job.short_summary or "",
            )
            if part
        )
        return bool(
            _INTERNSHIP_PATTERN.search(_tr_lower(haystack))
            or _INTERNSHIP_PATTERN.search(haystack.lower())
        )

    def _find_card_container(self, anchor: Tag) -> Tag:
        """İlan bağlantısını çevreleyen en yakın anlamlı kart kapsayıcısını bulur."""
        current: Optional[Tag] = anchor
        for _ in range(4):
            parent = current.parent if current else None
            if not isinstance(parent, Tag) or parent.name in ("body", "html", "[document]"):
                break
            # Kapsayıcı yalnızca tek veya birkaç ilan linki içeriyorsa karttır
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
        """Liste sayfasındaki bir ilan bağlantısı / kartından temel `RawJobListing` oluşturur."""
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
            anchor_attr_title = self._clean_str(anchor.get("title"))
            anchor_text = self._clean_text(anchor)
            if anchor_text and _tr_lower(anchor_text) not in _GENERIC_ANCHOR_TEXTS:
                title = anchor_text
            elif anchor_attr_title:
                title = anchor_attr_title

        if not title:
            return None

        company_name: Optional[str] = None
        for sel in (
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
        logo_img = card.select_one("img")
        if logo_img:
            candidate = (logo_img.get("src") or logo_img.get("data-src") or "").strip()
            if candidate and not candidate.startswith("data:"):
                resolved_logo = urljoin(self.base_url, candidate)
                if resolved_logo.startswith(("http://", "https://")):
                    logo_url = resolved_logo

        location_str: Optional[str] = None
        all_locations: List[str] = []
        for sel in ('[class*="location"]', '[class*="konum"]', '[class*="sehir"]', '[class*="city"]'):
            loc_text = self._clean_text(card.select_one(sel))
            if loc_text:
                location_str, all_locations = self._normalize_location_text(loc_text)
                if location_str:
                    break

        work_model = self._extract_work_model_from_soup(card)

        published_at: Optional[str] = None
        for sel in ('[class*="date"]', '[class*="tarih"]'):
            date_txt = self._clean_text(card.select_one(sel))
            if date_txt:
                published_at = self._normalize_date(date_txt) or date_txt
                break

        job_type = "Stajyer" if "staj" in _tr_lower(title) else None
        for sel in ('[class*="type"]', '[class*="tur"]', '[class*="badge"]'):
            badge_txt = self._clean_text(card.select_one(sel))
            if badge_txt:
                jt, _ = self._normalize_job_type(badge_txt, title=title)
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
        """Liste sayfasındaki tüm geçerli `/is-ilani/...-i<id>` bağlantılarını ayrıştırır."""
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
                # Önceki anchor başlık/şirket açısından zayıfsa daha zengin olanla güncelle
                existing = listings_by_url[job_url]
                if existing.company_name == "Bilinmiyor" and parsed.company_name != "Bilinmiyor":
                    listings_by_url[job_url] = parsed

        return [listings_by_url[u] for u in ordered_urls]

    def _parse_detail_with_meta(
        self,
        detail_html: str,
        base_job: RawJobListing,
    ) -> Tuple[RawJobListing, str]:
        """
        Detay sayfasındaki `JobPosting` JSON-LD ve HTML rozetlerinden ilanı zenginleştirir.
        Dönüş: `(zenginleştirilmiş_ilan, ham_employmentType)`.
        """
        soup = BeautifulSoup(detail_html, "html.parser")
        jsonld = self._extract_job_posting_jsonld(soup)

        title = self._clean_str(jsonld.get("title")) or base_job.title

        company_name = base_job.company_name
        company_logo_url = base_job.company_logo_url
        hiring_org = jsonld.get("hiringOrganization")
        if isinstance(hiring_org, dict):
            org_name = self._clean_str(hiring_org.get("name"))
            if org_name:
                company_name = org_name
            org_logo = hiring_org.get("logo")
            if isinstance(org_logo, str) and org_logo.strip():
                candidate_logo = org_logo.strip()
                if candidate_logo.startswith("/"):
                    candidate_logo = urljoin(self.base_url, candidate_logo)
                if candidate_logo.startswith(("http://", "https://")):
                    company_logo_url = candidate_logo
        elif isinstance(hiring_org, str):
            org_name = self._clean_str(hiring_org)
            if org_name:
                company_name = org_name

        published_at = base_job.published_at
        if isinstance(jsonld.get("datePosted"), str):
            norm_pub = self._normalize_date(jsonld["datePosted"])
            if norm_pub:
                published_at = norm_pub

        application_deadline = base_job.application_deadline
        if isinstance(jsonld.get("validThrough"), str):
            norm_deadline = self._normalize_date(jsonld["validThrough"])
            if norm_deadline:
                application_deadline = norm_deadline

        job_type, raw_employment_type = self._normalize_job_type(
            jsonld.get("employmentType"),
            title=title,
        )
        if not job_type:
            job_type = base_job.job_type

        location_str, all_locations = self._extract_locations_from_jsonld(jsonld.get("jobLocation"))
        if not location_str:
            location_str = base_job.location
        if not all_locations:
            all_locations = list(base_job.all_locations)

        work_model = self._extract_work_model_from_soup(soup, jsonld=jsonld) or base_job.work_model

        full_description = self._clean_description_html(jsonld.get("description"))
        if not full_description:
            for sel in (
                '[itemprop="description"]',
                ".ilan-aciklama",
                ".job-description",
                "#job-description",
                ".description",
            ):
                desc_el = soup.select_one(sel)
                if desc_el:
                    full_description = self._clean_description_html(str(desc_el))
                    if full_description:
                        break

        short_summary = self._make_short_summary(full_description, max_length=220) or base_job.short_summary

        try:
            payload = base_job.model_dump()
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
            validated = RawJobListing.model_validate(payload)
            return validated, raw_employment_type
        except ValidationError as e:
            logger.debug(
                f"[{self.platform_name}] Detay doğrulama hatası ({base_job.job_url}): {e}"
            )
            return base_job, raw_employment_type

    def _parse_detail_page(self, detail_html: str, base_job: RawJobListing) -> RawJobListing:
        """Detay sayfasından `RawJobListing` alanlarını tamamlar."""
        job, _ = self._parse_detail_with_meta(detail_html, base_job)
        return job

    def scrape(self) -> List[RawJobListing]:
        """Eleman.net staj ilanlarını sayfa sayfa tarar ve liste olarak döndürür."""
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
                    if detail_html:
                        updated_job, raw_emp = self._parse_detail_with_meta(detail_html, job)
                    else:
                        updated_job, raw_emp = job, ""

                    if not self.only_internships or self._matches_internship_filter(updated_job, raw_emp):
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
                    job for job in all_listings if self._matches_internship_filter(job)
                ]
        finally:
            self.close()

        logger.success(
            f"[{self.platform_name}] Tarama bitti! Toplam {len(all_listings)} benzersiz ilan toplandı."
        )
        return all_listings
