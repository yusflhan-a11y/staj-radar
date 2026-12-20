import html
import json
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Tag
from loguru import logger
from pydantic import ValidationError

from src.models.job import RawJobListing
from src.scrapers.base_scraper import BaseScraper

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

# Koç Topluluğu şirket slug normalizasyonu (card/detail şirketi bulamazsa fallback)
_KOC_COMPANY_SLUG_MAP: Dict[str, str] = {
    "arcelik": "Arçelik",
    "arçelik": "Arçelik",
    "beko": "Beko",
    "fordotosan": "Ford Otosan",
    "ford-otosan": "Ford Otosan",
    "tofas": "Tofaş",
    "tofaş": "Tofaş",
    "tupras": "Tüpraş",
    "tüpraş": "Tüpraş",
    "aygaz": "Aygaz",
    "opet": "Opet",
    "entek": "Entek",
    "otokoc": "Otokoç",
    "otokoç": "Otokoç",
    "otokar": "Otokar",
    "turktraktor": "TürkTraktör",
    "turk-traktor": "TürkTraktör",
    "yapikredi": "Yapı Kredi",
    "yapi-kredi": "Yapı Kredi",
    "kocfinans": "Koçfinans",
    "kocsistem": "KoçSistem",
    "koc-sistem": "KoçSistem",
    "kocdigital": "KoçDigital",
    "koc-digital": "KoçDigital",
    "koc": "Koç Holding",
    "koc-holding": "Koç Holding",
    "kocholding": "Koç Holding",
    "koc-universitesi": "Koç Üniversitesi",
    "koc-healthcare": "Koç Healthcare",
    "amerikan-hastanesi": "Amerikan Hastanesi",
    "divan": "Divan",
    "setur": "Setur",
    "zer": "Zer",
    "token": "Token Finansal Teknolojiler",
    "tat": "Tat Gıda",
    "düzey": "Düzey",
    "duzey": "Düzey",
    "wat": "WAT Motor",
    "ram": "RAM",
    "ing": "ING",
    "koczer": "KoçZer",
    "inventram": "Inventram",
    "bilkom": "Bilkom",
    "tanoto": "Tan Oto",
}

# Öğrenci / staj / yeni mezun / junior başlık kalıbı
_STUDENT_JUNIOR_INCLUDE_RE = re.compile(
    r"(?:"
    r"staj|"
    r"(?<![a-zçğıöşü])intern(?:ship|s)?(?![a-zçğıöşü])|"
    r"trainee|"
    r"öğrenci|"
    r"yeni\s+mezun|"
    r"(?<![a-zçğıöşü])junior(?![a-zçğıöşü])|"
    r"(?<![a-zçğıöşü])jr\.(?![a-zçğıöşü])|"
    r"(?<![a-zçğıöşü])jr(?![a-zçğıöşü])|"
    r"uzman\s+yardımcısı|"
    r"müfettiş\s+yardımcısı|"
    r"genç\s+yetenek|"
    r"(?<![a-zçğıöşü])mt(?![a-zçğıöşü])|"
    r"management\s+trainee|"
    r"(?<![a-zçğıöşü])aday(?:ı)?(?![a-zçğıöşü])|"
    r"working\s+student|"
    r"yetiştirilmek"
    r")",
    re.IGNORECASE,
)

# `only_internships=True` iken yalnızca doğrudan staj / öğrenci rolleri
_ONLY_INTERNSHIP_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|öğrenci|trainee|working\s+student)",
    re.IGNORECASE,
)

# Deneyimli / yönetici rol elemesi
_EXPERIENCED_BLOCKLIST_RE = re.compile(
    r"(?<![a-zçğıöşü])(?:"
    r"senior|"
    r"sr\.(?![a-zçğıöşü])|"
    r"kıdemli|"
    r"team\s+leader|"
    r"lead|"
    r"manager|"
    r"müdür(?:ü)?|"
    r"director|"
    r"direktör(?:ü)?|"
    r"executive|"
    r"yönetici(?:si)?|"
    r"principal|"
    r"architect|"
    r"mimar(?:ı)?"
    r")(?![a-zçğıöşü])",
    re.IGNORECASE,
)

_SPECIALIST_RE = re.compile(
    r"(?<![a-zçğıöşü])specialist(?![a-zçğıöşü])",
    re.IGNORECASE,
)

_SPECIALIST_ALLOWED_MODIFIER_RE = re.compile(
    r"(?:assistant|yardımcısı|staj|\bintern(?:ship|s)?\b|öğrenci|yeni\s+mezun)",
    re.IGNORECASE,
)

# Kara listeyi açıkça aşan öğrenci / yeni mezun sinyalleri
_EXPLICIT_STUDENT_OVERRIDE_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|öğrenci|yeni\s+mezun)",
    re.IGNORECASE,
)

# `/jobAd/{slug}/{uuid}` yolu (liste sayfası `/jobAd/list` hariç)
_JOB_AD_PATH_RE = re.compile(
    r"^/jobAd/([^/]+)/([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})/?$",
    re.IGNORECASE,
)

# Genel buton / gürültü metinleri
_CTA_NOISE_RE = re.compile(
    r"^(?:başvur|hemen\s+başvur|detay(?:lar)?|incele|ilana\s+git|apply(?:\s+now)?|kaydet|paylaş|geri\s+dön)$",
    re.IGNORECASE,
)

# Generic H1 ifadeleri (kart başlığının üzerine yazılmasın)
_GENERIC_H1_RE = re.compile(
    r"^(?:koç\s+kariyerim|ilan\s+detay(?:ı|ları)?|açık\s+pozisyonlar|iş\s+ilanları)$",
    re.IGNORECASE,
)


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


class KocKariyerimScraper(BaseScraper):
    """
    Koç Kariyerim (kockariyerim.com) üzerindeki staj, yeni mezun, uzman yardımcısı
    ve genç yetenek ilanlarını toplayan scraper.

    Her zaman resmi `jobAdWorkingStatuses=4` (Staj) filtresini tarar;
    `only_internships=False` iken `yeni mezun` ve `uzman yardımcısı` aramalarını
    da ekleyerek `/jobAd/{slug}/{uuid}` kanonik URL üzerinden tekilleştirir.
    """

    SAFETY_MAX_PAGES = 20
    INTERNSHIP_LIST_URL = "https://www.kockariyerim.com/jobAd/list?jobAdWorkingStatuses=4"
    NEW_GRAD_LIST_URL = "https://www.kockariyerim.com/jobAd/list?search=yeni+mezun"
    ASSISTANT_LIST_URL = (
        "https://www.kockariyerim.com/jobAd/list?search=uzman+yard%C4%B1mc%C4%B1s%C4%B1"
    )

    def __init__(
        self,
        max_pages: Optional[int] = 2,
        only_internships: bool = False,
        fetch_details: bool = True,
        request_delay: float = 0.5,
        known_urls: Optional[Set[str]] = None,
    ):
        super().__init__(
            platform_name="Koç Kariyerim",
            base_url="https://www.kockariyerim.com",
        )
        self.max_pages = max_pages
        self.only_internships = only_internships
        self.fetch_details = fetch_details
        self.request_delay = request_delay
        self.known_urls = known_urls
        self.last_scrape_completed: bool = False
        self.headers.update(
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": self.INTERNSHIP_LIST_URL,
            }
        )

    @staticmethod
    def _clean_str(value: Any) -> Optional[str]:
        """HTML entity ve fazla boşlukları temizler."""
        if not value or not isinstance(value, str):
            return None
        unescaped = html.unescape(value)
        cleaned = " ".join(unescaped.split()).strip()
        return cleaned or None

    def _query_base_urls(self) -> List[str]:
        """`only_internships` bayrağına göre sorgulanacak liste URL'lerini döndürür."""
        urls = [self.INTERNSHIP_LIST_URL]
        if not self.only_internships:
            urls.extend([self.NEW_GRAD_LIST_URL, self.ASSISTANT_LIST_URL])
        return urls

    @staticmethod
    def _paginated_url(query_base_url: str, page_num: int) -> str:
        """Sayfa numarasına göre `&pageIndex=` parametreli URL üretir."""
        if page_num <= 1:
            return query_base_url
        sep = "&" if "?" in query_base_url else "?"
        return f"{query_base_url}{sep}pageIndex={page_num}"

    def _canonicalize_job_url(self, raw_href: Optional[str]) -> Optional[Tuple[str, str]]:
        """
        `/jobAd/{slug}/{uuid}` bağlantısını `(canonical_url, slug)` çiftine dönüştürür.
        `/jobAd/list` ve dış bağlantıları reddeder.
        """
        if not raw_href or not isinstance(raw_href, str):
            return None
        href = html.unescape(raw_href).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            return None

        absolute = urljoin(self.base_url, href)
        parts = urlsplit(absolute)
        if parts.scheme not in ("http", "https"):
            return None
        if "kockariyerim.com" not in parts.netloc.lower():
            return None
        if parts.path.lower().rstrip("/") == "/jobad/list":
            return None

        match = _JOB_AD_PATH_RE.match(parts.path)
        if not match:
            return None

        slug = match.group(1)
        uuid = match.group(2).lower()
        canonical = f"{self.base_url}/jobAd/{slug}/{uuid}"
        return canonical, slug

    @staticmethod
    def _company_from_slug(slug: str) -> str:
        """
        URL slug'ından okunabilir Koç şirketi adı üretir
        (örn: `arCelik-yazilim-stajyeri` -> `Arçelik`, `ford-otosan-...` -> `Ford Otosan`).
        """
        if not slug:
            return "Koç Topluluğu"

        lowered_slug = _tr_lower(slug)
        # Önce çok kelimeli bilinen şirket öneklerini kontrol et
        for key in sorted(_KOC_COMPANY_SLUG_MAP.keys(), key=len, reverse=True):
            if lowered_slug == key or lowered_slug.startswith(key + "-"):
                return _KOC_COMPANY_SLUG_MAP[key]

        first_token = re.split(r"[-_]+", slug.strip())[0]
        if not first_token:
            return "Koç Topluluğu"

        token_lower = _tr_lower(first_token)
        if token_lower in _KOC_COMPANY_SLUG_MAP:
            return _KOC_COMPANY_SLUG_MAP[token_lower]

        # camelCase bölünmesi (ör. `kocSistem` -> `Koç Sistem`)
        split_camel = re.sub(r"([a-zçğıöşü])([A-ZÇĞİÖŞÜ])", r"\1 \2", first_token)
        words = [w.capitalize() for w in split_camel.split() if w]
        return " ".join(words) if words else "Koç Topluluğu"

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

        cleaned = re.sub(
            r"\s*[/,]\s*(?:türkiye|turkiye|turkey)\s*$",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip(" -–,/")
        if not cleaned:
            return None, None

        lowered = _tr_lower(cleaned)
        if "tüm türkiye" in lowered or lowered in (
            "türkiye",
            "turkiye",
            "turkey",
            "türkiye geneli",
        ):
            return "Tüm Türkiye", None

        if "istanbul" in lowered and ("anadolu" in lowered or "asya" in lowered):
            return "İstanbul (Anadolu)", "İstanbul"
        if "istanbul" in lowered and ("avrupa" in lowered or "avr" in lowered):
            return "İstanbul (Avrupa)", "İstanbul"

        base_city = re.sub(r"\([^)]*\)", "", cleaned).strip(" -–,/")
        if _tr_lower(base_city) == "istanbul":
            base_city = "İstanbul"
        if _tr_lower(cleaned) == "istanbul":
            cleaned = "İstanbul"
        return cleaned, (base_city or cleaned)

    @classmethod
    def _normalize_locations(
        cls,
        raw_locations: List[str],
    ) -> Tuple[Optional[str], List[str]]:
        """Ham lokasyon listesini `(location, all_locations)` biçimine normalize eder."""
        if not raw_locations:
            return None, []

        display_parts: List[str] = []
        seen_display: Set[str] = set()
        cities: List[str] = []
        seen_cities: Set[str] = set()
        is_nationwide = False

        for item in raw_locations:
            cleaned_item = cls._clean_str(item)
            if not cleaned_item:
                continue
            no_country = re.sub(
                r"\s*[/,]\s*(?:türkiye|turkiye|turkey)\s*$",
                "",
                cleaned_item,
                flags=re.IGNORECASE,
            ).strip(" -–,/")
            if not no_country:
                continue

            segments = re.split(r"[;|]+", no_country)
            for seg in segments:
                sub_parts = [s.strip() for s in seg.split(",") if s.strip()]
                for sub in sub_parts:
                    display_name, base_city = cls._normalize_city_part(sub)
                    if not display_name:
                        continue
                    if display_name == "Tüm Türkiye":
                        is_nationwide = True
                        continue
                    d_key = _tr_lower(display_name)
                    if d_key not in seen_display:
                        seen_display.add(d_key)
                        display_parts.append(display_name)
                    if base_city:
                        c_key = _tr_lower(base_city)
                        if c_key not in seen_cities:
                            seen_cities.add(c_key)
                            cities.append(base_city)

        if not display_parts and is_nationwide:
            return "Tüm Türkiye", []
        if not display_parts:
            return None, []

        return ", ".join(display_parts), cities

    @staticmethod
    def _normalize_date(raw_value: Any) -> Optional[str]:
        """Tarih değerini `DD.MM.YYYY` biçimine normalize eder."""
        if not raw_value or not isinstance(raw_value, str):
            return None
        text = " ".join(html.unescape(raw_value).split()).strip()
        if not text or _tr_lower(text) in _DATE_PLACEHOLDERS:
            return None

        # ISO: YYYY-MM-DD
        m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 1 <= mo <= 12 and 1 <= d <= 31:
                return f"{d:02d}.{mo:02d}.{y:04d}"

        # DD.MM.YYYY / DD/MM/YYYY / DD-MM-YYYY
        m = re.search(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?!\d)", text)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 1 <= mo <= 12 and 1 <= d <= 31:
                return f"{d:02d}.{mo:02d}.{y:04d}"

        # Türkçe ay adı: "20 Aralık 2026"
        lowered = _tr_lower(text)
        m = re.search(r"(?<!\d)(\d{1,2})\s+([a-zçğıöşü]+)\s+(\d{4})(?!\d)", lowered)
        if m:
            d, month_str, y = int(m.group(1)), m.group(2), int(m.group(3))
            mo = _TR_MONTH_MAP.get(month_str)
            if mo and 1 <= d <= 31:
                return f"{d:02d}.{mo:02d}.{y:04d}"

        return None

    @staticmethod
    def _detect_work_model(text: Optional[str]) -> Optional[str]:
        """Metinden Uzaktan / Hibrit / Ofiste bilgisini algılar."""
        if not text:
            return None
        lowered = _tr_lower(text)
        if re.search(r"\b(?:uzaktan|remote|evden\s+çalışma|home\s*office)\b", lowered):
            return "Uzaktan"
        if re.search(r"\b(?:hibrit|hybrid|karma\s+çalışma)\b", lowered):
            return "Hibrit"
        if re.search(r"\b(?:ofiste|ofisten|iş\s*yerinde|yerinde|on[\s-]?site|in[\s-]?office)\b", lowered):
            return "Ofiste"
        return None

    @staticmethod
    def _detect_job_type_and_level(
        title: str,
        hint_text: Optional[str] = None,
    ) -> Tuple[str, str]:
        """Başlık ve detay ipucundan `(job_type, candidate_level)` çiftini belirler."""
        lowered_title = _tr_lower(title)
        lowered_hint = _tr_lower(hint_text or "")

        if re.search(r"(?:staj|\bintern(?:ship|s)?\b|working\s+student|öğrenci)", lowered_title):
            return "Stajyer", "Stajyer"
        if re.search(r"(?:genç\s+yetenek|trainee|\bmt\b|management\s+trainee|aday)", lowered_title):
            return "Genç Yetenek Programı", "Genç Yetenek / Program"
        if re.search(r"(?:yarı\s+zamanlı|part[\s-]?time)", lowered_hint):
            return "Yarı Zamanlı", "Stajyer"
        if re.search(r"\bstaj(?:yer)?\b|\bintern(?:ship)?\b", lowered_hint):
            return "Stajyer", "Stajyer"
        return "Tam Zamanlı", "Mezun / Çalışan"

    @staticmethod
    def _clean_description_html(raw_desc: Any) -> Optional[str]:
        """HTML entity ve etiketlerini temizleyerek düz metin açıklaması üretir."""
        if not raw_desc or not isinstance(raw_desc, str):
            return None
        unescaped = html.unescape(raw_desc)
        if "&lt;" in unescaped or "&gt;" in unescaped:
            unescaped = html.unescape(unescaped)
        soup = BeautifulSoup(unescaped, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        lines = [
            " ".join(line.split())
            for line in soup.get_text("\n").splitlines()
            if line.strip()
        ]
        cleaned = "\n".join(lines).strip()
        return cleaned or None

    @staticmethod
    def _make_short_summary(full_text: Optional[str], max_length: int = 220) -> Optional[str]:
        """Tam açıklamadan kelime bölmeden 1–2 cümlelik özet çıkarır."""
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

    def _validate_logo_url(self, raw_logo: Any) -> Optional[str]:
        """Yalnızca geçerli http(s) logo URL'si döndürür (`data:` URL'lerini reddeder)."""
        candidate: Optional[str] = None
        if isinstance(raw_logo, str):
            candidate = raw_logo.strip()
        elif isinstance(raw_logo, dict):
            val = raw_logo.get("url") or raw_logo.get("src")
            if isinstance(val, str):
                candidate = val.strip()
        if not candidate or candidate.startswith("data:"):
            return None
        if candidate.startswith("/"):
            candidate = urljoin(self.base_url, candidate)
        if not candidate.startswith(("http://", "https://")):
            return None
        return candidate

    def _is_eligible_title(self, title: str) -> bool:
        """
        Sıkı öğrenci / stajyer / yeni mezun / junior başlık filtresi uygular.
        Deneyimli/yönetici rollerini ve tek başına `specialist` başlıklarını eler.
        """
        cleaned = self._clean_str(title)
        if not cleaned:
            return False
        lowered = _tr_lower(cleaned)

        if not _STUDENT_JUNIOR_INCLUDE_RE.search(lowered):
            return False

        has_override = bool(_EXPLICIT_STUDENT_OVERRIDE_RE.search(lowered))

        if _EXPERIENCED_BLOCKLIST_RE.search(lowered) and not has_override:
            return False

        if _SPECIALIST_RE.search(lowered) and not _SPECIALIST_ALLOWED_MODIFIER_RE.search(lowered):
            return False

        if self.only_internships and not _ONLY_INTERNSHIP_RE.search(lowered):
            return False

        return True

    def _find_card_container(self, anchor: Tag, canonical_url: str) -> Tag:
        """Yalnızca bu ilanı barındıran en uygun kart HTML kapsayıcısını bulur."""
        best = anchor
        current = anchor.parent if isinstance(anchor.parent, Tag) else None
        depth = 0

        while current is not None and depth < 4:
            if current.name in ("body", "html", "main"):
                break
            links = current.find_all("a", href=True)
            distinct_jobs = set()
            for a in links:
                parsed = self._canonicalize_job_url(a.get("href"))
                if parsed:
                    distinct_jobs.add(parsed[0])
            if distinct_jobs == {canonical_url}:
                text_len = len(" ".join(current.stripped_strings))
                if text_len <= 500:
                    best = current
                current = current.parent if isinstance(current.parent, Tag) else None
                depth += 1
            else:
                break

        return best

    def _extract_card_fields(
        self,
        card: Tag,
        anchor: Tag,
        slug: str,
    ) -> Dict[str, Any]:
        """Liste kartından başlık, şirket, lokasyon, çalışma modeli ve logo çıkarır."""
        title: Optional[str] = None
        for tag_name in ("h2", "h3", "h4", "strong"):
            node = card.find(tag_name)
            if node:
                candidate = self._clean_str(node.get_text(" ", strip=True))
                if candidate and not _CTA_NOISE_RE.match(_tr_lower(candidate)):
                    title = candidate
                    break

        if not title:
            anchor_text = self._clean_str(anchor.get_text(" ", strip=True))
            if anchor_text and not _CTA_NOISE_RE.match(_tr_lower(anchor_text)):
                title = anchor_text

        # Sınıf/veri özniteliklerinden şirket ve lokasyon yakalama
        company_name: Optional[str] = None
        for selector in (
            "[class*='company']",
            "[class*='firma']",
            "[class*='brand']",
            "[data-company]",
        ):
            node = card.select_one(selector)
            if node:
                candidate = self._clean_str(
                    node.get("data-company") or node.get_text(" ", strip=True)
                )
                if candidate and candidate != title:
                    company_name = candidate
                    break

        raw_locations: List[str] = []
        for selector in (
            "[class*='location']",
            "[class*='city']",
            "[class*='sehir']",
            "[class*='konum']",
            "[data-location]",
        ):
            for node in card.select(selector):
                candidate = self._clean_str(
                    node.get("data-location") or node.get_text(" ", strip=True)
                )
                if candidate:
                    raw_locations.append(candidate)

        # Seçici bulunamazsa satır bazlı çıkarım
        lines = [
            cleaned
            for raw in card.stripped_strings
            if (cleaned := self._clean_str(raw)) and not _CTA_NOISE_RE.match(_tr_lower(cleaned))
        ]
        if not title and lines:
            title = lines[0]

        if not raw_locations:
            for line in lines:
                if line == title or line == company_name:
                    continue
                lowered = _tr_lower(line)
                if any(
                    kw in lowered
                    for kw in (
                        "istanbul",
                        "ankara",
                        "izmir",
                        "bursa",
                        "kocaeli",
                        "eskişehir",
                        "antalya",
                        "adana",
                        "türkiye",
                        "tüm türkiye",
                    )
                ):
                    raw_locations.append(line)

        if not company_name:
            company_name = self._company_from_slug(slug)

        logo_url: Optional[str] = None
        img = card.find("img")
        if img and isinstance(img, Tag):
            logo_url = self._validate_logo_url(img.get("src") or img.get("data-src"))

        card_text = " ".join(lines)
        work_model = self._detect_work_model(card_text)

        return {
            "title": title,
            "company_name": company_name,
            "raw_locations": raw_locations,
            "work_model": work_model,
            "logo_url": logo_url,
            "card_text": card_text,
        }

    def _parse_listing_page(self, page_html: str) -> List[Dict[str, Any]]:
        """Liste HTML'indeki tüm tekil `/jobAd/{slug}/{uuid}` kartlarını çıkarır."""
        soup = BeautifulSoup(page_html, "html.parser")
        seen_on_page: Set[str] = set()
        items: List[Dict[str, Any]] = []

        for anchor in soup.find_all("a", href=True):
            parsed = self._canonicalize_job_url(anchor.get("href"))
            if not parsed:
                continue
            canonical_url, slug = parsed
            if canonical_url in seen_on_page:
                continue
            seen_on_page.add(canonical_url)

            card = self._find_card_container(anchor, canonical_url)
            fields = self._extract_card_fields(card, anchor, slug)
            if not fields.get("title"):
                continue

            fields["url"] = canonical_url
            fields["slug"] = slug
            items.append(fields)

        return items

    def _build_listing_job(self, card: Dict[str, Any]) -> Optional[RawJobListing]:
        """Liste kartı sözlüğünden `RawJobListing` nesnesi oluşturur."""
        title = self._clean_str(card.get("title"))
        url = card.get("url")
        if not title or not url:
            return None

        company_name = self._clean_str(card.get("company_name")) or self._company_from_slug(
            card.get("slug") or ""
        )
        location, all_locations = self._normalize_locations(card.get("raw_locations") or [])
        job_type, candidate_level = self._detect_job_type_and_level(title, card.get("card_text"))
        work_model = card.get("work_model") or "Ofiste"
        logo_url = self._validate_logo_url(card.get("logo_url"))

        try:
            return RawJobListing(
                title=title,
                company_name=company_name,
                company_logo_url=logo_url,
                job_url=url,
                location=location,
                all_locations=all_locations,
                work_model=work_model,
                job_type=job_type,
                candidate_level=candidate_level,
                source_platform=self.platform_name,
            )
        except ValidationError as exc:
            logger.warning(f"[{self.platform_name}] Geçersiz ilan atlandı ({url}): {exc}")
            return None

    @staticmethod
    def _extract_job_posting_jsonld(soup: BeautifulSoup) -> Optional[Dict[str, Any]]:
        """HTML içindeki `JobPosting` JSON-LD nesnesini döndürür."""
        for script in soup.find_all("script", type="application/ld+json"):
            raw = script.string or script.get_text(strip=True)
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                continue

            stack: List[Any] = data if isinstance(data, list) else [data]
            while stack:
                node = stack.pop(0)
                if not isinstance(node, dict):
                    continue
                node_type = node.get("@type")
                if node_type == "JobPosting" or (
                    isinstance(node_type, list) and "JobPosting" in node_type
                ):
                    return node
                graph = node.get("@graph")
                if isinstance(graph, list):
                    stack.extend(graph)
        return None

    def _extract_jsonld_locations(self, jsonld: Dict[str, Any]) -> Tuple[Optional[str], List[str]]:
        """JSON-LD `jobLocation` verisini normalize eder."""
        raw_locs = jsonld.get("jobLocation")
        if not raw_locs:
            return None, []
        items = raw_locs if isinstance(raw_locs, list) else [raw_locs]
        collected: List[str] = []
        for item in items:
            if isinstance(item, str):
                collected.append(item)
            elif isinstance(item, dict):
                addr = item.get("address")
                if isinstance(addr, str):
                    collected.append(addr)
                elif isinstance(addr, dict):
                    parts = [
                        addr.get("addressLocality"),
                        addr.get("addressRegion"),
                        addr.get("addressCountry"),
                    ]
                    text = ", ".join(
                        p.strip() for p in parts if isinstance(p, str) and p.strip()
                    )
                    if text:
                        collected.append(text)
        return self._normalize_locations(collected)

    def _parse_detail_page(self, detail_html: str, base_job: RawJobListing) -> RawJobListing:
        """
        Detay sayfasından `h1`, şirket adı, açıklama, çalışma modeli, iş tipi,
        yayın/son başvuru tarihi, lokasyon ve logo alanlarını zenginleştirir.
        """
        soup = BeautifulSoup(detail_html, "html.parser")
        jsonld = self._extract_job_posting_jsonld(soup)

        title = base_job.title
        company_name = base_job.company_name
        location = base_job.location
        all_locations = list(base_job.all_locations)
        work_model = base_job.work_model
        job_type = base_job.job_type
        candidate_level = base_job.candidate_level
        full_description = base_job.full_description
        published_at = base_job.published_at
        application_deadline = base_job.application_deadline
        logo_url = str(base_job.company_logo_url) if base_job.company_logo_url else None

        # H1 başlık
        h1 = soup.find("h1")
        if h1:
            h1_text = self._clean_str(h1.get_text(" ", strip=True))
            if h1_text and not _GENERIC_H1_RE.match(_tr_lower(h1_text)):
                title = h1_text

        # JSON-LD öncelikli zenginleştirme
        if jsonld:
            j_title = self._clean_str(jsonld.get("title"))
            if j_title and not h1:
                title = j_title

            org = jsonld.get("hiringOrganization")
            if isinstance(org, dict):
                org_name = self._clean_str(org.get("name"))
                if org_name:
                    company_name = org_name
                org_logo = self._validate_logo_url(org.get("logo"))
                if org_logo:
                    logo_url = org_logo

            j_desc = self._clean_description_html(jsonld.get("description"))
            if j_desc:
                full_description = j_desc

            j_pub = self._normalize_date(jsonld.get("datePosted"))
            if j_pub:
                published_at = j_pub

            j_deadline = self._normalize_date(jsonld.get("validThrough"))
            if j_deadline:
                application_deadline = j_deadline

            j_loc, j_all_locs = self._extract_jsonld_locations(jsonld)
            if j_loc:
                location = j_loc
                all_locations = j_all_locs

            if jsonld.get("jobLocationType"):
                j_wm = self._detect_work_model(str(jsonld.get("jobLocationType")))
                if j_wm:
                    work_model = j_wm

        # HTML seçicilerinden şirket adı ve logo
        for selector in (
            "[class*='company-name']",
            "[class*='companyName']",
            "[class*='company']",
            "[class*='firma']",
            "[data-company]",
        ):
            node = soup.select_one(selector)
            if node:
                cand = self._clean_str(node.get("data-company") or node.get_text(" ", strip=True))
                if cand and cand != title and len(cand) <= 80:
                    company_name = cand
                    break

        if not logo_url:
            for selector in (
                "img[class*='company']",
                "img[class*='logo']",
                "[class*='company'] img",
                "[class*='logo'] img",
            ):
                img = soup.select_one(selector)
                if img and isinstance(img, Tag):
                    cand_logo = self._validate_logo_url(img.get("src") or img.get("data-src"))
                    if cand_logo:
                        logo_url = cand_logo
                        break

        # Lokasyon HTML seçicisi
        if not location:
            loc_candidates: List[str] = []
            for selector in (
                "[class*='location']",
                "[class*='city']",
                "[class*='konum']",
            ):
                for node in soup.select(selector):
                    cand = self._clean_str(node.get_text(" ", strip=True))
                    if cand and len(cand) <= 80:
                        loc_candidates.append(cand)
            if loc_candidates:
                parsed_loc, parsed_all = self._normalize_locations(loc_candidates)
                if parsed_loc:
                    location = parsed_loc
                    all_locations = parsed_all

        # Görünür gövde metni (açıklama, tarih, çalışma modeli, iş tipi)
        clean_soup = BeautifulSoup(detail_html, "html.parser")
        for tag in clean_soup(["script", "style", "noscript", "svg"]):
            tag.decompose()

        desc_container = None
        for selector in (
            "[class*='job-description']",
            "[class*='jobDescription']",
            "[class*='description']",
            "[class*='detail-content']",
            "[class*='content']",
            "main",
            "article",
        ):
            node = clean_soup.select_one(selector)
            if node and len(" ".join(node.stripped_strings)) >= 40:
                desc_container = node
                break

        page_root = clean_soup.find("main") or clean_soup.body or clean_soup
        page_text = "\n".join(
            " ".join(line.split())
            for line in page_root.get_text("\n").splitlines()
            if line.strip()
        )

        if not full_description and desc_container is not None:
            desc_text = "\n".join(
                " ".join(line.split())
                for line in desc_container.get_text("\n").splitlines()
                if line.strip()
            )
            if desc_text:
                full_description = desc_text

        if not published_at:
            m_pub = re.search(
                r"(?:yayın(?:lanma)?\s*tarihi|ilan\s*tarihi|güncellenme\s*tarihi|date\s+posted)\s*[:\-]?\s*([^\n|]{4,40})",
                page_text,
                flags=re.IGNORECASE,
            )
            if m_pub:
                published_at = self._normalize_date(m_pub.group(1))

        if not application_deadline:
            m_dl = re.search(
                r"(?:son\s+başvuru(?:\s+tarihi)?|bitiş\s+tarihi|application\s+deadline|closing\s+date)\s*[:\-]?\s*([^\n|]{4,40})",
                page_text,
                flags=re.IGNORECASE,
            )
            if m_dl:
                application_deadline = self._normalize_date(m_dl.group(1))

        detected_wm = self._detect_work_model(page_text)
        if detected_wm:
            work_model = detected_wm

        job_type, candidate_level = self._detect_job_type_and_level(title, page_text)
        short_summary = (
            self._make_short_summary(full_description)
            if full_description
            else base_job.short_summary
        )

        try:
            return RawJobListing(
                title=title,
                company_name=company_name,
                company_logo_url=logo_url,
                job_url=base_job.job_url,
                location=location,
                all_locations=all_locations,
                work_model=work_model or "Ofiste",
                job_type=job_type,
                candidate_level=candidate_level,
                short_summary=short_summary,
                full_description=full_description,
                published_at=published_at,
                application_deadline=application_deadline,
                source_department=base_job.source_department,
                department_category=base_job.department_category,
                eligible_departments=base_job.eligible_departments,
                source_platform=base_job.source_platform,
            )
        except ValidationError as exc:
            logger.warning(
                f"[{self.platform_name}] Detay doğrulama hatası ({base_job.job_url}): {exc}"
            )
            return base_job

    def scrape(self) -> List[RawJobListing]:
        """Koç Kariyerim sorgu listelerini ve (isteğe bağlı) detay sayfalarını tarar."""
        self.last_scrape_completed = False
        had_fetch_error = False
        global_seen_urls: Set[str] = set()
        candidates: List[RawJobListing] = []
        known_skipped = 0
        filtered_out = 0
        page_limit = self.max_pages if self.max_pages is not None else self.SAFETY_MAX_PAGES

        try:
            for query_base_url in self._query_base_urls():
                query_seen_urls: Set[str] = set()
                for page_num in range(1, page_limit + 1):
                    page_url = self._paginated_url(query_base_url, page_num)
                    page_html = self.fetch_page(page_url)
                    if not page_html:
                        had_fetch_error = True
                        break

                    cards = self._parse_listing_page(page_html)
                    new_on_page_for_query = 0

                    for card in cards:
                        url = card["url"]
                        if url in query_seen_urls:
                            continue
                        query_seen_urls.add(url)
                        new_on_page_for_query += 1

                        if url in global_seen_urls:
                            continue
                        global_seen_urls.add(url)

                        if not self._is_eligible_title(card["title"]):
                            filtered_out += 1
                            continue

                        if self.known_urls is not None and url in self.known_urls:
                            known_skipped += 1
                            continue

                        job = self._build_listing_job(card)
                        if job is not None:
                            candidates.append(job)

                    logger.info(
                        f"[{self.platform_name}] Sayfa {page_num} ({page_url}): "
                        f"{new_on_page_for_query} yeni /jobAd/ bağlantısı (toplam aday: {len(candidates)})."
                    )

                    if new_on_page_for_query == 0:
                        break

                    if page_num < page_limit and self.request_delay > 0:
                        time.sleep(self.request_delay)

            self.last_scrape_completed = not had_fetch_error
            logger.info(
                f"[{self.platform_name}] Ön filtre özeti: {len(candidates)} aday seçildi "
                f"({known_skipped} kayıtlı ilan atlandı, {filtered_out} uygun olmayan ilan elendi)."
            )

            results: List[RawJobListing] = []
            if self.fetch_details and candidates:
                for idx, job in enumerate(candidates, start=1):
                    detail_html = self.fetch_page(str(job.job_url))
                    if detail_html:
                        results.append(self._parse_detail_page(detail_html, job))
                    else:
                        results.append(job)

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
