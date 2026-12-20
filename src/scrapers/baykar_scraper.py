import html
import json
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple

from bs4 import BeautifulSoup
from loguru import logger
from pydantic import ValidationError

from src.models.job import RawJobListing
from src.scrapers.base_scraper import BaseScraper

_TR_LOWER_TABLE = str.maketrans({"I": "ı", "İ": "i"})

_DEFAULT_STAJ_TYPE_IDS: List[int] = [305]
_DEFAULT_COMPANY_NAME = "Baykar"
_DEFAULT_COMPANY_LOGO_URL = (
    "https://cdnik.baykartech.com/media/images/contents/BAYKAR_Kariyer_TR_Beyaz_1_1.png"
)
_DEFAULT_LOCATION = "İstanbul (Avrupa)"
_DEFAULT_ALL_LOCATIONS: List[str] = ["İstanbul"]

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

_TURKISH_CITIES: Tuple[str, ...] = (
    "Ankara",
    "İzmir",
    "Bursa",
    "Kocaeli",
    "Eskişehir",
    "Antalya",
    "Adana",
    "Gaziantep",
    "Konya",
    "Kayseri",
    "Tekirdağ",
    "Sakarya",
    "Samsun",
    "Trabzon",
    "Mersin",
    "Muğla",
    "Manisa",
    "Denizli",
    "Balıkesir",
    "Çanakkale",
    "Edirne",
    "Diyarbakır",
    "Erzurum",
    "Malatya",
    "Sivas",
    "Yalova",
    "Bolu",
    "Düzce",
)

_INTERNSHIP_KEYWORDS = ("staj", "intern")

_ISTANBUL_ANADOLU_RE = re.compile(
    r"(?:istanbul\s*[\(\-/]?\s*(?:asya|anadolu)(?![a-zçğıöşü])|anadolu\s+yakas[ıi]|asya\s+yakas[ıi])"
)
_ISTANBUL_AVRUPA_RE = re.compile(
    r"(?:istanbul\s*[\(\-/]?\s*(?:avrupa|avr\.?)(?![a-zçğıöşü])|avrupa\s+yakas[ıi])"
)
_ISTANBUL_PLAIN_RE = re.compile(r"(?<![a-zçğıöşü])istanbul(?![a-zçğıöşü])")

_LOCATION_LABEL_RE = re.compile(
    r"(?:lokasyon|konum|çalışma\s+yeri|görev\s+yeri|şehir|location)\s*[:\-]\s*([^\n\r|•;]{2,80})"
)
_LOCATION_ATTR_RE = re.compile(r"(?:location|lokasyon|konum|sehir|city)", re.IGNORECASE)

_WORK_MODEL_LABEL_RE = re.compile(
    r"(?:çalışma\s+(?:modeli|şekli|düzeni)|work\s*model)\s*[:\-]\s*([^\n\r|•;]{2,60})"
)
_WORK_MODEL_ATTR_RE = re.compile(r"(?:work[\-_]?model|calisma[\-_]?(?:model|sekli))", re.IGNORECASE)
_HYBRID_RE = re.compile(r"(?<![a-zçğıöşü])(?:hibrit|hybrid)(?![a-zçğıöşü])")
_REMOTE_RE = re.compile(
    r"(?<![a-zçğıöşü])(?:uzaktan\s+çalışma|uzaktan|remote|evden\s+çalışma)(?![a-zçğıöşü])"
)
_ONSITE_RE = re.compile(
    r"(?<![a-zçğıöşü])(?:ofiste|ofisten|iş\s*yerinde|işyerinde|yerinde|on[\s\-]?site)(?![a-zçğıöşü])"
)

_DEADLINE_LABEL_RE = re.compile(
    r"(?:son\s+başvuru(?:\s+tarihi)?|başvuru\s+bitiş(?:\s+tarihi)?|bitiş\s+tarihi|application\s+deadline|deadline)"
    r"\s*[:\-]?\s*([^\n\r|•;]{6,40})"
)
_ISO_DATE_RE = re.compile(r"\b(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})\b")
_DMY_DATE_RE = re.compile(r"\b(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})\b")
_TR_TEXT_DATE_RE = re.compile(
    r"\b(\d{1,2})\s+([a-zçğıöşü]+)\s+(\d{4})\b"
)

_DETAIL_CONTAINER_ATTR_RE = re.compile(
    r"(?:detail|detay|content|description|aciklama|position|ilan|job[\-_]?body|requirements|nitelik)",
    re.IGNORECASE,
)


def _tr_lower(text: str) -> str:
    """Türkçe karakter kurallarına uygun küçük harf dönüşümü yapar (I -> ı, İ -> i)."""
    return text.translate(_TR_LOWER_TABLE).lower()


def _contains_internship_keyword(text: str) -> bool:
    """Türkçe (İ->i, I->ı) ve İngilizce (I->i) küçük harf kurallarıyla staj/intern arar."""
    if not text:
        return False
    tr_low = _tr_lower(text)
    en_low = text.lower()
    return any(kw in tr_low or kw in en_low for kw in _INTERNSHIP_KEYWORDS)


def _clean_text(value: Any) -> str:
    """HTML entity çözümü ve fazla boşluk temizliği yapar."""
    if value is None:
        return ""
    text = html.unescape(str(value))
    return re.sub(r"\s+", " ", text).strip()


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/")


def _extract_keywords(raw_keywords: Any) -> List[str]:
    """keywords_list alanındaki anahtar kelimeleri temizleyip tekilleştirir."""
    if not isinstance(raw_keywords, list):
        return []
    result: List[str] = []
    seen: Set[str] = set()
    for item in raw_keywords:
        if isinstance(item, dict):
            val = item.get("text") or item.get("name") or item.get("title") or item.get("keyword")
        else:
            val = item
        cleaned = _clean_text(val)
        if not cleaned:
            continue
        key = _tr_lower(cleaned)
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def _parse_date_string(raw: str) -> Optional[str]:
    """Verilen tarih metnini doğrulanmış DD.MM.YYYY formatına çevirir."""
    if not raw:
        return None
    lowered = _tr_lower(_clean_text(raw))

    def _format_if_valid(day: int, month: int, year: int) -> Optional[str]:
        if not (1990 <= year <= 2100):
            return None
        try:
            dt = datetime(year, month, day)
        except ValueError:
            return None
        return dt.strftime("%d.%m.%Y")

    match = _ISO_DATE_RE.search(lowered)
    if match:
        y, m, d = int(match.group(1)), int(match.group(2)), int(match.group(3))
        formatted = _format_if_valid(d, m, y)
        if formatted:
            return formatted

    match = _DMY_DATE_RE.search(lowered)
    if match:
        d, m, y = int(match.group(1)), int(match.group(2)), int(match.group(3))
        formatted = _format_if_valid(d, m, y)
        if formatted:
            return formatted

    for match in _TR_TEXT_DATE_RE.finditer(lowered):
        d = int(match.group(1))
        month_name = match.group(2)
        y = int(match.group(3))
        m = _TR_MONTH_MAP.get(month_name)
        if m is not None:
            formatted = _format_if_valid(d, m, y)
            if formatted:
                return formatted

    return None


def _parse_locations_from_text(text: str) -> Tuple[Optional[str], List[str]]:
    """Metinden normalize edilmiş lokasyon etiketi ve şehir listesi çıkarır."""
    lowered = _tr_lower(text)
    display_parts: List[str] = []
    all_cities: List[str] = []

    def _add_city(city: str) -> None:
        if city not in all_cities:
            all_cities.append(city)

    def _add_display(label: str) -> None:
        if label not in display_parts:
            display_parts.append(label)

    has_anadolu = bool(_ISTANBUL_ANADOLU_RE.search(lowered))
    has_avrupa = bool(_ISTANBUL_AVRUPA_RE.search(lowered))

    if has_anadolu:
        _add_display("İstanbul (Anadolu)")
        _add_city("İstanbul")
    if has_avrupa:
        _add_display("İstanbul (Avrupa)")
        _add_city("İstanbul")
    if not has_anadolu and not has_avrupa and _ISTANBUL_PLAIN_RE.search(lowered):
        _add_display("İstanbul (Avrupa)")
        _add_city("İstanbul")

    for city in _TURKISH_CITIES:
        city_lower = _tr_lower(city)
        pattern = rf"(?<![a-zçğıöşü]){re.escape(city_lower)}(?![a-zçğıöşü])"
        if re.search(pattern, lowered):
            _add_display(city)
            _add_city(city)

    if not display_parts:
        return None, []
    return ", ".join(display_parts), all_cities


def _detect_work_model(text: str) -> Optional[str]:
    """Metinden çalışma modelini tespit eder."""
    lowered = _tr_lower(text)
    if _HYBRID_RE.search(lowered):
        return "Hibrit"
    if _REMOTE_RE.search(lowered):
        return "Uzaktan"
    if _ONSITE_RE.search(lowered):
        return "Ofiste"
    return None


def _build_short_summary(
    type_text: str,
    category_text: str,
    keywords: List[str],
    detail_text: str = "",
) -> str:
    """1-2 cümlelik öz, temiz kısa özet üretir."""
    parts: List[str] = []
    if type_text and category_text:
        parts.append(f"{type_text} kapsamında {category_text} pozisyonu.")
    elif type_text:
        parts.append(f"{type_text} programı pozisyonu.")
    elif category_text:
        parts.append(f"Baykar {category_text} pozisyonu.")
    else:
        parts.append("Baykar açık pozisyonu.")

    if keywords:
        parts.append(f"Anahtar kelimeler: {', '.join(keywords[:6])}.")
    elif detail_text:
        snippet = detail_text[:140].strip()
        if len(detail_text) > 140:
            snippet = snippet.rsplit(" ", 1)[0].strip() + "..."
        if snippet:
            parts.append(snippet)

    summary = " ".join(parts)
    if len(summary) > 240:
        summary = summary[:237].rsplit(" ", 1)[0].strip() + "..."
    return summary


def _build_base_description(
    title: str,
    type_text: str,
    category_text: str,
    keywords: List[str],
) -> str:
    """JSON verilerinden başlangıç tam açıklaması oluşturur."""
    lines: List[str] = [f"Pozisyon: {title}"]
    if type_text:
        lines.append(f"Program Türü: {type_text}")
    if category_text:
        lines.append(f"Departman / Kategori: {category_text}")
    if keywords:
        lines.append(f"Anahtar Kelimeler: {', '.join(keywords)}")
    return "\n".join(lines)


class BaykarScraper(BaseScraper):
    """
    Baykar Kariyer (https://kariyer.baykartech.com) açık JSON API'sini kullanarak
    staj programlarını keşfeder, sayfalar halinde çeker ve detay sayfalarını
    HTML üzerinden zenginleştirir.
    """

    PROGRAM_TYPES_PATH = "/tr/basvuru/serializerProgramTypeSerializerListViewSet/"
    PROGRAMS_PATH = "/tr/basvuru/serializerProgram/"
    DETAIL_PATH_TEMPLATE = "/tr/acik-pozisyonlar/detay/{slug}"

    def __init__(
        self,
        max_pages: Optional[int] = 2,
        only_internships: bool = False,
        fetch_details: bool = True,
        request_delay: float = 0.4,
        known_urls: Optional[Set[str]] = None,
    ):
        super().__init__(
            platform_name="Baykar Kariyer",
            base_url="https://kariyer.baykartech.com",
        )
        self.max_pages = max_pages
        self.only_internships = only_internships
        self.fetch_details = fetch_details
        self.request_delay = max(0.0, request_delay)
        self.known_urls: Set[str] = {_normalize_url(u) for u in (known_urls or set()) if u}
        self.last_scrape_completed: bool = False

    def _sleep_if_needed(self) -> None:
        if self.request_delay > 0:
            time.sleep(self.request_delay)

    def _discover_internship_type_ids(self) -> List[int]:
        """
        Program türleri endpoint'inden metninde 'staj' veya 'intern' geçen ID'leri
        dinamik olarak keşfeder. Hata veya eşleşme yokluğunda [305] değerine düşer.
        """
        url = f"{self.base_url}{self.PROGRAM_TYPES_PATH}"
        raw = self.fetch_page(url)
        if not raw:
            logger.warning(
                f"[{self.platform_name}] Program türleri alınamadı, varsayılan tür ID kullanılacak: {_DEFAULT_STAJ_TYPE_IDS}"
            )
            return list(_DEFAULT_STAJ_TYPE_IDS)

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error(
                f"[{self.platform_name}] Program türleri JSON ayrıştırma hatası: {exc}. Varsayılan tür ID kullanılacak."
            )
            return list(_DEFAULT_STAJ_TYPE_IDS)

        results: Any = payload.get("results") if isinstance(payload, dict) else payload
        if not isinstance(results, list):
            logger.warning(
                f"[{self.platform_name}] Program türleri beklenmeyen formatta, varsayılan tür ID kullanılacak."
            )
            return list(_DEFAULT_STAJ_TYPE_IDS)

        discovered: List[int] = []
        seen: Set[int] = set()
        for entry in results:
            if not isinstance(entry, dict):
                continue
            type_id = entry.get("id")
            raw_text = _clean_text(entry.get("text"))
            if not isinstance(type_id, int) or isinstance(type_id, bool):
                continue
            if _contains_internship_keyword(raw_text) and type_id not in seen:
                seen.add(type_id)
                discovered.append(type_id)

        if not discovered:
            logger.warning(
                f"[{self.platform_name}] Staj türü bulunamadı, varsayılan tür ID kullanılacak: {_DEFAULT_STAJ_TYPE_IDS}"
            )
            return list(_DEFAULT_STAJ_TYPE_IDS)

        logger.info(f"[{self.platform_name}] Keşfedilen staj program tür ID'leri: {discovered}")
        return discovered

    def _parse_detail_html(self, detail_html: str) -> Dict[str, Any]:
        """
        Detay sayfası HTML'inden açıklama, çalışma modeli, lokasyon ve son başvuru
        tarihi bilgilerini çıkarır.
        """
        soup = BeautifulSoup(detail_html, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "header", "footer", "nav"]):
            tag.decompose()

        # Önce etiketli / sınıf tabanlı lokasyon ve çalışma modeli alanlarını kontrol et
        location: Optional[str] = None
        all_locations: List[str] = []
        work_model: Optional[str] = None
        deadline: Optional[str] = None

        for el in soup.find_all(attrs={"class": _LOCATION_ATTR_RE}):
            snippet = _clean_text(el.get_text(" ", strip=True))
            loc, cities = _parse_locations_from_text(snippet)
            if loc:
                location, all_locations = loc, cities
                break

        if not location:
            for el in soup.find_all(attrs={"id": _LOCATION_ATTR_RE}):
                snippet = _clean_text(el.get_text(" ", strip=True))
                loc, cities = _parse_locations_from_text(snippet)
                if loc:
                    location, all_locations = loc, cities
                    break

        for el in soup.find_all(attrs={"class": _WORK_MODEL_ATTR_RE}):
            snippet = _clean_text(el.get_text(" ", strip=True))
            wm = _detect_work_model(snippet)
            if wm:
                work_model = wm
                break

        # Ana içerik bloğunu bul
        candidates: List[str] = []
        for selector in ("main", "article"):
            for el in soup.find_all(selector):
                txt = el.get_text("\n", strip=True)
                if len(txt) >= 30:
                    candidates.append(txt)

        if not candidates:
            for el in soup.find_all(["div", "section"]):
                cls_val = " ".join(el.get("class", [])) if isinstance(el.get("class"), list) else str(el.get("class") or "")
                id_val = str(el.get("id") or "")
                if _DETAIL_CONTAINER_ATTR_RE.search(f"{cls_val} {id_val}"):
                    txt = el.get_text("\n", strip=True)
                    if len(txt) >= 30:
                        candidates.append(txt)

        body_root = soup.body if soup.body else soup
        full_page_text = body_root.get_text("\n", strip=True)

        if candidates:
            raw_content = max(candidates, key=len)
        else:
            raw_content = full_page_text

        # Satır bazlı temizlik
        cleaned_lines = [re.sub(r"\s+", " ", line).strip() for line in raw_content.splitlines()]
        cleaned_lines = [line for line in cleaned_lines if line]
        description = "\n".join(cleaned_lines)

        lowered_page = _tr_lower(full_page_text)

        # Lokasyon: etiketli arama + açık İstanbul yakası kontrolü
        if not location:
            label_match = _LOCATION_LABEL_RE.search(lowered_page)
            if label_match:
                loc, cities = _parse_locations_from_text(label_match.group(1))
                if loc:
                    location, all_locations = loc, cities

        if not location:
            if _ISTANBUL_ANADOLU_RE.search(lowered_page):
                location, all_locations = "İstanbul (Anadolu)", ["İstanbul"]
            elif _ISTANBUL_AVRUPA_RE.search(lowered_page):
                location, all_locations = "İstanbul (Avrupa)", ["İstanbul"]

        # Çalışma modeli: etiketli arama, ardından ana içerik taraması
        if not work_model:
            wm_match = _WORK_MODEL_LABEL_RE.search(lowered_page)
            if wm_match:
                work_model = _detect_work_model(wm_match.group(1))

        if not work_model:
            wm_content = _detect_work_model(description)
            if wm_content in ("Hibrit", "Uzaktan"):
                work_model = wm_content

        # Son başvuru tarihi
        deadline_match = _DEADLINE_LABEL_RE.search(lowered_page)
        if deadline_match:
            deadline = _parse_date_string(deadline_match.group(1))

        return {
            "description": description,
            "location": location,
            "all_locations": all_locations,
            "work_model": work_model,
            "application_deadline": deadline,
        }

    def _fetch_program_deadlines(self) -> Dict[str, str]:
        """
        `/tr/staj/` sayfasından dönem bazlı 'Son Başvuru Tarihi' bilgilerini
        (ör. '2027 yaz dönemi staj' -> '15.01.2027') çıkarır.
        """
        raw_html = self.fetch_page(f"{self.base_url}/tr/staj/")
        if not raw_html:
            return {}

        soup = BeautifulSoup(raw_html, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        page_text = " ".join(soup.get_text(" ", strip=True).split())
        if not page_text:
            return {}

        deadlines: Dict[str, str] = {}
        pattern = re.compile(
            r"(20\d{2}\s+(?:yaz|kış|kis|bahar|güz|guz)(?:\s+dönemi|\s+donemi)?\s+staj(?:ı|i)?)"
            r".{0,220}?son\s+başvuru\s+tarihi\s*[:\-]?\s*(\d{2}\.\d{2}\.\d{4})",
            re.IGNORECASE,
        )
        for match in pattern.finditer(page_text):
            key = _tr_lower(" ".join(match.group(1).split()))
            deadlines.setdefault(key, match.group(2))

        if not deadlines:
            fallback = re.search(
                r"son\s+başvuru\s+tarihi\s*[:\-]?\s*(\d{2}\.\d{2}\.\d{4})",
                page_text,
                re.IGNORECASE,
            )
            if fallback:
                deadlines["*"] = fallback.group(1)

        if deadlines:
            logger.info(f"[{self.platform_name}] Dönem son başvuru tarihleri: {deadlines}")
        return deadlines

    def _lookup_program_deadline(
        self,
        type_text: str,
        title: str,
        program_deadlines: Dict[str, str],
    ) -> Optional[str]:
        if not program_deadlines:
            return None
        haystack = _tr_lower(f"{type_text} {title}")
        for key, value in program_deadlines.items():
            if key != "*" and key in haystack:
                return value
        return program_deadlines.get("*")

    def _build_listing(
        self,
        item: Dict[str, Any],
        seen_urls: Set[str],
        program_deadlines: Optional[Dict[str, str]] = None,
    ) -> Optional[RawJobListing]:
        """Tek bir API kaydını doğrular, gerekirse detay sayfasıyla zenginleştirir."""
        if item.get("active") is not True or item.get("visible") is not True:
            return None
        if item.get("stop_application") is True:
            return None

        title = _clean_text(item.get("text"))
        if not title:
            return None

        raw_slug = _clean_text(item.get("new_slug") or item.get("slug")).strip("/")
        if not raw_slug:
            return None

        job_url = f"{self.base_url}{self.DETAIL_PATH_TEMPLATE.format(slug=raw_slug)}"
        normalized_url = _normalize_url(job_url)

        if normalized_url in seen_urls or normalized_url in self.known_urls:
            return None
        seen_urls.add(normalized_url)

        category_obj = item.get("category")
        category_text = _clean_text(category_obj.get("text")) if isinstance(category_obj, dict) else ""

        type_obj = item.get("type")
        type_text = _clean_text(type_obj.get("text")) if isinstance(type_obj, dict) else ""

        job_type = (
            "Stajyer"
            if _contains_internship_keyword(f"{type_text} {title}")
            else "Tam Zamanlı"
        )

        if self.only_internships and job_type != "Stajyer":
            return None

        keywords = _extract_keywords(item.get("keywords_list"))
        base_description = _build_base_description(title, type_text, category_text, keywords)
        full_description = base_description
        detail_text_for_summary = ""

        work_model = "Ofiste"
        location = _DEFAULT_LOCATION
        all_locations = list(_DEFAULT_ALL_LOCATIONS)
        application_deadline: Optional[str] = None

        if self.fetch_details:
            self._sleep_if_needed()
            detail_html = self.fetch_page(job_url)
            if detail_html:
                detail_data = self._parse_detail_html(detail_html)
                extracted_desc = detail_data.get("description") or ""
                if len(extracted_desc) >= 25:
                    full_description = f"{base_description}\n\n{extracted_desc}"
                    detail_text_for_summary = extracted_desc
                if detail_data.get("work_model"):
                    work_model = detail_data["work_model"]
                if detail_data.get("location"):
                    location = detail_data["location"]
                if detail_data.get("all_locations"):
                    all_locations = detail_data["all_locations"]
                if detail_data.get("application_deadline"):
                    application_deadline = detail_data["application_deadline"]

        if not application_deadline and program_deadlines:
            application_deadline = self._lookup_program_deadline(
                type_text=type_text,
                title=title,
                program_deadlines=program_deadlines,
            )

        # Güvenlik ağı: lokasyon alanında asla "Asya" çıkmasın
        if "asya" in _tr_lower(location):
            location = re.sub(r"\basya\b", "Anadolu", location, flags=re.IGNORECASE)
        all_locations = [
            re.sub(r"\basya\b", "Anadolu", loc, flags=re.IGNORECASE) for loc in all_locations
        ]

        short_summary = _build_short_summary(
            type_text=type_text,
            category_text=category_text,
            keywords=keywords,
            detail_text=detail_text_for_summary,
        )

        try:
            return RawJobListing(
                title=title,
                company_name=_DEFAULT_COMPANY_NAME,
                company_logo_url=_DEFAULT_COMPANY_LOGO_URL,
                job_url=job_url,
                location=location,
                all_locations=all_locations,
                work_model=work_model,
                job_type=job_type,
                short_summary=short_summary,
                full_description=full_description,
                application_deadline=application_deadline,
                source_department=category_text or None,
                source_platform=self.platform_name,
            )
        except ValidationError as exc:
            logger.error(f"[{self.platform_name}] İlan doğrulama hatası ({job_url}): {exc}")
            return None

    def scrape(self) -> List[RawJobListing]:
        """Baykar Kariyer staj ilanlarını çeker ve doğrulanmış liste döndürür."""
        self.last_scrape_completed = False
        listings: List[RawJobListing] = []
        seen_urls: Set[str] = set()
        all_completed = True

        try:
            type_ids = self._discover_internship_type_ids()
            program_deadlines = self._fetch_program_deadlines()

            for type_id in type_ids:
                page_num = 1
                while self.max_pages is None or page_num <= self.max_pages:
                    self._sleep_if_needed()
                    list_url = f"{self.base_url}{self.PROGRAMS_PATH}?page={page_num}&type={type_id}"
                    raw_page = self.fetch_page(list_url)
                    if raw_page is None:
                        logger.error(
                            f"[{self.platform_name}] Liste sayfası alınamadı (type={type_id}, page={page_num})."
                        )
                        all_completed = False
                        break

                    try:
                        payload = json.loads(raw_page)
                    except json.JSONDecodeError as exc:
                        logger.error(
                            f"[{self.platform_name}] Liste JSON ayrıştırma hatası (type={type_id}, page={page_num}): {exc}"
                        )
                        all_completed = False
                        break

                    if not isinstance(payload, dict):
                        logger.error(
                            f"[{self.platform_name}] Liste JSON kök yapısı dict değil (type={type_id}, page={page_num})."
                        )
                        all_completed = False
                        break

                    results = payload.get("results")
                    if not isinstance(results, list):
                        logger.error(
                            f"[{self.platform_name}] Liste JSON 'results' alanı liste değil (type={type_id}, page={page_num})."
                        )
                        all_completed = False
                        break

                    if not results:
                        break

                    for item in results:
                        if not isinstance(item, dict):
                            continue
                        listing = self._build_listing(item, seen_urls, program_deadlines)
                        if listing is not None:
                            listings.append(listing)

                    if not payload.get("next"):
                        break

                    page_num += 1

            self.last_scrape_completed = all_completed
            logger.success(
                f"[{self.platform_name}] Tarama tamamlandı. Toplam {len(listings)} ilan bulundu (tam={self.last_scrape_completed})."
            )
            return listings
        finally:
            self.close()
