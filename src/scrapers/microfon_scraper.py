import html
import json
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from loguru import logger
from pydantic import ValidationError

from src.models.job import RawJobListing
from src.scrapers.base_scraper import BaseScraper

WORK_MODEL_MAP: Dict[str, str] = {
    "online": "Uzaktan",
    "uzaktan": "Uzaktan",
    "uzaktan çalışma": "Uzaktan",
    "remote": "Uzaktan",
    "çevrimiçi": "Uzaktan",
    "cevrimici": "Uzaktan",
    "yüzyüze": "Ofiste",
    "yüz yüze": "Ofiste",
    "yuzyuze": "Ofiste",
    "yuz yuze": "Ofiste",
    "ofiste": "Ofiste",
    "ofisten": "Ofiste",
    "yerinde": "Ofiste",
    "on-site": "Ofiste",
    "onsite": "Ofiste",
    "in-office": "Ofiste",
    "hibrit": "Hibrit",
    "hybrid": "Hibrit",
    "karma": "Hibrit",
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

_TR_SLUG_TABLE = str.maketrans(
    {
        "ç": "c",
        "Ç": "c",
        "ğ": "g",
        "Ğ": "g",
        "ı": "i",
        "I": "i",
        "İ": "i",
        "ö": "o",
        "Ö": "o",
        "ş": "s",
        "Ş": "s",
        "ü": "u",
        "Ü": "u",
    }
)

_PROGRAM_URL_ID_RE = re.compile(r"^/program/.*-(\d+)/?$", re.IGNORECASE)
_INTERNSHIP_FILTER_RE = re.compile(r"(?:staj|\bintern(?:ship|s)?\b|\btrainee\b)", re.IGNORECASE)
_JOB_TYPE_INTERN_RE = re.compile(r"(?:staj|\bintern(?:ship|s)?\b)", re.IGNORECASE)
_TITLE_STUDENT_EXPLICIT_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|student|öğrenci|yeni\s+mezun|trainee|\baday\b|genç\s+yetenek)",
    re.IGNORECASE,
)
_EXPERIENCED_TITLE_BLOCKLIST = re.compile(
    r"(?:(?<![a-zçğıöşü])(?:senior|kıdemli|lead|director|müdür(?:ü)?|usta(?:sı|ba[sş]ı)?|kalfa(?:sı)?|şoför|kurye)(?![a-zçğıöşü]))",
    re.IGNORECASE,
)
_NOISE_TITLE_RE = re.compile(
    r"(?:indirim\s+kodu|indirim\s+kuponu|kupon\s+kodu|öğrenci\s+indirimi|hediye\s+çeki|"
    r"makale\s+yarışması|öykü\s+yarışması|kompozisyon\s+yarışması|şiir\s+yarışması|"
    r"deneme\s+yarışması|fotoğraf\s+yarışması|hukuk\s+ödülü)",
    re.IGNORECASE,
)
_CAREER_KEEP_SIGNAL_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|trainee|akademi|academy|fellowship|yetenek|"
    r"liderlik|leadership|eğitim|program|uzman\s+yardımcısı|kariyer|career|bootcamp)",
    re.IGNORECASE,
)
_IGNORED_CITY_TOKENS: Set[str] = {"asya", "avrupa", "avr", "avr."}
_ISTANBUL_SEP_SIDE_RE = re.compile(
    r"(istanbul)\s*[,/\-–]+\s*(asya|anadolu|avrupa|avr\.?)",
    re.IGNORECASE,
)


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') Unicode birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def _slugify_tr(text: str) -> str:
    """Başlık metnini Türkçe karakterlerden arındırılmış URL slug'ına çevirir."""
    transliterated = text.translate(_TR_SLUG_TABLE).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", transliterated).strip("-")
    return slug or "program"


class MicrofonScraper(BaseScraper):
    """
    Microfon (`/program`) üzerindeki kariyer, akademi, genç yetenek ve staj
    programlarını toplayan scraper.

    Not: `/opportunity` sayfası öğrenci indirim kuponları içerdiği için taranmaz.
    Liste ve detay verileri Next.js `<script id="__NEXT_DATA__">` JSON yükünden
    ayrıştırılır.
    """

    LISTING_PATH = "/program"

    def __init__(
        self,
        max_pages: Optional[int] = 2,
        only_internships: bool = False,
        fetch_details: bool = True,
        request_delay: float = 0.5,
        known_urls: Optional[Set[str]] = None,
        include_closed: bool = False,
    ):
        super().__init__(platform_name="Microfon", base_url="https://microfon.co")
        self.start_url = urljoin(self.base_url, self.LISTING_PATH)
        self.max_pages = max_pages
        self.only_internships = only_internships
        self.fetch_details = fetch_details
        self.request_delay = request_delay
        self.known_urls = known_urls
        self.include_closed = include_closed
        self.last_scrape_completed: bool = False
        self.headers.update(
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": self.start_url,
            }
        )

    @staticmethod
    def _clean_str(value: Any) -> Optional[str]:
        """Metin içindeki HTML karakter kodlarını ve fazla boşlukları temizler."""
        if not value or not isinstance(value, str):
            return None
        unescaped = html.unescape(value)
        cleaned = " ".join(unescaped.split()).strip()
        return cleaned or None

    @staticmethod
    def _clean_description_html(raw_desc: Any) -> Optional[str]:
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
    def _normalize_date(raw_value: Any) -> Optional[str]:
        """ISO (YYYY-MM-DD...) veya Türkçe tarih metnini DD.MM.YYYY biçimine çevirir."""
        cleaned = MicrofonScraper._clean_str(raw_value)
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
    def _page_url(base_start_url: str, page_num: int) -> str:
        """Sayfa numarasına karşılık gelen Microfon liste URL'sini üretir."""
        if page_num <= 1:
            return base_start_url
        parts = urlsplit(base_start_url)
        query_items = [(k, v) for k, v in parse_qsl(parts.query) if k != "page"]
        query_items.append(("page", str(page_num)))
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_items), ""))

    @staticmethod
    def _validate_http_url(raw_url: Any, base_url: str = "https://microfon.co") -> Optional[str]:
        """Verilen URL'yi mutlak http(s) URL olarak doğrular."""
        cleaned = MicrofonScraper._clean_str(raw_url)
        if not cleaned or cleaned.startswith(("data:", "javascript:", "mailto:", "tel:")):
            return None
        if cleaned.startswith("//"):
            resolved = f"https:{cleaned}"
        elif cleaned.startswith("/"):
            resolved = urljoin(base_url, cleaned)
        elif cleaned.startswith(("http://", "https://")):
            resolved = cleaned
        else:
            return None
        parts = urlsplit(resolved)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            return None
        return resolved

    @staticmethod
    def _extract_next_data(soup: BeautifulSoup) -> Optional[Dict[str, Any]]:
        """Sayfadaki `<script id="__NEXT_DATA__">` JSON nesnesini döndürür."""
        script = soup.find("script", id="__NEXT_DATA__")
        if not script:
            return None
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _extract_anchor_url_map(soup: BeautifulSoup, base_url: str) -> Dict[str, str]:
        """
        Liste sayfasındaki `<a href="/program/...-{id}">` bağlantılarını tarayarak
        `formIdentityNumber -> kanonik URL` sözlüğünü üretir.
        """
        url_map: Dict[str, str] = {}
        for anchor in soup.select("a[href]"):
            raw_href = (anchor.get("href") or "").strip()
            if not raw_href:
                continue
            full = urljoin(base_url, raw_href)
            parts = urlsplit(full)
            if parts.scheme not in ("http", "https"):
                continue
            if "microfon.co" not in parts.netloc.lower():
                continue
            match = _PROGRAM_URL_ID_RE.match(parts.path or "")
            if not match:
                continue
            identity_number = match.group(1)
            if identity_number not in url_map:
                clean_path = (parts.path or "").rstrip("/")
                url_map[identity_number] = urlunsplit(
                    (parts.scheme, parts.netloc, clean_path, "", "")
                )
        return url_map

    @staticmethod
    def _build_canonical_url(
        item: Dict[str, Any],
        anchor_url_map: Dict[str, str],
        base_url: str,
    ) -> Optional[str]:
        """Önce sayfadaki eşleşen anchor URL'sini, yoksa slugified fallback URL'sini döndürür."""
        raw_identity = item.get("formIdentityNumber")
        identity = str(raw_identity).strip() if raw_identity is not None else ""
        if identity and identity in anchor_url_map:
            return anchor_url_map[identity]

        title = MicrofonScraper._clean_str(item.get("title")) or "program"
        slug = _slugify_tr(title)
        if identity:
            return urljoin(base_url, f"/program/{slug}-{identity}")

        form_id = MicrofonScraper._clean_str(item.get("formId"))
        if form_id:
            return urljoin(base_url, f"/program/{slug}-{form_id}")

        return None

    @staticmethod
    def _item_dedup_key(item: Dict[str, Any]) -> Optional[str]:
        """`ssrAds` ve `ssrHihglights` tekilleştirme anahtarını üretir."""
        raw_identity = item.get("formIdentityNumber")
        if raw_identity is not None and str(raw_identity).strip():
            return f"id:{str(raw_identity).strip()}"
        raw_form_id = item.get("formId")
        if raw_form_id is not None and str(raw_form_id).strip():
            return f"form:{str(raw_form_id).strip()}"
        return None

    @staticmethod
    def _extract_work_model_from_tags(tags: Any) -> Optional[str]:
        """`tags` dizisinden standart çalışma modelini (`Uzaktan`, `Hibrit`, `Ofiste`) çıkarır."""
        if not tags:
            return None
        items = tags if isinstance(tags, list) else [tags]
        models: List[str] = []
        seen: Set[str] = set()
        for tag in items:
            cleaned = MicrofonScraper._clean_str(tag)
            if not cleaned:
                continue
            tr_low = _tr_lower(cleaned)
            mapped = WORK_MODEL_MAP.get(tr_low) or WORK_MODEL_MAP.get(cleaned.lower())
            if mapped and mapped not in seen:
                seen.add(mapped)
                models.append(mapped)
        return " / ".join(models) if models else None

    @staticmethod
    def _normalize_city_part(raw_text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Tek bir şehir/bölge metnini `(görünen_ad, temel_şehir)` çiftine çevirir.
        İstanbul Asya/Anadolu ve Avrupa yakalarını standartlar; tekil `"Asya"` gibi
        eksik parçaları asla şehir olarak döndürmez.
        """
        cleaned = " ".join(raw_text.split()).strip(" -–,/")
        if not cleaned:
            return None, None

        lowered = _tr_lower(cleaned)
        if lowered in _IGNORED_CITY_TOKENS or lowered in _DATE_PLACEHOLDERS:
            return None, None
        if "tüm türkiye" in lowered or lowered in ("türkiye", "turkiye", "türkiye geneli"):
            return "Tüm Türkiye", None

        if "istanbul" in lowered and ("anadolu" in lowered or "asya" in lowered):
            return "İstanbul (Anadolu)", "İstanbul"
        if "istanbul" in lowered and ("avrupa" in lowered or "avr" in lowered):
            return "İstanbul (Avrupa)", "İstanbul"

        base_city = re.sub(r"\([^)]*\)", "", cleaned).strip(" -–,/")
        if _tr_lower(base_city) in _IGNORED_CITY_TOKENS:
            return None, None
        return cleaned, (base_city or cleaned)

    @staticmethod
    def _extract_location_string(raw_location: Any) -> Optional[str]:
        """String veya dict biçimindeki lokasyon alanından düz metin çıkarır."""
        if isinstance(raw_location, str):
            return MicrofonScraper._clean_str(raw_location)
        if isinstance(raw_location, dict):
            parts: List[str] = []
            for key in ("city", "name", "title", "region", "district", "address"):
                val = raw_location.get(key)
                if isinstance(val, str):
                    cleaned = MicrofonScraper._clean_str(val)
                    if cleaned and cleaned not in parts:
                        parts.append(cleaned)
                elif isinstance(val, dict):
                    nested = MicrofonScraper._clean_str(val.get("name") or val.get("title"))
                    if nested and nested not in parts:
                        parts.append(nested)
            return ", ".join(parts) if parts else None
        return None

    @staticmethod
    def _normalize_location_text(raw_location: Any) -> Tuple[Optional[str], List[str]]:
        """Lokasyon bilgisini temiz `location` ve `all_locations` alanlarına çevirir."""
        raw_text = MicrofonScraper._extract_location_string(raw_location)
        if not raw_text:
            return None, []

        # "İstanbul, Asya" gibi virgülle ayrılmış yaka ifadelerini bölmeden önce birleştir
        prepped = _ISTANBUL_SEP_SIDE_RE.sub(lambda m: f"{m.group(1)} {m.group(2)}", raw_text)

        display_parts: List[str] = []
        seen_display: Set[str] = set()
        cities: List[str] = []
        seen_cities: Set[str] = set()
        is_nationwide = False

        for part in re.split(r"[,;/]+", prepped):
            display_name, base_city = MicrofonScraper._normalize_city_part(part)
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
    def _infer_job_type(title: Optional[str]) -> str:
        """Başlığa göre `Stajyer` veya `Genç Yetenek Programı` döndürür."""
        if title:
            tr_low = _tr_lower(title)
            en_low = title.lower()
            if _JOB_TYPE_INTERN_RE.search(tr_low) or _JOB_TYPE_INTERN_RE.search(en_low):
                return "Stajyer"
        return "Genç Yetenek Programı"

    @staticmethod
    def _is_blocked_senior_or_noise(title: str, description: Optional[str] = None) -> bool:
        """
        Kıdemli/usta/şoför spam ilanlarını ve alakasız indirim/edebi yarışma
        gürültüsünü filtreler. Öğrenci/staj sinyali taşıyan başlıklar korunur.
        """
        tr_title = _tr_lower(title)
        en_title = title.lower()
        has_student_signal = bool(
            _TITLE_STUDENT_EXPLICIT_RE.search(tr_title)
            or _TITLE_STUDENT_EXPLICIT_RE.search(en_title)
        )

        if not has_student_signal and (
            _EXPERIENCED_TITLE_BLOCKLIST.search(tr_title)
            or _EXPERIENCED_TITLE_BLOCKLIST.search(en_title)
        ):
            return True

        if not has_student_signal and (
            _NOISE_TITLE_RE.search(tr_title) or _NOISE_TITLE_RE.search(en_title)
        ):
            haystack = _tr_lower(f"{title} {description or ''}")
            if not _CAREER_KEEP_SIGNAL_RE.search(haystack):
                return True
            if "indirim" in tr_title or "kupon" in tr_title or "yarışması" in tr_title or "ödülü" in tr_title:
                return True

        return False

    @staticmethod
    def _matches_internship_filter(job: RawJobListing) -> bool:
        """`only_internships=True` açıkken başlık veya açıklamada staj/intern/trainee arar."""
        haystack = " ".join(
            part
            for part in (job.title, job.full_description or "", job.short_summary or "")
            if part
        )
        return bool(
            _INTERNSHIP_FILTER_RE.search(_tr_lower(haystack))
            or _INTERNSHIP_FILTER_RE.search(haystack.lower())
        )

    def _parse_listing_page(self, html_content: str) -> Tuple[List[Dict[str, Any]], Dict[str, str], bool]:
        """
        Liste sayfasındaki `__NEXT_DATA__` yükünden `ssrAds` ve `ssrHihglights`
        kayıtlarını tekilleştirerek çıkarır.

        Dönüş: `(tekilleştirilmiş_ham_öğeler, anchor_url_sözlüğü, geçerli_mi)`
        """
        soup = BeautifulSoup(html_content, "html.parser")
        anchor_url_map = self._extract_anchor_url_map(soup, self.base_url)
        next_data = self._extract_next_data(soup)
        if not next_data:
            return [], anchor_url_map, False

        props = next_data.get("props")
        page_props = props.get("pageProps") if isinstance(props, dict) else None
        if not isinstance(page_props, dict):
            return [], anchor_url_map, False

        ssr_ads = page_props.get("ssrAds")
        ssr_highlights = page_props.get("ssrHihglights")
        has_valid_container = isinstance(ssr_ads, list) or isinstance(ssr_highlights, list)
        if not has_valid_container:
            return [], anchor_url_map, False

        combined: List[Dict[str, Any]] = []
        if isinstance(ssr_ads, list):
            combined.extend(item for item in ssr_ads if isinstance(item, dict))
        if isinstance(ssr_highlights, list):
            combined.extend(item for item in ssr_highlights if isinstance(item, dict))

        deduped_by_key: Dict[str, Dict[str, Any]] = {}
        ordered_keys: List[str] = []
        for item in combined:
            key = self._item_dedup_key(item)
            if not key:
                continue
            if key not in deduped_by_key:
                deduped_by_key[key] = dict(item)
                ordered_keys.append(key)
            else:
                existing = deduped_by_key[key]
                for field, value in item.items():
                    if existing.get(field) in (None, "", []) and value not in (None, "", []):
                        existing[field] = value

        return [deduped_by_key[k] for k in ordered_keys], anchor_url_map, True

    def _build_listing_from_item(
        self,
        item: Dict[str, Any],
        anchor_url_map: Dict[str, str],
    ) -> Optional[RawJobListing]:
        """Tek bir `ssrAds` / `ssrHihglights` sözlüğünü `RawJobListing` nesnesine çevirir."""
        if not self.include_closed and item.get("isOpen") is False:
            return None

        title = self._clean_str(item.get("title"))
        if not title:
            return None

        job_url = self._build_canonical_url(item, anchor_url_map, self.base_url)
        if not job_url:
            return None

        full_description = self._clean_description_html(item.get("explanation"))
        if self._is_blocked_senior_or_noise(title, full_description):
            return None

        company_name = self._clean_str(item.get("company")) or "Bilinmiyor"
        company_logo_url = (
            self._validate_http_url(item.get("photo"), self.base_url)
            or self._validate_http_url(item.get("banner"), self.base_url)
        )

        work_model = self._extract_work_model_from_tags(item.get("tags"))
        job_type = self._infer_job_type(title)
        published_at = self._normalize_date(item.get("startDate"))
        application_deadline = self._normalize_date(item.get("dueDate"))
        short_summary = self._make_short_summary(full_description, max_length=220)

        location_str, all_locations = self._normalize_location_text(
            item.get("location") or item.get("city")
        )
        if not location_str and work_model == "Uzaktan":
            location_str = "Türkiye (Uzaktan)"

        try:
            return RawJobListing(
                title=title,
                company_name=company_name,
                company_logo_url=company_logo_url,
                job_url=job_url,
                location=location_str,
                all_locations=all_locations,
                work_model=work_model,
                job_type=job_type,
                short_summary=short_summary,
                full_description=full_description,
                published_at=published_at,
                application_deadline=application_deadline,
                source_platform=self.platform_name,
            )
        except ValidationError as e:
            logger.debug(f"[{self.platform_name}] İlan doğrulama hatası ({job_url}): {e}")
            return None

    def _parse_detail_page(self, detail_html: str, base_job: RawJobListing) -> Tuple[RawJobListing, bool]:
        """
        Detay sayfasındaki `advertisementDataServer` (`company` ve `form`) yükü ile
        `RawJobListing` alanlarını zenginleştirir.

        Dönüş: `(güncellenmiş_ilan, açık_mı)`
        """
        soup = BeautifulSoup(detail_html, "html.parser")
        next_data = self._extract_next_data(soup)
        if not next_data:
            return base_job, True

        props = next_data.get("props")
        page_props = props.get("pageProps") if isinstance(props, dict) else None
        adv_data = page_props.get("advertisementDataServer") if isinstance(page_props, dict) else None
        if not isinstance(adv_data, dict):
            return base_job, True

        company = adv_data.get("company") if isinstance(adv_data.get("company"), dict) else {}
        form = adv_data.get("form") if isinstance(adv_data.get("form"), dict) else {}

        is_open = form.get("isOpen") is not False

        title = self._clean_str(form.get("title")) or base_job.title

        detail_company_name = self._clean_str(company.get("title"))
        company_name = detail_company_name or base_job.company_name

        company_logo_url = (
            self._validate_http_url(company.get("photo"), self.base_url)
            or self._validate_http_url(form.get("photo"), self.base_url)
            or (str(base_job.company_logo_url) if base_job.company_logo_url else None)
            or self._validate_http_url(form.get("banner"), self.base_url)
        )

        work_model = base_job.work_model
        if not work_model and form.get("isRemote") is True:
            work_model = "Uzaktan"
        elif form.get("isRemote") is True and work_model and "Uzaktan" not in work_model:
            work_model = f"Uzaktan / {work_model}"

        published_at = (
            self._normalize_date(form.get("startDateTime") or form.get("startDate"))
            or base_job.published_at
        )
        application_deadline = (
            self._normalize_date(form.get("dueDateTime") or form.get("dueDate"))
            or base_job.application_deadline
        )

        desc_parts: List[str] = []
        main_desc = None
        for desc_key in ("explanation", "description", "content"):
            candidate = self._clean_description_html(form.get(desc_key))
            if candidate:
                main_desc = candidate
                break
        if main_desc:
            desc_parts.append(main_desc)

        conditions_text = self._clean_description_html(form.get("applicationConditions"))
        if conditions_text:
            desc_parts.append(f"Başvuru Koşulları:\n{conditions_text}")

        full_description = "\n\n".join(desc_parts).strip() or base_job.full_description

        short_summary = (
            self._clean_description_html(form.get("shortExplanation"))
            or self._clean_description_html(form.get("summary"))
            or self._make_short_summary(full_description, max_length=220)
            or base_job.short_summary
        )

        raw_location = (
            form.get("city")
            or form.get("location")
            or company.get("location")
        )
        location_str, all_locations = self._normalize_location_text(raw_location)
        if not location_str:
            location_str = base_job.location
            all_locations = list(base_job.all_locations)
        if not location_str and work_model == "Uzaktan":
            location_str = "Türkiye (Uzaktan)"

        job_type = self._infer_job_type(title)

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
                    "short_summary": short_summary,
                    "full_description": full_description,
                    "published_at": published_at,
                    "application_deadline": application_deadline,
                }
            )
            return RawJobListing.model_validate(payload), is_open
        except ValidationError as e:
            logger.debug(
                f"[{self.platform_name}] Detay doğrulama hatası ({base_job.job_url}): {e}"
            )
            return base_job, is_open

    def scrape(self) -> List[RawJobListing]:
        """Microfon `/program` ilanlarını tarar ve `RawJobListing` listesi döndürür."""
        raw_items: List[Dict[str, Any]] = []
        anchor_url_map: Dict[str, str] = {}
        seen_keys: Set[str] = set()
        had_fetch_or_parse_error = False
        parsed_any_valid_page = False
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

                page_items, page_anchors, is_valid = self._parse_listing_page(page_html)
                if not is_valid:
                    had_fetch_or_parse_error = True
                    logger.warning(
                        f"[{self.platform_name}] Sayfa {page_num} geçerli __NEXT_DATA__ içermiyor; "
                        "tarama kısmi işaretlendi."
                    )
                    break

                parsed_any_valid_page = True
                for ident, href in page_anchors.items():
                    anchor_url_map.setdefault(ident, href)

                if not page_items:
                    if page_num == 1:
                        had_fetch_or_parse_error = True
                        logger.warning(
                            f"[{self.platform_name}] Sayfa 1 indirildi fakat 0 program bulundu; "
                            "tarama kısmi işaretlendi."
                        )
                    else:
                        logger.info(
                            f"[{self.platform_name}] Sayfa {page_num} boş döndü; sayfalama sonlandırıldı."
                        )
                    break

                added_count = 0
                for item in page_items:
                    key = self._item_dedup_key(item)
                    if not key or key in seen_keys:
                        continue
                    seen_keys.add(key)
                    raw_items.append(item)
                    added_count += 1

                logger.info(
                    f"[{self.platform_name}] Sayfa {page_num} tamamlandı: "
                    f"{added_count} yeni program eklendi (toplam: {len(raw_items)})."
                )

                if added_count == 0:
                    logger.info(
                        f"[{self.platform_name}] Sayfa {page_num} yeni benzersiz program içermiyor; "
                        "sayfalama sonlandırıldı."
                    )
                    break

                page_num += 1
                if (self.max_pages is None or page_num <= self.max_pages) and self.request_delay > 0:
                    time.sleep(self.request_delay)

            self.last_scrape_completed = (
                (not had_fetch_or_parse_error) and parsed_any_valid_page and len(raw_items) > 0
            )

            all_listings: List[RawJobListing] = []
            seen_urls: Set[str] = set()
            for item in raw_items:
                listing = self._build_listing_from_item(item, anchor_url_map)
                if not listing:
                    continue
                url_key = str(listing.job_url)
                if url_key in seen_urls:
                    continue
                seen_urls.add(url_key)
                all_listings.append(listing)

            if self.known_urls is not None:
                new_listings = [
                    job for job in all_listings if str(job.job_url) not in self.known_urls
                ]
                skipped = len(all_listings) - len(new_listings)
                logger.info(
                    f"[{self.platform_name}] Hızlı kontrol: {len(new_listings)} yepyeni program bulundu "
                    f"({skipped} kayıtlı program atlandı)."
                )
                all_listings = new_listings

            if self.fetch_details and all_listings:
                logger.info(
                    f"[{self.platform_name}] {len(all_listings)} programın detay sayfaları okunuyor..."
                )
                enriched: List[RawJobListing] = []
                for idx, job in enumerate(all_listings, start=1):
                    detail_html = self.fetch_page(str(job.job_url))
                    if detail_html:
                        updated_job, detail_is_open = self._parse_detail_page(detail_html, job)
                    else:
                        updated_job, detail_is_open = job, True

                    if not self.include_closed and not detail_is_open:
                        continue
                    if self._is_blocked_senior_or_noise(
                        updated_job.title, updated_job.full_description
                    ):
                        continue
                    if not self.only_internships or self._matches_internship_filter(updated_job):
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
            f"[{self.platform_name}] Tarama bitti! Toplam {len(all_listings)} benzersiz program toplandı."
        )
        return all_listings
