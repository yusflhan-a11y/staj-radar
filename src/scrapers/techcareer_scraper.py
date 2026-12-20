import html
import json
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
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

JOB_TYPE_MAP: Dict[str, str] = {
    "stajyer": "Stajyer",
    "staj": "Stajyer",
    "intern": "Stajyer",
    "internship": "Stajyer",
    "yarı zamanlı": "Yarı Zamanlı",
    "part time": "Yarı Zamanlı",
    "part-time": "Yarı Zamanlı",
    "part_time": "Yarı Zamanlı",
    "tam zamanlı": "Tam Zamanlı",
    "full time": "Tam Zamanlı",
    "full-time": "Tam Zamanlı",
    "full_time": "Tam Zamanlı",
    "sürekli / tam zamanlı": "Tam Zamanlı",
    "dönemsel": "Dönemsel",
    "temporary": "Dönemsel",
    "proje bazlı": "Proje Bazlı",
    "contract": "Proje Bazlı",
    "contractor": "Proje Bazlı",
    "serbest zamanlı": "Serbest Zamanlı",
    "freelance": "Serbest Zamanlı",
    "gönüllü": "Gönüllü",
    "volunteer": "Gönüllü",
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

# Deneyimli rolleri eleyen başlık kara listesi (Türkçe harf sınırlarıyla)
_EXPERIENCED_BLOCKLIST_RE = re.compile(
    r"(?<![a-zçğıöşü])(?:"
    r"mid[\s/-]+senior|"
    r"team\s+lead|"
    r"head\s+of|"
    r"senior|"
    r"sr\.(?![a-zçğıöşü])|"
    r"kıdemli|"
    r"lead|"
    r"principal|"
    r"staff|"
    r"architect|"
    r"mimar(?:ı)?|"
    r"manager|"
    r"müdür(?:ü)?|"
    r"director|"
    r"direktör(?:ü)?|"
    r"usta(?:sı|ba[sş]ı)?|"
    r"kalfa(?:sı)?|"
    r"şoför|"
    r"kurye"
    r")(?![a-zçğıöşü])",
    re.IGNORECASE,
)

# Açıkça öğrenci / yeni mezun olduğunu belirten (kara listeyi ve yıl filtresini aşan) kalıp
_EXPLICIT_STUDENT_OVERRIDE_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|trainee|öğrenci|yeni\s+mezun)",
    re.IGNORECASE,
)

# Yalnızca staj/öğrenci/trainee filtrelemesi (`only_internships=True`)
_ONLY_INTERNSHIP_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|öğrenci|trainee)",
    re.IGNORECASE,
)

# Öğrenci / yeni mezun / junior / giriş seviyesi aday başlık kalıbı
_STUDENT_JUNIOR_CANDIDATE_RE = re.compile(
    r"(?:"
    r"staj|"
    r"(?<![a-zçğıöşü])intern(?:ship|s)?(?![a-zçğıöşü])|"
    r"trainee|"
    r"(?<![a-zçğıöşü])student(?![a-zçğıöşü])|"
    r"öğrenci|"
    r"yeni\s+mezun|"
    r"(?<![a-zçğıöşü])junior(?![a-zçğıöşü])|"
    r"(?<![a-zçğıöşü])jr\.(?![a-zçğıöşü])|"
    r"(?<![a-zçğıöşü])jr(?![a-zçğıöşü])|"
    r"genç\s+yetenek|"
    r"(?<![a-zçğıöşü])mt(?![a-zçğıöşü])|"
    r"management\s+trainee|"
    r"uzman\s+yardımcısı|"
    r"müfettiş\s+yardımcısı|"
    r"(?<![a-zçğıöşü])aday(?:ı)?(?![a-zçğıöşü])|"
    r"yetiştirilmek|"
    r"(?<![a-zçğıöşü])associate(?![a-zçğıöşü])"
    r")",
    re.IGNORECASE,
)

# `yearsOfExperiences` alanında açıkça giriş seviyesini gösteren ifadeler
_ENTRY_LEVEL_EXPERIENCE_RE = re.compile(
    r"(?:deneyimsiz|tecrübesiz|stajyer|yeni\s+mezun|0\s*-\s*1|0\s*yıl|0\s*yil)",
    re.IGNORECASE,
)


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') Unicode birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


class TechcareerScraper(BaseScraper):
    """
    Techcareer.net üzerindeki staj, öğrenci, yeni mezun ve junior ilanlarını toplayan scraper.
    Next.js `__NEXT_DATA__` JSON yükündeki `initialJobList` ve `initialJobDetail` nesnelerini
    ayrıştırır; deneyimli/senior rolleri sıkı biçimde eler.
    """

    LISTING_PATH = "/jobs"
    SAFETY_MAX_PAGES = 20

    def __init__(
        self,
        max_pages: Optional[int] = 7,
        only_internships: bool = False,
        fetch_details: bool = True,
        request_delay: float = 0.5,
        known_urls: Optional[Set[str]] = None,
    ):
        super().__init__(platform_name="Techcareer.net", base_url="https://www.techcareer.net")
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
    def _clean_str(value: Any) -> Optional[str]:
        """Metin içindeki HTML karakter kodlarını ve fazla boşlukları temizler."""
        if not value or not isinstance(value, str):
            return None
        unescaped = html.unescape(value)
        cleaned = " ".join(unescaped.split()).strip()
        return cleaned or None

    @staticmethod
    def _extract_string_list(raw: Any) -> List[str]:
        """Dize, dize listesi veya dict listesini temizlenmiş string listesine dönüştürür."""
        if not raw:
            return []

        items = raw if isinstance(raw, list) else [raw]
        result: List[str] = []
        seen: Set[str] = set()

        for item in items:
            candidate: Optional[str] = None
            if isinstance(item, str):
                candidate = TechcareerScraper._clean_str(item)
            elif isinstance(item, dict):
                for key in ("name", "label", "title", "value", "text"):
                    val = item.get(key)
                    if isinstance(val, str) and val.strip():
                        candidate = TechcareerScraper._clean_str(val)
                        break

            if candidate:
                key = _tr_lower(candidate)
                if key not in seen:
                    seen.add(key)
                    result.append(candidate)

        return result

    @staticmethod
    def _page_url(base_url: str, page_num: int) -> str:
        """Techcareer.net 1-tabanlı sayfalama URL'sini üretir."""
        return f"{base_url.rstrip('/')}/jobs?jobs[page]={page_num}"

    def _build_job_url(self, slug: Any) -> Optional[str]:
        """Listing `slug` değerinden mutlak ve geçerli ilan URL'si üretir."""
        raw = self._clean_str(slug)
        if not raw:
            return None

        if raw.startswith(("http://", "https://")):
            parts = urlsplit(raw)
            if "techcareer.net" not in parts.netloc.lower():
                return None
            return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"

        cleaned_slug = raw.strip("/")
        if cleaned_slug.lower().startswith("jobs/detail/"):
            cleaned_slug = cleaned_slug[12:].strip("/")
        elif cleaned_slug.lower().startswith("jobs/"):
            cleaned_slug = cleaned_slug[5:].strip("/")
        if not cleaned_slug:
            return None

        return f"{self.base_url}/jobs/detail/{cleaned_slug}"

    def _validate_logo_url(self, raw_logo: Any) -> Optional[str]:
        """Şirket logosu alanından yalnızca geçerli http(s) URL döndürür."""
        candidate: Optional[str] = None
        if isinstance(raw_logo, str):
            candidate = raw_logo.strip()
        elif isinstance(raw_logo, dict):
            url_val = raw_logo.get("url") or raw_logo.get("src")
            if isinstance(url_val, str):
                candidate = url_val.strip()

        if not candidate or candidate.startswith("data:"):
            return None
        if candidate.startswith("/"):
            candidate = urljoin(self.base_url, candidate)
        if not candidate.startswith(("http://", "https://")):
            return None
        return candidate

    @staticmethod
    def _extract_next_data(page_html: str) -> Optional[Dict[str, Any]]:
        """HTML içindeki `<script id=\"__NEXT_DATA__\">` JSON yükünü ayrıştırır."""
        if not page_html:
            return None

        soup = BeautifulSoup(page_html, "html.parser")
        script = soup.find("script", id="__NEXT_DATA__")
        if not script:
            return None

        raw_json = script.string or script.get_text(strip=True)
        if not raw_json:
            return None

        try:
            data = json.loads(raw_json, strict=False)
        except json.JSONDecodeError:
            return None

        return data if isinstance(data, dict) else None

    @staticmethod
    def _normalize_date(raw_value: Any) -> Optional[str]:
        """ISO (YYYY-MM-DD...) veya Türkçe tarih metnini DD.MM.YYYY biçimine çevirir."""
        cleaned = TechcareerScraper._clean_str(raw_value)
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
    def _normalize_city_part(raw_text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Tek bir şehir/bölge metnini `(görünen_ad, temel_şehir)` çiftine çevirir.
        ASLA 'Asya' çıktısı üretmez (`İstanbul(Asya) / Türkiye` -> `İstanbul (Anadolu)`).
        """
        cleaned = " ".join(raw_text.split()).strip(" -–,/")
        if not cleaned:
            return None, None

        lowered_initial = _tr_lower(cleaned)
        if "tüm türkiye" in lowered_initial or lowered_initial in (
            "türkiye",
            "turkiye",
            "turkey",
            "türkiye geneli",
        ):
            return "Tüm Türkiye", None

        # Sondaki `/ Türkiye`, `, Türkiye`, `/ Turkey`, `, Turkey` eklerini temizle
        cleaned = re.sub(
            r"\s*[/,]\s*(?:türkiye|turkiye|turkey)\s*$",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip(" -–,/")
        if not cleaned:
            return None, None

        lowered = _tr_lower(cleaned)
        if "tüm türkiye" in lowered or lowered in ("türkiye", "turkiye", "turkey", "türkiye geneli"):
            return "Tüm Türkiye", None

        if "istanbul" in lowered and ("anadolu" in lowered or "asya" in lowered):
            return "İstanbul (Anadolu)", "İstanbul"
        if "istanbul" in lowered and ("avrupa" in lowered or "avr" in lowered):
            return "İstanbul (Avrupa)", "İstanbul"

        base_city = re.sub(r"\([^)]*\)", "", cleaned).strip(" -–,/")
        return cleaned, (base_city or cleaned)

    @staticmethod
    def _normalize_locations(
        primary_location: Any,
        other_locations: Any = None,
    ) -> Tuple[Optional[str], List[str]]:
        """
        `location` ve `otherLocations` alanlarını normalize ederek
        `(location_display, all_locations)` döndürür.
        """
        raw_items: List[str] = []
        raw_items.extend(TechcareerScraper._extract_string_list(primary_location))
        raw_items.extend(TechcareerScraper._extract_string_list(other_locations))

        if not raw_items:
            return None, []

        display_parts: List[str] = []
        seen_display: Set[str] = set()
        cities: List[str] = []
        seen_cities: Set[str] = set()
        is_nationwide = False

        for item in raw_items:
            # `Ankara, Türkiye` veya `İstanbul(Asya) / Türkiye` için önce ülke sonekini temizle
            item_no_country = re.sub(
                r"\s*[/,]\s*(?:türkiye|turkiye|turkey)\s*$",
                "",
                item.strip(),
                flags=re.IGNORECASE,
            ).strip(" -–,/")
            if not item_no_country:
                continue
            segments = re.split(r"[;,]+", item_no_country)
            for seg in segments:
                display_name, base_city = TechcareerScraper._normalize_city_part(seg)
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
    def _normalize_work_model(raw_work_places: Any) -> Optional[str]:
        """`workPlaces` alanını standart `Uzaktan` / `Hibrit` / `Ofiste` biçimine çevirir."""
        tokens = TechcareerScraper._extract_string_list(raw_work_places)
        if not tokens:
            return None

        models: List[str] = []
        seen: Set[str] = set()
        for token in tokens:
            for part in re.split(r"[,/|•:]+", token):
                raw_part = part.strip()
                if not raw_part:
                    continue
                mapped = WORK_MODEL_MAP.get(_tr_lower(raw_part)) or WORK_MODEL_MAP.get(raw_part.lower())
                if mapped and mapped not in seen:
                    seen.add(mapped)
                    models.append(mapped)

        return " / ".join(models) if models else None

    @staticmethod
    def _normalize_job_type(raw_type_of_works: Any, title: Optional[str] = None) -> Optional[str]:
        """
        `typeOfWorks` alanını standart `job_type` değerine çevirir.
        Eşleşme yoksa başlığa göre `Stajyer` veya `Yeni Mezun / Junior` varsayılanı döner.
        """
        tokens = TechcareerScraper._extract_string_list(raw_type_of_works)
        mapped_list: List[str] = []
        for token in tokens:
            tr_low = _tr_lower(token)
            ascii_low = token.lower()
            mapped = JOB_TYPE_MAP.get(tr_low) or JOB_TYPE_MAP.get(ascii_low)
            if not mapped:
                for key, val in JOB_TYPE_MAP.items():
                    if key in tr_low or key in ascii_low:
                        mapped = val
                        break
            if mapped and mapped not in mapped_list:
                mapped_list.append(mapped)

        if "Stajyer" in mapped_list:
            return "Stajyer"
        if mapped_list:
            return mapped_list[0]

        if title:
            title_tr = _tr_lower(title)
            title_en = title.lower()
            if (
                "staj" in title_tr
                or re.search(r"\bintern(?:ship|s)?\b", title_en)
            ):
                return "Stajyer"
            if (
                _STUDENT_JUNIOR_CANDIDATE_RE.search(title_tr)
                or _STUDENT_JUNIOR_CANDIDATE_RE.search(title_en)
            ):
                return "Yeni Mezun / Junior"

        return None

    @staticmethod
    def _is_explicit_student_title(title: str) -> bool:
        """Başlıkta açıkça staj / intern / trainee / öğrenci / yeni mezun geçiyor mu?"""
        return bool(
            _EXPLICIT_STUDENT_OVERRIDE_RE.search(_tr_lower(title))
            or _EXPLICIT_STUDENT_OVERRIDE_RE.search(title.lower())
        )

    @staticmethod
    def _is_only_internship_title(title: str) -> bool:
        """`only_internships=True` için sıkı staj/intern/öğrenci/trainee başlık kontrolü."""
        return bool(
            _ONLY_INTERNSHIP_RE.search(_tr_lower(title))
            or _ONLY_INTERNSHIP_RE.search(title.lower())
        )

    @classmethod
    def _passes_title_prefilter(cls, title: str, only_internships: bool = False) -> bool:
        """
        Liste başlığına göre deneyimli rolleri eler ve öğrenci/junior adaylarını tutar.
        `only_internships=True` ise yalnızca staj/intern/öğrenci/trainee başlıkları geçer.
        """
        if not title or not title.strip():
            return False

        title_tr = _tr_lower(title)
        title_en = title.lower()
        explicit_student = cls._is_explicit_student_title(title)

        if not explicit_student and (
            _EXPERIENCED_BLOCKLIST_RE.search(title_tr)
            or _EXPERIENCED_BLOCKLIST_RE.search(title_en)
        ):
            return False

        if only_internships:
            return cls._is_only_internship_title(title)

        return bool(
            _STUDENT_JUNIOR_CANDIDATE_RE.search(title_tr)
            or _STUDENT_JUNIOR_CANDIDATE_RE.search(title_en)
        )

    @classmethod
    def _is_experience_rejected(cls, raw_years_of_experience: Any, title: str) -> bool:
        """
        Detay sayfasındaki `head.yearsOfExperiences` alanına göre 2+/3+/5+ yıl deneyim
        isteyen ilanları eler (başlık açıkça staj/intern/trainee/öğrenci/yeni mezun değilse).
        """
        if cls._is_explicit_student_title(title):
            return False

        years_list = cls._extract_string_list(raw_years_of_experience)
        if not years_list:
            return False

        # Giriş seviyesi/deneyimsiz ibaresi varsa rolü tut
        for item in years_list:
            item_tr = _tr_lower(item)
            if _ENTRY_LEVEL_EXPERIENCE_RE.search(item_tr) or _ENTRY_LEVEL_EXPERIENCE_RE.search(item.lower()):
                return False

        # İlk sayı >= 2 ise (ör. "2-4 Yıl", "3-5 Yıl", "5+ Yıl") ele
        for item in years_list:
            match = re.search(r"(\d+)", item)
            if match and int(match.group(1)) >= 2:
                return True

        return False

    def _parse_listing_item(self, item: Dict[str, Any]) -> Optional[RawJobListing]:
        """Tek bir `initialJobList.jobListItems` öğesinden temel `RawJobListing` oluşturur."""
        if not isinstance(item, dict):
            return None

        title = self._clean_str(item.get("title"))
        job_url = self._build_job_url(item.get("slug"))
        if not title or not job_url:
            return None

        owner = item.get("owner") if isinstance(item.get("owner"), dict) else {}
        company_name = self._clean_str(owner.get("name")) or "Bilinmiyor"
        company_logo_url = self._validate_logo_url(owner.get("logo"))

        location_str, all_locations = self._normalize_locations(
            item.get("location"),
            item.get("otherLocations"),
        )
        work_model = self._normalize_work_model(item.get("workPlaces"))
        job_type = self._normalize_job_type(item.get("typeOfWorks"), title=title)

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
                source_platform=self.platform_name,
            )
        except ValidationError as e:
            logger.debug(f"[{self.platform_name}] İlan kartı doğrulama hatası ({job_url}): {e}")
            return None

    def _parse_listing_page(
        self,
        page_html: str,
    ) -> Tuple[Optional[List[Dict[str, Any]]], Optional[int]]:
        """
        Liste sayfası HTML'inden `(jobListItems, pageCount)` çiftini döndürür.
        `__NEXT_DATA__` veya `initialJobList` bulunamazsa `(None, None)` döner.
        """
        next_data = self._extract_next_data(page_html)
        if not next_data:
            return None, None

        page_props = (next_data.get("props") or {}).get("pageProps")
        if not isinstance(page_props, dict):
            return None, None

        initial_job_list = page_props.get("initialJobList")
        if not isinstance(initial_job_list, dict):
            return None, None

        items = initial_job_list.get("jobListItems")
        if not isinstance(items, list):
            return None, None

        pagination = initial_job_list.get("pagination")
        page_count: Optional[int] = None
        if isinstance(pagination, dict):
            raw_pc = pagination.get("pageCount")
            try:
                parsed_pc = int(raw_pc)
                if parsed_pc > 0:
                    page_count = parsed_pc
            except (TypeError, ValueError):
                page_count = None

        return items, page_count

    def _parse_detail_page(
        self,
        detail_html: str,
        base_job: RawJobListing,
    ) -> Optional[RawJobListing]:
        """
        Detay sayfasındaki `initialJobDetail` verisiyle ilanı zenginleştirir.
        Deneyim yılı veya başlık filtresini geçemezse `None` döndürür.
        """
        next_data = self._extract_next_data(detail_html)
        if not next_data:
            return base_job

        page_props = (next_data.get("props") or {}).get("pageProps")
        if not isinstance(page_props, dict):
            return base_job

        detail = page_props.get("jobDetail") or page_props.get("initialJobDetail")
        if not isinstance(detail, dict):
            return base_job

        head = detail.get("head") if isinstance(detail.get("head"), dict) else {}
        content = detail.get("content") if isinstance(detail.get("content"), dict) else {}

        title = self._clean_str(head.get("title") or detail.get("title")) or base_job.title

        # Detay başlığı güncellendiyse başlık filtresini yeniden uygula
        if not self._passes_title_prefilter(title, only_internships=self.only_internships):
            logger.debug(
                f"[{self.platform_name}] Detay başlık filtresi ile elendi: {title}"
            )
            return None

        # Deneyim yılı post-filtresi
        if self._is_experience_rejected(head.get("yearsOfExperiences"), title):
            logger.debug(
                f"[{self.platform_name}] Deneyim yılı filtresi ile elendi ({head.get('yearsOfExperiences')}): {title}"
            )
            return None

        company = head.get("company") if isinstance(head.get("company"), dict) else {}
        company_name = self._clean_str(company.get("name")) or base_job.company_name
        company_logo_url = self._validate_logo_url(company.get("logo")) or base_job.company_logo_url

        published_at = self._normalize_date(head.get("startDate")) or base_job.published_at
        application_deadline = self._normalize_date(head.get("endDate")) or base_job.application_deadline

        work_model = self._normalize_work_model(head.get("workPlaces")) or base_job.work_model
        job_type = self._normalize_job_type(head.get("typeOfWorks"), title=title) or base_job.job_type

        location_str, all_locations = self._normalize_locations(
            head.get("location"),
            head.get("otherLocations"),
        )
        if not location_str:
            location_str = base_job.location
        if not all_locations:
            all_locations = list(base_job.all_locations)

        full_description = (
            self._clean_description_html(content.get("description"))
            or base_job.full_description
        )
        short_summary = (
            self._make_short_summary(full_description, max_length=220)
            or base_job.short_summary
        )

        departments = self._extract_string_list(content.get("educationDepartments"))
        source_department = ", ".join(departments) if departments else base_job.source_department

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
                    "full_description": full_description,
                    "short_summary": short_summary,
                    "source_department": source_department,
                }
            )
            return RawJobListing.model_validate(payload)
        except ValidationError as e:
            logger.debug(
                f"[{self.platform_name}] Detay doğrulama hatası ({base_job.job_url}): {e}"
            )
            return base_job

    def scrape(self) -> List[RawJobListing]:
        """Techcareer.net ilanlarını sayfa sayfa tarar, filtreler ve döndürür."""
        candidates: List[RawJobListing] = []
        seen_raw_urls: Set[str] = set()
        seen_candidate_urls: Set[str] = set()
        had_fetch_or_parse_error = False
        self.last_scrape_completed = False

        page_limit = self.max_pages if self.max_pages is not None else self.SAFETY_MAX_PAGES
        page_num = 1
        known_skipped = 0
        filtered_out_title = 0

        try:
            while page_num <= page_limit:
                url = self._page_url(self.base_url, page_num)
                logger.info(f"[{self.platform_name}] Sayfa {page_num} taranıyor...")
                page_html = self.fetch_page(url)
                if not page_html:
                    had_fetch_or_parse_error = True
                    logger.warning(
                        f"[{self.platform_name}] Sayfa {page_num} indirilemedi; tarama kısmi kaldı."
                    )
                    break

                items, page_count = self._parse_listing_page(page_html)
                if items is None:
                    had_fetch_or_parse_error = True
                    logger.warning(
                        f"[{self.platform_name}] Sayfa {page_num} içinde initialJobList bulunamadı; "
                        "tarama kısmi işaretlendi."
                    )
                    break

                if not items:
                    if page_num == 1:
                        had_fetch_or_parse_error = True
                        logger.warning(
                            f"[{self.platform_name}] Sayfa 1 boş döndü; tarama kısmi işaretlendi."
                        )
                    else:
                        logger.info(
                            f"[{self.platform_name}] Sayfa {page_num} boş döndü; sayfalama sonlandırıldı."
                        )
                    break

                new_raw_on_page = 0
                added_candidates = 0
                for raw_item in items:
                    if not isinstance(raw_item, dict):
                        continue
                    item_url = self._build_job_url(raw_item.get("slug"))
                    if not item_url:
                        continue

                    if item_url in seen_raw_urls:
                        continue
                    seen_raw_urls.add(item_url)
                    new_raw_on_page += 1

                    title = self._clean_str(raw_item.get("title")) or ""
                    if not self._passes_title_prefilter(title, only_internships=self.only_internships):
                        filtered_out_title += 1
                        continue

                    if self.known_urls is not None and item_url in self.known_urls:
                        known_skipped += 1
                        continue

                    base_job = self._parse_listing_item(raw_item)
                    if not base_job:
                        continue

                    url_key = str(base_job.job_url)
                    if url_key not in seen_candidate_urls:
                        seen_candidate_urls.add(url_key)
                        candidates.append(base_job)
                        added_candidates += 1

                logger.info(
                    f"[{self.platform_name}] Sayfa {page_num} tamamlandı: "
                    f"{new_raw_on_page} benzersiz ilan tarandı, {added_candidates} aday eklendi "
                    f"(toplam aday: {len(candidates)})."
                )

                if new_raw_on_page == 0:
                    logger.info(
                        f"[{self.platform_name}] Sayfa {page_num} yeni ilan içermiyor; "
                        "sayfalama sonlandırıldı."
                    )
                    break

                if page_count is not None and page_num >= page_count:
                    logger.info(
                        f"[{self.platform_name}] Son sayfaya ulaşıldı ({page_num}/{page_count})."
                    )
                    break

                page_num += 1
                if page_num <= page_limit and self.request_delay > 0:
                    time.sleep(self.request_delay)

            self.last_scrape_completed = not had_fetch_or_parse_error

            if self.known_urls is not None:
                logger.info(
                    f"[{self.platform_name}] Hızlı kontrol: {len(candidates)} yepyeni aday "
                    f"({known_skipped} kayıtlı ilan atlandı, {filtered_out_title} deneyimli ilan elendi)."
                )
            else:
                logger.info(
                    f"[{self.platform_name}] Ön filtre özeti: {len(candidates)} aday seçildi "
                    f"({filtered_out_title} deneyimli ilan elendi)."
                )

            results: List[RawJobListing] = []
            if self.fetch_details and candidates:
                logger.info(
                    f"[{self.platform_name}] {len(candidates)} adayın detay sayfaları okunuyor..."
                )
                for idx, job in enumerate(candidates, start=1):
                    detail_html = self.fetch_page(str(job.job_url))
                    if detail_html:
                        enriched = self._parse_detail_page(detail_html, job)
                    else:
                        enriched = job

                    if enriched is not None:
                        results.append(enriched)

                    if idx % 10 == 0 or idx == len(candidates):
                        logger.info(
                            f"[{self.platform_name}] Detay tarama ilerlemesi: {idx}/{len(candidates)}"
                        )

                    if idx < len(candidates) and self.request_delay > 0:
                        time.sleep(self.request_delay)
            else:
                results = candidates
        finally:
            self.close()

        logger.success(
            f"[{self.platform_name}] Tarama bitti! Toplam {len(results)} uygun ilan toplandı."
        )
        return results
