import html
import json
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup, Tag
from loguru import logger
from pydantic import ValidationError

from src.models.job import RawJobListing
from src.scrapers.base_scraper import BaseScraper

WORK_MODEL_MAP: Dict[str, str] = {
    "uzaktan": "Uzaktan",
    "uzaktan çalışma": "Uzaktan",
    "remote": "Uzaktan",
    "telecommute": "Uzaktan",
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

_LINKEDIN_JOB_ID_RE = re.compile(r"/jobs/view/(?:[^/?#]*-)?(\d+)(?:/|$)", re.IGNORECASE)

_EXPLICIT_INTERN_OVERRIDE_PATTERN = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|\btrainee\b|öğrenci|ogrenci|yeni\s+mezun)",
    re.IGNORECASE,
)

_ONLY_INTERNSHIP_PATTERN = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|\btrainee\b|öğrenci|ogrenci)",
    re.IGNORECASE,
)

_STUDENT_ROLE_SIGNAL_PATTERN = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|\btrainee\b|\bstudent\b|öğrenci|ogrenci|"
    r"yeni\s+mezun|genç\s+yetenek|genc\s+yetenek|\baday\b|\bjunior\b|"
    r"(?<![a-zçğıöşü])jr\.?(?![a-zçğıöşü])|uzman\s+yardımcısı|uzman\s+yardimcisi|"
    r"yetiştirilmek\s+üzere|yetistirilmek\s+uzere|part[\s-]*time|yarı\s+zamanlı|yari\s+zamanli)",
    re.IGNORECASE,
)

_EXPERIENCED_TITLE_BLOCKLIST = re.compile(
    r"(?:(?<![a-zçğıöşü])(?:senior|sr\.?|kıdemli|kidemli|lead|principal|staff|"
    r"architect|director|direktör|direktor|manager|müdür(?:ü)?|mudur(?:u)?|"
    r"usta(?:sı|ba[sş]ı)?|kalfa(?:sı)?|şoför|sofor|kurye)(?![a-zçğıöşü])|"
    r"\bhead\s+of\b|\bteam\s+lead\b)",
    re.IGNORECASE,
)

_TRAILING_COUNTRY_RE = re.compile(
    r"(?:\s*[,/\-–]\s*|\s+)(?:türkiye|turkiye|turkey)\s*$",
    re.IGNORECASE,
)

_WORK_MODEL_TEXT_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<![a-zçğıöşü])(?:hibrit|hybrid)(?![a-zçğıöşü])", re.IGNORECASE), "Hibrit"),
    (
        re.compile(
            r"(?<![a-zçğıöşü])(?:uzaktan|remote|telecommute|evden\s+çalışma|evden\s+calisma)(?![a-zçğıöşü])",
            re.IGNORECASE,
        ),
        "Uzaktan",
    ),
    (
        re.compile(
            r"(?<![a-zçğıöşü])(?:on[\s-]*site|ofiste|ofisten|iş\s*yerinde|is\s*yerinde|yerinde)(?![a-zçğıöşü])",
            re.IGNORECASE,
        ),
        "Ofiste",
    ),
)


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') Unicode birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


class LinkedInScraper(BaseScraper):
    """
    LinkedIn genel (giriş gerektirmeyen) SSR iş arama sayfalarından Türkiye'deki
    staj ve genç yetenek ilanlarını toplayan scraper.

    Not: `/jobs-guest/jobs/api/seeMoreJobPostings/search` ucu HTTP 429 döndürdüğü
    için kullanılmaz; doğrudan `/jobs/search?keywords=...&location=T%C3%BCrkiye`
    SSR sayfaları ve opsiyonel `/jobs/view/...` detay sayfaları ayrıştırılır.
    """

    DEFAULT_KEYWORDS: Tuple[str, ...] = ("stajyer", "intern")
    SEARCH_LOCATION_PARAM = "T%C3%BCrkiye"

    def __init__(
        self,
        max_pages: Optional[int] = 2,
        only_internships: bool = False,
        fetch_details: bool = True,
        request_delay: float = 0.8,
        known_urls: Optional[Set[str]] = None,
        keywords: Optional[Sequence[str]] = None,
    ):
        super().__init__(platform_name="LinkedIn", base_url="https://www.linkedin.com")
        self.max_pages = max_pages
        self.only_internships = only_internships
        self.fetch_details = fetch_details
        self.request_delay = request_delay
        self.known_urls = known_urls
        self.keywords: Tuple[str, ...] = (
            tuple(kw.strip() for kw in keywords if kw and kw.strip())
            if keywords is not None
            else self.DEFAULT_KEYWORDS
        )
        self.last_scrape_completed: bool = False
        self._detail_rate_limited: bool = False
        self.headers.update(
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": "https://www.linkedin.com/jobs/",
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

    @classmethod
    def _search_url(cls, keyword: str) -> str:
        """Verilen anahtar kelime için LinkedIn SSR arama URL'sini üretir."""
        encoded_kw = quote(keyword.strip(), safe="")
        return (
            f"https://www.linkedin.com/jobs/search"
            f"?keywords={encoded_kw}&location={cls.SEARCH_LOCATION_PARAM}"
        )

    @staticmethod
    def _extract_job_id(url: str) -> Optional[str]:
        """LinkedIn `/jobs/view/...` URL'sinden sayısal ilan kimliğini çıkarır."""
        match = _LINKEDIN_JOB_ID_RE.search(url or "")
        return match.group(1) if match else None

    @staticmethod
    def _clean_job_url(raw_href: str, base_url: str = "https://www.linkedin.com") -> Optional[str]:
        """
        İlan bağlantısını mutlak, takip parametrelerinden (`?refId=...`) ve fragment'tan
        arındırılmış kanonik LinkedIn `/jobs/view/...` URL'sine çevirir.
        """
        href = (raw_href or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            return None

        full = urljoin(base_url, href)
        parts = urlsplit(full)
        if parts.scheme not in ("http", "https"):
            return None

        host = parts.netloc.lower()
        if not (host == "linkedin.com" or host.endswith(".linkedin.com")):
            return None

        path = parts.path or ""
        if "/jobs/view/" not in path.lower():
            return None

        return urlunsplit((parts.scheme, parts.netloc, path.rstrip("/"), "", ""))

    @staticmethod
    def _clean_logo_url(raw_url: Any, base_url: str = "https://www.linkedin.com") -> Optional[str]:
        """Logo URL'sini doğrular; `data:` URI ve geçersiz adresleri eler."""
        if isinstance(raw_url, dict):
            raw_url = raw_url.get("url") or raw_url.get("contentUrl")
        if not isinstance(raw_url, str):
            return None
        candidate = html.unescape(raw_url).strip()
        if not candidate or candidate.lower().startswith("data:"):
            return None
        if candidate.startswith("//"):
            candidate = f"https:{candidate}"
        elif candidate.startswith("/"):
            candidate = urljoin(base_url, candidate)
        parts = urlsplit(candidate)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            return None
        return candidate

    @staticmethod
    def _normalize_date(raw_value: Optional[str]) -> Optional[str]:
        """ISO (YYYY-MM-DD...) veya Türkçe tarih metnini DD.MM.YYYY biçimine çevirir."""
        cleaned = LinkedInScraper._clean_str(raw_value)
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
        """Sayfadaki schema.org JobPosting JSON-LD verisini okur (`dict`, `list` ve `@graph`)."""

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
    def _strip_trailing_country(raw_text: str) -> str:
        """Metnin sonundaki `, Türkiye`, ` / Türkiye`, `, Turkey` eklerini temizler."""
        cleaned = " ".join(raw_text.split()).strip(" -–,/")
        prev = None
        while prev != cleaned:
            prev = cleaned
            cleaned = _TRAILING_COUNTRY_RE.sub("", cleaned).strip(" -–,/")
        return cleaned

    @staticmethod
    def _normalize_city_part(raw_text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Tek bir şehir/bölge metnini `(görünen_ad, temel_şehir)` çiftine çevirir.
        İstanbul Asya/Anadolu -> `İstanbul (Anadolu)`, İstanbul Avrupa/Avr. -> `İstanbul (Avrupa)`.
        Asla çıplak `"Asya"` üretmez.
        """
        cleaned = LinkedInScraper._strip_trailing_country(raw_text)
        if not cleaned:
            return None, None

        lowered = _tr_lower(cleaned)
        if "tüm türkiye" in lowered or lowered in ("türkiye", "turkiye", "turkey", "türkiye geneli"):
            return "Tüm Türkiye", None

        has_istanbul = "istanbul" in lowered
        has_anadolu = any(tok in lowered for tok in ("anadolu", "asya", "asian side"))
        has_avrupa = any(tok in lowered for tok in ("avrupa", "avr", "european side"))

        if has_istanbul and has_anadolu:
            return "İstanbul (Anadolu)", "İstanbul"
        if has_istanbul and has_avrupa:
            return "İstanbul (Avrupa)", "İstanbul"
        if lowered in ("asya", "asya yakası", "anadolu", "anadolu yakası", "asian side"):
            return "İstanbul (Anadolu)", "İstanbul"
        if lowered in ("avrupa", "avr", "avr.", "avrupa yakası", "european side"):
            return "İstanbul (Avrupa)", "İstanbul"
        if "greater istanbul" in lowered or lowered == "istanbul":
            return "İstanbul", "İstanbul"

        base_city = re.sub(r"\([^)]*\)", "", cleaned).strip(" -–,/")
        if _tr_lower(base_city) == "istanbul":
            base_city = "İstanbul"
        return cleaned, (base_city or cleaned)

    @staticmethod
    def _format_locations(
        display_parts: List[str],
        cities: List[str],
        is_nationwide: bool = False,
    ) -> Tuple[Optional[str], List[str]]:
        """Görünen lokasyon metni ile temiz şehir listesini birleştirir."""
        if is_nationwide and not display_parts:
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
        """JSON-LD `jobLocation` (tek `dict` veya `list`) alanından temiz lokasyon üretir."""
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
                region = LinkedInScraper._clean_str(addr.get("addressRegion"))
                locality = LinkedInScraper._clean_str(addr.get("addressLocality"))

                candidate: Optional[str] = None
                if region and locality:
                    reg_low = _tr_lower(region)
                    loc_low = _tr_lower(locality)
                    if "istanbul" in reg_low and any(
                        tok in loc_low for tok in ("anadolu", "asya", "asian side")
                    ):
                        candidate = "İstanbul (Anadolu)"
                    elif "istanbul" in reg_low and any(
                        tok in loc_low for tok in ("avrupa", "avr", "european side")
                    ):
                        candidate = "İstanbul (Avrupa)"
                    elif "istanbul" in loc_low and any(
                        tok in loc_low for tok in ("anadolu", "asya", "avrupa", "avr")
                    ):
                        candidate = locality
                    elif reg_low in ("türkiye", "turkiye", "turkey"):
                        candidate = locality
                    elif loc_low in ("türkiye", "turkiye", "turkey"):
                        candidate = region
                    elif "istanbul" in reg_low:
                        candidate = "İstanbul"
                    else:
                        candidate = locality
                else:
                    candidate = locality or region

                if not candidate:
                    continue

                cleaned_candidate = LinkedInScraper._strip_trailing_country(candidate)
                if not cleaned_candidate:
                    is_nationwide = True
                    continue

                pieces = re.split(r"[,;/]+", cleaned_candidate)
                # "İstanbul, Asya" gibi virgüllü tekil adreslerde parçaları birleştirerek değerlendir
                if len(pieces) >= 2 and "istanbul" in _tr_lower(pieces[0]):
                    second_low = _tr_lower(pieces[1].strip())
                    if any(tok in second_low for tok in ("anadolu", "asya", "avrupa", "avr")):
                        pieces = [f"{pieces[0].strip()} {pieces[1].strip()}"] + pieces[2:]

                for piece in pieces:
                    display_name, base_city = LinkedInScraper._normalize_city_part(piece)
                    if display_name == "Tüm Türkiye":
                        is_nationwide = True
                        continue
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

        return LinkedInScraper._format_locations(display_parts, cities, is_nationwide)

    @staticmethod
    def _normalize_location_text(raw_text: Optional[str]) -> Tuple[Optional[str], List[str]]:
        """Liste kartındaki düz lokasyon metnini (örn. `İstanbul Asya, Türkiye`) ayrıştırır."""
        cleaned = LinkedInScraper._clean_str(raw_text)
        if not cleaned:
            return None, []

        cleaned = LinkedInScraper._strip_trailing_country(cleaned)
        if not cleaned:
            return "Tüm Türkiye", []

        lowered_full = _tr_lower(cleaned)
        if lowered_full in ("türkiye", "turkiye", "turkey", "tüm türkiye", "türkiye geneli"):
            return "Tüm Türkiye", []

        # "İstanbul, Asya" gibi virgülle ayrılmış yaka ifadelerini önce birleştir
        if re.search(r"istanbul\s*,\s*(?:asya|anadolu|avrupa|avr\.?)", lowered_full):
            cleaned = re.sub(
                r"(istanbul|İstanbul)\s*,\s*(asya|anadolu|avrupa|avr\.?)",
                r"\1 \2",
                cleaned,
                flags=re.IGNORECASE,
            )

        display_parts: List[str] = []
        seen_display: Set[str] = set()
        cities: List[str] = []
        seen_cities: Set[str] = set()
        is_nationwide = False

        for part in re.split(r"[,;/]+", cleaned):
            display_name, base_city = LinkedInScraper._normalize_city_part(part)
            if display_name == "Tüm Türkiye":
                is_nationwide = True
                continue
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

        return LinkedInScraper._format_locations(display_parts, cities, is_nationwide)

    @staticmethod
    def _detect_work_model_from_text(text: Optional[str]) -> Optional[str]:
        """Açıklama veya lokasyon metninden `Hibrit` / `Uzaktan` / `Ofiste` tespiti yapar."""
        if not text:
            return None
        lowered_tr = _tr_lower(text)
        lowered_en = text.lower()
        found: List[str] = []
        for pattern, label in _WORK_MODEL_TEXT_PATTERNS:
            if pattern.search(lowered_tr) or pattern.search(lowered_en):
                if label not in found:
                    found.append(label)
        if not found:
            return None
        return found[0]

    @staticmethod
    def _normalize_job_type(raw_employment: Any, title: Optional[str] = None) -> Tuple[Optional[str], str]:
        """
        JSON-LD `employmentType` (str veya list) değerini standart `job_type` değerine çevirir.
        Dönüş: `(standart_job_type, ham_employment_metni)`
        """
        tokens: List[str] = []
        if isinstance(raw_employment, str):
            cleaned = LinkedInScraper._clean_str(raw_employment)
            if cleaned:
                tokens.append(cleaned)
        elif isinstance(raw_employment, list):
            for item in raw_employment:
                if isinstance(item, str):
                    cleaned = LinkedInScraper._clean_str(item)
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
        if title:
            title_tr = _tr_lower(title)
            title_en = title.lower()
            if "staj" in title_tr or re.search(r"\bintern(?:ship|s)?\b", title_en):
                return "Stajyer", raw_joined
        if mapped_list:
            return mapped_list[0], raw_joined
        if tokens:
            return tokens[0], raw_joined
        return None, raw_joined

    @staticmethod
    def _is_relevant_listing(
        title: str,
        raw_employment_type: str = "",
        only_internships: bool = False,
    ) -> bool:
        """
        Öğrenci / stajyer / yeni mezun uygunluk filtresi.
        - Kıdemli/yönetici/usta spam başlıkları açık staj/intern/trainee/öğrenci/yeni mezun
          sinyali yoksa reddeder.
        - Başlıkta öğrenci/staj/yeni mezun sinyali veya `employmentType == INTERN` ister.
        - `only_internships=True` ise yalnızca `staj`/`intern`/`trainee`/`öğrenci` veya `INTERN`
          ilanlarını kabul eder.
        """
        title_tr = _tr_lower(title or "")
        title_en = (title or "").lower()
        emp_low = (raw_employment_type or "").lower()
        is_intern_employment = bool(re.search(r"\bintern(?:ship)?\b", emp_low))

        has_explicit_intern = bool(
            _EXPLICIT_INTERN_OVERRIDE_PATTERN.search(title_tr)
            or _EXPLICIT_INTERN_OVERRIDE_PATTERN.search(title_en)
        )

        if not has_explicit_intern and (
            _EXPERIENCED_TITLE_BLOCKLIST.search(title_tr)
            or _EXPERIENCED_TITLE_BLOCKLIST.search(title_en)
        ):
            return False

        if only_internships:
            if is_intern_employment:
                return True
            return bool(
                _ONLY_INTERNSHIP_PATTERN.search(title_tr)
                or _ONLY_INTERNSHIP_PATTERN.search(title_en)
            )

        if is_intern_employment:
            return True

        return bool(
            _STUDENT_ROLE_SIGNAL_PATTERN.search(title_tr)
            or _STUDENT_ROLE_SIGNAL_PATTERN.search(title_en)
        )

    def _fetch_detail_page(self, url: str) -> Optional[str]:
        """
        Detay sayfasını çeker ve HTTP 429 hız sınırını tespit eder.
        429 alındığında `_detail_rate_limited = True` işaretlenir ve program çökmez.
        """
        logger.info(f"[{self.platform_name}] Detay sayfasına bağlanılıyor: {url}")
        try:
            client = self._get_client()
            response = client.get(url)
            if response.status_code == 429:
                self._detail_rate_limited = True
                logger.warning(
                    f"[{self.platform_name}] HTTP 429 (rate limit) alındı: {url}. "
                    "Kalan ilanlar için detay çekimi durduruldu; liste kartı verisi kullanılacak."
                )
                return None
            response.raise_for_status()
            logger.success(
                f"[{self.platform_name}] Detay sayfası başarıyla indirildi ({response.status_code})"
            )
            return response.text
        except httpx.HTTPStatusError as e:
            if e.response is not None and e.response.status_code == 429:
                self._detail_rate_limited = True
                logger.warning(
                    f"[{self.platform_name}] HTTP 429 (rate limit) alındı: {url}. "
                    "Kalan ilanlar için detay çekimi durduruldu; liste kartı verisi kullanılacak."
                )
            else:
                code = e.response.status_code if e.response is not None else "?"
                logger.error(f"[{self.platform_name}] Detay HTTP Hatası ({code}): {url}")
        except httpx.RequestError as e:
            logger.error(f"[{self.platform_name}] Detay Bağlantı Hatası: {url} -> {e}")
        except Exception as e:
            logger.error(f"[{self.platform_name}] Detay Beklenmeyen Hata: {e}")

        return None

    def _parse_card(self, card: Tag) -> Optional[RawJobListing]:
        """Tek bir `.base-card` HTML elemanından temel `RawJobListing` üretir."""
        link_el = card.select_one("a.base-card__full-link")
        if not link_el:
            return None

        job_url = self._clean_job_url(link_el.get("href", ""), self.base_url)
        if not job_url:
            return None

        title = self._clean_text(card.select_one(".base-search-card__title"))
        if not title:
            return None

        company_name = self._clean_text(card.select_one(".base-search-card__subtitle")) or "Bilinmiyor"

        raw_location = self._clean_text(card.select_one(".job-search-card__location"))
        location_str, all_locations = self._normalize_location_text(raw_location)

        published_at: Optional[str] = None
        time_el = card.select_one("time[datetime]") or card.select_one("time")
        if time_el:
            raw_date = time_el.get("datetime") or self._clean_text(time_el)
            published_at = self._normalize_date(raw_date)

        logo_url: Optional[str] = None
        for img in card.select("img"):
            candidate = self._clean_logo_url(
                img.get("data-delayed-url"), self.base_url
            ) or self._clean_logo_url(img.get("src"), self.base_url)
            if candidate:
                logo_url = candidate
                break

        work_model = self._detect_work_model_from_text(raw_location)
        job_type, _ = self._normalize_job_type(None, title=title)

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

    def _parse_listing_page(self, html_content: str) -> List[RawJobListing]:
        """SSR arama sayfasındaki `.base-card` kartlarını ayrıştırır."""
        soup = BeautifulSoup(html_content, "html.parser")
        results: List[RawJobListing] = []
        for card in soup.select(".base-card"):
            parsed = self._parse_card(card)
            if parsed is not None:
                results.append(parsed)
        return results

    def _parse_detail_with_meta(
        self,
        detail_html: str,
        base_job: RawJobListing,
    ) -> Tuple[RawJobListing, str]:
        """
        Detay sayfasındaki JSON-LD `JobPosting` ve `.show-more-less-html__markup`
        alanlarından ilanı zenginleştirir.
        Dönüş: `(zenginleştirilmiş_ilan, ham_employment_type)`.
        """
        soup = BeautifulSoup(detail_html, "html.parser")
        jsonld = self._extract_job_posting_jsonld(soup)

        title = self._clean_str(jsonld.get("title")) or base_job.title

        company_name = base_job.company_name
        company_logo_url = base_job.company_logo_url

        top_image = self._clean_logo_url(jsonld.get("image"), self.base_url)
        if top_image:
            company_logo_url = top_image

        hiring_org = jsonld.get("hiringOrganization")
        if isinstance(hiring_org, dict):
            org_name = self._clean_str(hiring_org.get("name"))
            if org_name:
                company_name = org_name
            org_logo = self._clean_logo_url(hiring_org.get("logo"), self.base_url)
            if org_logo and not top_image:
                company_logo_url = org_logo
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

        source_department = base_job.source_department
        raw_industry = jsonld.get("industry")
        if isinstance(raw_industry, str):
            cleaned_industry = self._clean_str(raw_industry)
            if cleaned_industry:
                source_department = cleaned_industry
        elif isinstance(raw_industry, list):
            parts = [
                cleaned
                for item in raw_industry
                if isinstance(item, str) and (cleaned := self._clean_str(item))
            ]
            if parts:
                source_department = ", ".join(parts)

        location_str, all_locations = self._extract_locations_from_jsonld(
            jsonld.get("jobLocation")
        )
        if not location_str:
            location_str = base_job.location
        if not all_locations:
            all_locations = list(base_job.all_locations)

        full_description = self._clean_description_html(jsonld.get("description"))
        if not full_description:
            markup_el = soup.select_one(".show-more-less-html__markup")
            if markup_el:
                full_description = self._clean_description_html(str(markup_el))

        short_summary = (
            self._make_short_summary(full_description, max_length=220)
            or base_job.short_summary
        )

        work_model: Optional[str] = None
        job_loc_type = jsonld.get("jobLocationType")
        if isinstance(job_loc_type, str) and "telecommute" in job_loc_type.lower():
            work_model = "Uzaktan"
        if not work_model:
            work_model = (
                base_job.work_model
                or self._detect_work_model_from_text(location_str)
                or self._detect_work_model_from_text(full_description)
            )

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
                    "source_department": source_department,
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

    def _build_known_keys(self) -> Tuple[Set[str], Set[str]]:
        """`known_urls` içindeki URL ve LinkedIn job ID anahtarlarını normalize eder."""
        known_canonical: Set[str] = set()
        known_ids: Set[str] = set()
        if not self.known_urls:
            return known_canonical, known_ids
        for raw_url in self.known_urls:
            if not raw_url:
                continue
            known_canonical.add(raw_url.rstrip("/"))
            cleaned = self._clean_job_url(raw_url, self.base_url)
            if cleaned:
                known_canonical.add(cleaned)
                jid = self._extract_job_id(cleaned)
                if jid:
                    known_ids.add(jid)
        return known_canonical, known_ids

    def scrape(self) -> List[RawJobListing]:
        """LinkedIn SSR arama sayfalarını tarar, detayları zenginleştirir ve filtreler."""
        all_listings: List[RawJobListing] = []
        seen_urls: Set[str] = set()
        seen_ids: Set[str] = set()
        had_listing_error = False
        total_raw_cards = 0

        self.last_scrape_completed = False
        self._detail_rate_limited = False

        active_keywords = (
            self.keywords if self.max_pages is None else self.keywords[: max(0, self.max_pages)]
        )

        try:
            if not active_keywords:
                logger.warning(f"[{self.platform_name}] Taranacak anahtar kelime bulunamadı.")
                return []

            for idx, keyword in enumerate(active_keywords, start=1):
                url = self._search_url(keyword)
                logger.info(
                    f"[{self.platform_name}] Arama {idx}/{len(active_keywords)} "
                    f"('{keyword}') taranıyor..."
                )
                page_html = self.fetch_page(url)
                if not page_html:
                    had_listing_error = True
                    logger.warning(
                        f"[{self.platform_name}] '{keyword}' araması indirilemedi; tarama kısmi kaldı."
                    )
                    continue

                page_cards = self._parse_listing_page(page_html)
                total_raw_cards += len(page_cards)
                if not page_cards:
                    logger.warning(
                        f"[{self.platform_name}] '{keyword}' sayfasında 0 ilan kartı ayrıştırıldı."
                    )

                added = 0
                for job in page_cards:
                    url_key = str(job.job_url).rstrip("/")
                    job_id = self._extract_job_id(url_key)
                    if url_key in seen_urls or (job_id and job_id in seen_ids):
                        continue
                    seen_urls.add(url_key)
                    if job_id:
                        seen_ids.add(job_id)
                    all_listings.append(job)
                    added += 1

                logger.info(
                    f"[{self.platform_name}] '{keyword}' tamamlandı: "
                    f"{added} yeni benzersiz kart (toplam: {len(all_listings)})."
                )

                if idx < len(active_keywords) and self.request_delay > 0:
                    time.sleep(self.request_delay)

            self.last_scrape_completed = (not had_listing_error) and total_raw_cards > 0

            known_canonical, known_ids = self._build_known_keys()
            if known_canonical or known_ids:
                new_listings: List[RawJobListing] = []
                for job in all_listings:
                    url_key = str(job.job_url).rstrip("/")
                    job_id = self._extract_job_id(url_key)
                    if url_key in known_canonical or (job_id and job_id in known_ids):
                        continue
                    new_listings.append(job)
                skipped = len(all_listings) - len(new_listings)
                logger.info(
                    f"[{self.platform_name}] Kayıtlı ilan filtresi: {len(new_listings)} yeni ilan "
                    f"({skipped} bilinen ilan atlandı)."
                )
                all_listings = new_listings

            results: List[RawJobListing] = []
            if self.fetch_details and all_listings:
                logger.info(
                    f"[{self.platform_name}] {len(all_listings)} ilanın detay sayfaları okunuyor..."
                )
                made_previous_request = False
                for job in all_listings:
                    title_tr = _tr_lower(job.title or "")
                    title_en = (job.title or "").lower()
                    has_explicit_intern = bool(
                        _EXPLICIT_INTERN_OVERRIDE_PATTERN.search(title_tr)
                        or _EXPLICIT_INTERN_OVERRIDE_PATTERN.search(title_en)
                    )
                    if not has_explicit_intern and (
                        _EXPERIENCED_TITLE_BLOCKLIST.search(title_tr)
                        or _EXPERIENCED_TITLE_BLOCKLIST.search(title_en)
                    ):
                        continue

                    raw_emp = ""
                    if not self._detail_rate_limited:
                        if made_previous_request and self.request_delay > 0:
                            time.sleep(self.request_delay)
                        detail_html = self._fetch_detail_page(str(job.job_url))
                        made_previous_request = True
                        if detail_html:
                            job, raw_emp = self._parse_detail_with_meta(detail_html, job)

                    if self._is_relevant_listing(
                        job.title,
                        raw_employment_type=raw_emp,
                        only_internships=self.only_internships,
                    ):
                        results.append(job)
            else:
                results = [
                    job
                    for job in all_listings
                    if self._is_relevant_listing(
                        job.title,
                        raw_employment_type="",
                        only_internships=self.only_internships,
                    )
                ]

            all_listings = results
        finally:
            self.close()

        logger.success(
            f"[{self.platform_name}] Tarama bitti! Toplam {len(all_listings)} uygun ilan toplandı."
        )
        return all_listings
