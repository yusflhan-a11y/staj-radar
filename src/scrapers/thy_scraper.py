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

# THY ilanlarında öğrenci / stajyer / genç yetenek kapsamına giren anahtar kelimeler
_THY_STUDENT_INCLUDE_RE = re.compile(
    r"(?:"
    r"take[\s-]?off|"
    r"staj|"
    r"(?<![a-zçğıöşü])intern(?:ship|s)?(?![a-zçğıöşü])|"
    r"yeni\s+mezun|"
    r"öğrenci|"
    r"yarı\s+zamanlı\s+çalışma\s+programı|"
    r"apprentissage|"
    r"ausbildungsprogramm|"
    r"(?<![a-zçğıöşü])cadet(?![a-zçğıöşü])|"
    r"genç\s+yetenek|"
    r"trainee"
    r")",
    re.IGNORECASE,
)

# `only_internships=True` iken yalnızca doğrudan staj / öğrenci programlarını tut
_THY_ONLY_INTERNSHIP_RE = re.compile(
    r"(?:"
    r"staj|"
    r"(?<![a-zçğıöşü])intern(?:ship|s)?(?![a-zçğıöşü])|"
    r"take[\s-]?off\s*101|"
    r"yarı\s+zamanlı|"
    r"öğrenci|"
    r"apprentissage|"
    r"ausbildungsprogramm"
    r")",
    re.IGNORECASE,
)

# Stajyer job_type atanacak kalıplar
_THY_INTERN_JOB_TYPE_RE = re.compile(
    r"(?:"
    r"take[\s-]?off\s*101|"
    r"staj|"
    r"(?<![a-zçğıöşü])intern(?:ship|s)?(?![a-zçğıöşü])|"
    r"apprentissage|"
    r"ausbildungsprogramm"
    r")",
    re.IGNORECASE,
)

# Deneyimli / yönetici / ilgisiz rol elemesi
_THY_EXPERIENCED_BLOCKLIST_RE = re.compile(
    r"(?<![a-zçğıöşü])(?:"
    r"senior|"
    r"sr\.(?![a-zçğıöşü])|"
    r"kıdemli|"
    r"kaptan|"
    r"captain|"
    r"baş\s*pilot|"
    r"manager|"
    r"müdür(?:ü)?|"
    r"director|"
    r"direktör(?:ü)?|"
    r"team\s+lead|"
    r"head\s+of|"
    r"principal|"
    r"executive|"
    r"yönetici"
    r")(?![a-zçğıöşü])",
    re.IGNORECASE,
)

# Açıkça staj / öğrenci / Take-Off 101 olduğunu belirten (kara listeyi aşan) kalıp
_THY_EXPLICIT_STUDENT_OVERRIDE_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|take[\s-]?off\s*101|yarı\s+zamanlı\s+çalışma\s+programı|öğrenci|apprentissage|ausbildungsprogramm)",
    re.IGNORECASE,
)

# Generic CTA / buton metinleri (başlık seçiminde dışlanır)
_CTA_NOISE_RE = re.compile(
    r"^(?:detay(?:lar)?|başvur|hemen\s+başvur|incele|apply(?:\s+now)?|read\s+more|view\s+job|ilana\s+git|daha\s+fazla)$",
    re.IGNORECASE,
)

# Yaygın lokasyon göstergeleri (çoklu anchor satırlarını ayırmak için)
_KNOWN_LOCATION_KEYWORDS: Tuple[str, ...] = (
    "istanbul",
    "ankara",
    "izmir",
    "antalya",
    "bursa",
    "adana",
    "trabzon",
    "konya",
    "gaziantep",
    "kayseri",
    "samsun",
    "muğla",
    "bodrum",
    "dalaman",
    "eskişehir",
    "kocaeli",
    "sakarya",
    "türkiye",
    "turkiye",
    "turkey",
    "almanya",
    "germany",
    "fransa",
    "france",
    "avusturya",
    "austria",
    "hollanda",
    "netherlands",
    "ingiltere",
    "united kingdom",
    "belçika",
    "belgium",
    "isviçre",
    "switzerland",
    "italya",
    "italy",
    "ispanya",
    "spain",
    "abd",
    "usa",
)

# SPA shell placeholder ifadeleri
_SPA_SHELL_MARKERS: Tuple[str, ...] = (
    "you need to enable javascript",
    "enable javascript to run this app",
    "javascript is required",
    "loading...",
    "yükleniyor...",
)


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


class ThyScraper(BaseScraper):
    """
    Türk Hava Yolları (THY Kariyer) üzerindeki Take-Off, staj, öğrenci,
    yarı zamanlı çalışma programı ve genç yetenek ilanlarını toplayan scraper.

    Listeleme sayfalarındaki `jobpostings/` bağlantılarının birden çok anchor
    metnini tekil kanonik URL altında birleştirir; SPA kabuğu dönen detay
    sayfalarında hata vermeden liste verisiyle güvenli biçimde devam eder.
    """

    DEFAULT_COMPANY = "Türk Hava Yolları"
    OPEN_POSITIONS_URL = "https://careers.turkishairlines.com/acik-pozisyonlar"
    HOME_URL = "https://careers.turkishairlines.com/"

    def __init__(
        self,
        max_pages: Optional[int] = 1,
        only_internships: bool = False,
        fetch_details: bool = True,
        request_delay: float = 0.5,
        known_urls: Optional[Set[str]] = None,
    ):
        super().__init__(
            platform_name="THY Kariyer",
            base_url="https://careers.turkishairlines.com",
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
                "Referer": self.OPEN_POSITIONS_URL,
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

    def _listing_urls(self) -> List[str]:
        """`max_pages` değerine göre taranacak THY liste URL'lerini döndürür."""
        urls = [self.OPEN_POSITIONS_URL]
        if self.max_pages is None or self.max_pages > 1:
            urls.append(self.HOME_URL)
        return urls

    @staticmethod
    def _canonicalize_job_url(raw_href: Optional[str], source_url: str) -> Optional[str]:
        """
        `jobpostings/` içeren bağlantıları mutlak, sorgu/fragment temizlenmiş
        kanonik URL'ye dönüştürür.
        """
        if not raw_href or not isinstance(raw_href, str):
            return None
        href = html.unescape(raw_href).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            return None

        absolute = urljoin(source_url, href)
        parts = urlsplit(absolute)
        if parts.scheme not in ("http", "https"):
            return None
        if "jobpostings/" not in parts.path.lower():
            return None
        if "turkishairlines.com" not in parts.netloc.lower():
            return None

        path = parts.path.rstrip("/")
        if path.lower().endswith("/jobpostings"):
            return None

        return f"{parts.scheme}://{parts.netloc.lower()}{path}"

    @staticmethod
    def _is_location_line(text: str) -> bool:
        """Bir satırın başlık yerine lokasyon bilgisi olup olmadığını tahmin eder."""
        cleaned = text.strip()
        if not cleaned or len(cleaned) > 65:
            return False

        lowered = _tr_lower(cleaned)
        # Uzun program başlıklarında şehir/ülke geçebilir (örn: "Almanya Ausbildungsprogramm")
        if re.search(
            r"(?:take[\s-]?off|staj|intern|program|cadet|yeni\s+mezun|öğrenci|trainee|apprentissage|ausbildungsprogramm)",
            lowered,
        ):
            return False

        if re.search(r"[/,]\s*(?:türkiye|turkiye|turkey)\s*$", lowered):
            return True

        parts = [p.strip() for p in re.split(r"[,/|·-]+", lowered) if p.strip()]
        if not parts:
            return False

        matched = 0
        for part in parts:
            stripped = re.sub(r"\([^)]*\)", "", part).strip()
            stripped_side = re.sub(
                r"\b(?:asya|anadolu|avrupa|avr\.?)\b", "", stripped
            ).strip()
            candidate = stripped_side or stripped
            if any(
                candidate == kw or candidate.startswith(kw + " ")
                for kw in _KNOWN_LOCATION_KEYWORDS
            ):
                matched += 1
        return matched > 0 and matched == len(parts)

    @staticmethod
    def _is_noise_line(text: str) -> bool:
        """Genel buton/ikon/boş satırları eler."""
        cleaned = text.strip()
        if not cleaned or len(cleaned) < 2:
            return True
        if _CTA_NOISE_RE.match(_tr_lower(cleaned)):
            return True
        return False

    @staticmethod
    def _normalize_city_part(raw_text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Tek bir lokasyon parçasını `(görünen_ad, temel_şehir)` çiftine çevirir.
        ASLA 'Asya' çıktısı üretmez (`İstanbul Asya` -> `İstanbul (Anadolu)`).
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

        # Sondaki `, Türkiye` / `/ Türkiye` / `, Turkey` eklerini temizle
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
        """Ham lokasyon satırlarını normalize ederek `(location, all_locations)` döndürür."""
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
                # `"İstanbul, Türkiye"` zaten ülke son eki kesildi; `"İstanbul, Ankara"` gibi çoklu şehirleri ayır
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
    def _detect_work_model(text: Optional[str]) -> Optional[str]:
        """Metinden Uzaktan / Hibrit / Ofiste bilgisini algılar."""
        if not text:
            return None
        lowered = _tr_lower(text)
        if re.search(r"\b(?:uzaktan|remote|evden\s+çalışma|home\s*office)\b", lowered):
            return "Uzaktan"
        if re.search(r"\b(?:hibrit|hybrid|karma\s+çalışma)\b", lowered):
            return "Hibrit"
        if re.search(r"\b(?:ofiste|ofisten|yerinde|iş\s*yerinde|on[\s-]?site|in[\s-]?office)\b", lowered):
            return "Ofiste"
        return None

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

        # Türkçe ay adı: "15 Mayıs 2026"
        lowered = _tr_lower(text)
        m = re.search(r"(?<!\d)(\d{1,2})\s+([a-zçğıöşü]+)\s+(\d{4})(?!\d)", lowered)
        if m:
            d, month_str, y = int(m.group(1)), m.group(2), int(m.group(3))
            mo = _TR_MONTH_MAP.get(month_str)
            if mo and 1 <= d <= 31:
                return f"{d:02d}.{mo:02d}.{y:04d}"

        return None

    @staticmethod
    def _clean_description_html(raw_desc: Any) -> Optional[str]:
        """HTML içeriğini temiz düz metne çevirir."""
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

    @staticmethod
    def _validate_logo_url(raw_logo: Any) -> Optional[str]:
        """Yalnızca geçerli http(s) logo URL'si döndürür."""
        candidate: Optional[str] = None
        if isinstance(raw_logo, str):
            candidate = raw_logo.strip()
        elif isinstance(raw_logo, dict):
            val = raw_logo.get("url") or raw_logo.get("src")
            if isinstance(val, str):
                candidate = val.strip()
        if not candidate or candidate.startswith("data:"):
            return None
        if not candidate.startswith(("http://", "https://")):
            return None
        return candidate

    def _is_eligible_listing(self, title: str, subtitle: Optional[str]) -> bool:
        """
        THY için sıkı öğrenci / stajyer / Take-Off / genç yetenek filtresi uygular.
        """
        combined = f"{title} {subtitle or ''}".strip()
        lowered_title = _tr_lower(title)
        lowered_combined = _tr_lower(combined)

        if not _THY_STUDENT_INCLUDE_RE.search(lowered_combined):
            return False

        # Deneyimli / kaptan / müdür rolleri açık öğrenci override'ı yoksa elenir
        if _THY_EXPERIENCED_BLOCKLIST_RE.search(lowered_title):
            if not _THY_EXPLICIT_STUDENT_OVERRIDE_RE.search(lowered_title):
                return False

        if self.only_internships:
            if not _THY_ONLY_INTERNSHIP_RE.search(lowered_combined):
                return False

        return True

    @staticmethod
    def _resolve_job_type(title: str, subtitle: Optional[str]) -> Tuple[str, str]:
        """`(job_type, candidate_level)` çiftini belirler."""
        combined = _tr_lower(f"{title} {subtitle or ''}")
        if _THY_INTERN_JOB_TYPE_RE.search(combined):
            return "Stajyer", "Stajyer"
        return "Genç Yetenek Programı", "Genç Yetenek / Program"

    @staticmethod
    def _append_unique_lines(target: List[str], seen: Set[str], lines: List[str]) -> None:
        for line in lines:
            cleaned = ThyScraper._clean_str(line)
            if not cleaned:
                continue
            key = _tr_lower(cleaned)
            if key not in seen:
                seen.add(key)
                target.append(cleaned)

    def _collect_single_card_lines(
        self,
        anchor: Tag,
        canonical_url: str,
        source_url: str,
    ) -> List[str]:
        """
        Eğer bir anchor'ın yakın ata kapsayıcısı yalnızca aynı `jobpostings/`
        URL'sini barındırıyorsa, kart içindeki ek metin satırlarını (ör. lokasyon)
        güvenli biçimde toplar.
        """
        current: Optional[Tag] = anchor.parent if isinstance(anchor.parent, Tag) else None
        best_container: Optional[Tag] = None
        depth = 0

        while current is not None and depth < 3:
            if current.name in ("body", "html", "main"):
                break
            links = current.find_all("a", href=True)
            distinct_jobs = {
                u
                for a in links
                if (u := self._canonicalize_job_url(a.get("href"), source_url)) is not None
            }
            if distinct_jobs == {canonical_url}:
                text_len = len(" ".join(current.stripped_strings))
                if text_len <= 320:
                    best_container = current
                current = current.parent if isinstance(current.parent, Tag) else None
                depth += 1
            else:
                break

        if best_container is None:
            return []
        return list(best_container.stripped_strings)

    def _parse_listing_page(self, page_html: str, source_url: str) -> List[Dict[str, Any]]:
        """
        Liste HTML'indeki aynı `jobpostings/` URL'sine giden çoklu anchor metinlerini
        tekil kart kaydı altında birleştirir.
        """
        soup = BeautifulSoup(page_html, "html.parser")
        grouped: Dict[str, Dict[str, Any]] = {}
        order: List[str] = []

        for anchor in soup.find_all("a", href=True):
            canonical_url = self._canonicalize_job_url(anchor.get("href"), source_url)
            if not canonical_url:
                continue

            if canonical_url not in grouped:
                grouped[canonical_url] = {
                    "url": canonical_url,
                    "lines": [],
                    "seen_lines": set(),
                    "card_lines": [],
                    "seen_card_lines": set(),
                }
                order.append(canonical_url)

            entry = grouped[canonical_url]
            anchor_lines = list(anchor.stripped_strings)
            self._append_unique_lines(entry["lines"], entry["seen_lines"], anchor_lines)

            card_lines = self._collect_single_card_lines(anchor, canonical_url, source_url)
            self._append_unique_lines(
                entry["card_lines"], entry["seen_card_lines"], card_lines
            )

        cards: List[Dict[str, Any]] = []
        for url in order:
            entry = grouped[url]
            merged_lines: List[str] = list(entry["lines"])
            merged_seen: Set[str] = set(entry["seen_lines"])
            self._append_unique_lines(merged_lines, merged_seen, entry["card_lines"])

            useful_lines = [line for line in merged_lines if not self._is_noise_line(line)]
            if not useful_lines:
                continue

            location_lines = [line for line in useful_lines if self._is_location_line(line)]
            non_location_lines = [
                line for line in useful_lines if not self._is_location_line(line)
            ]

            title: Optional[str] = None
            subtitle: Optional[str] = None
            if non_location_lines:
                # En uzun başlık benzeri satırı title olarak seç
                title = max(non_location_lines, key=len)
                remaining = [line for line in non_location_lines if line != title]
                if remaining:
                    subtitle = " | ".join(remaining)
            else:
                continue

            cards.append(
                {
                    "url": url,
                    "title": title,
                    "subtitle": subtitle,
                    "raw_locations": location_lines,
                    "raw_text": " ".join(useful_lines),
                }
            )

        return cards

    def _build_listing_job(self, card: Dict[str, Any]) -> Optional[RawJobListing]:
        """Birleştirilmiş kart sözlüğünden `RawJobListing` nesnesi üretir."""
        title = self._clean_str(card.get("title"))
        url = card.get("url")
        if not title or not url:
            return None

        subtitle = self._clean_str(card.get("subtitle"))
        location, all_locations = self._normalize_locations(card.get("raw_locations") or [])
        job_type, candidate_level = self._resolve_job_type(title, subtitle)
        work_model = self._detect_work_model(card.get("raw_text")) or "Ofiste"

        try:
            return RawJobListing(
                title=title,
                company_name=self.DEFAULT_COMPANY,
                job_url=url,
                location=location,
                all_locations=all_locations,
                work_model=work_model,
                job_type=job_type,
                candidate_level=candidate_level,
                source_department=subtitle,
                source_platform=self.platform_name,
            )
        except ValidationError as exc:
            logger.warning(f"[{self.platform_name}] Geçersiz ilan atlandı ({url}): {exc}")
            return None

    @staticmethod
    def _extract_job_posting_jsonld(soup: BeautifulSoup) -> Optional[Dict[str, Any]]:
        """HTML içindeki `JobPosting` JSON-LD nesnesini bulur."""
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

    @staticmethod
    def _is_footer_boilerplate(text: str) -> bool:
        """SPA altbilgi / telif / çerez uyarısı metinlerini tespit eder."""
        if not text:
            return True
        lowered = _tr_lower(text)
        footer_markers = (
            "turkish technology ©",
            "tüm hakları saklıdır",
            "all rights reserved",
            "aydınlatma metni",
            "privacy notice",
            "cookie policy",
            "çerez politikası",
        )
        return any(marker in lowered for marker in footer_markers)

    @staticmethod
    def _build_clean_fallback_summary(base_job: RawJobListing) -> str:
        """Detay sayfası boş SPA kabuğu olduğunda temiz Türkçe özet üretir."""
        parts = [f"{base_job.company_name} — {base_job.title}"]
        meta: List[str] = []
        if base_job.source_department:
            meta.append(base_job.source_department)
        if base_job.location:
            meta.append(base_job.location)
        if meta:
            parts.append(f"({', '.join(meta)})")
        return " ".join(parts) + "."

    @staticmethod
    def _is_spa_shell_text(text: str) -> bool:
        """Metnin boş bir JS SPA kabuğuna veya yalnızca altbilgiye ait olup olmadığını kontrol eder."""
        if not text:
            return True
        if ThyScraper._is_footer_boilerplate(text) and len(text) < 260:
            return True
        lowered = _tr_lower(text)
        if any(marker in lowered for marker in _SPA_SHELL_MARKERS):
            return len(text) < 250
        return len(text.strip()) < 40

    def _extract_jsonld_location(self, jsonld: Dict[str, Any]) -> Tuple[Optional[str], List[str]]:
        """JSON-LD `jobLocation` alanından normalize lokasyon çıkarır."""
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
        Detay HTML'inden JSON-LD veya gerçek gövde metni varsa ilanı zenginleştirir;
        SPA shell durumunda liste kartı verisini bozmadan geri döner.
        """
        soup = BeautifulSoup(detail_html, "html.parser")
        jsonld = self._extract_job_posting_jsonld(soup)

        full_description: Optional[str] = None
        application_deadline: Optional[str] = base_job.application_deadline
        published_at: Optional[str] = base_job.published_at
        work_model: Optional[str] = base_job.work_model
        location: Optional[str] = base_job.location
        all_locations: List[str] = list(base_job.all_locations)
        logo_url: Optional[str] = str(base_job.company_logo_url) if base_job.company_logo_url else None

        if jsonld:
            desc_candidate = self._clean_description_html(jsonld.get("description"))
            if desc_candidate:
                full_description = desc_candidate

            deadline_candidate = self._normalize_date(jsonld.get("validThrough"))
            if deadline_candidate:
                application_deadline = deadline_candidate

            published_candidate = self._normalize_date(jsonld.get("datePosted"))
            if published_candidate:
                published_at = published_candidate

            j_loc, j_all_locs = self._extract_jsonld_location(jsonld)
            if j_loc:
                location = j_loc
                all_locations = j_all_locs

            org = jsonld.get("hiringOrganization")
            if isinstance(org, dict):
                valid_logo = self._validate_logo_url(org.get("logo"))
                if valid_logo:
                    logo_url = valid_logo

            if jsonld.get("jobLocationType"):
                detected = self._detect_work_model(str(jsonld.get("jobLocationType")))
                if detected:
                    work_model = detected

        # Script/style/footer temizlenmiş görünür metinden ek zenginleştirme (SPA shell değilse)
        visible_soup = BeautifulSoup(detail_html, "html.parser")
        for tag in visible_soup(["script", "style", "noscript", "svg", "footer"]):
            tag.decompose()
        body_root = visible_soup.find("main") or visible_soup.find("article") or visible_soup.body or visible_soup
        body_lines = [
            " ".join(line.split())
            for line in body_root.get_text("\n").splitlines()
            if line.strip() and not self._is_footer_boilerplate(line)
        ]
        body_text = "\n".join(body_lines).strip()

        if not self._is_spa_shell_text(body_text):
            if not full_description:
                full_description = body_text

            if not application_deadline:
                m_deadline = re.search(
                    r"(?:son\s+başvuru(?:\s+tarihi)?|application\s+deadline|closing\s+date)\s*[:\-]?\s*([^\n|]{4,40})",
                    body_text,
                    flags=re.IGNORECASE,
                )
                if m_deadline:
                    parsed = self._normalize_date(m_deadline.group(1))
                    if parsed:
                        application_deadline = parsed

            if not published_at:
                m_pub = re.search(
                    r"(?:yayınlanma(?:\s+tarihi)?|ilan\s+tarihi|date\s+posted)\s*[:\-]?\s*([^\n|]{4,40})",
                    body_text,
                    flags=re.IGNORECASE,
                )
                if m_pub:
                    parsed = self._normalize_date(m_pub.group(1))
                    if parsed:
                        published_at = parsed

            detected_wm = self._detect_work_model(body_text)
            if detected_wm in ("Uzaktan", "Hibrit"):
                work_model = detected_wm

        short_summary = (
            self._make_short_summary(full_description)
            if full_description
            else (base_job.short_summary or self._build_clean_fallback_summary(base_job))
        )

        try:
            return RawJobListing(
                title=base_job.title,
                company_name=base_job.company_name,
                company_logo_url=logo_url,
                job_url=base_job.job_url,
                location=location,
                all_locations=all_locations,
                work_model=work_model or "Ofiste",
                job_type=base_job.job_type,
                candidate_level=base_job.candidate_level,
                short_summary=short_summary,
                full_description=full_description or base_job.full_description,
                published_at=published_at,
                application_deadline=application_deadline,
                source_department=base_job.source_department,
                department_category=base_job.department_category,
                eligible_departments=base_job.eligible_departments,
                source_platform=base_job.source_platform,
            )
        except ValidationError as exc:
            logger.warning(
                f"[{self.platform_name}] Detay zenginleştirme doğrulama hatası ({base_job.job_url}): {exc}"
            )
            return base_job

    def scrape(self) -> List[RawJobListing]:
        """THY Kariyer listeleme ve (isteğe bağlı) detay sayfalarını tarar."""
        self.last_scrape_completed = False
        had_fetch_error = False
        seen_urls: Set[str] = set()
        candidates: List[RawJobListing] = []
        known_skipped = 0
        filtered_out = 0

        try:
            listing_urls = self._listing_urls()
            for idx, list_url in enumerate(listing_urls, start=1):
                page_html = self.fetch_page(list_url)
                if not page_html:
                    had_fetch_error = True
                    continue

                cards = self._parse_listing_page(page_html, list_url)
                logger.info(
                    f"[{self.platform_name}] Liste sayfası {idx}/{len(listing_urls)} -> "
                    f"{len(cards)} benzersiz jobpostings bağlantısı bulundu."
                )

                for card in cards:
                    url = card["url"]
                    if url in seen_urls:
                        continue
                    seen_urls.add(url)

                    if not self._is_eligible_listing(card["title"], card.get("subtitle")):
                        filtered_out += 1
                        continue

                    if self.known_urls is not None and url in self.known_urls:
                        known_skipped += 1
                        continue

                    job = self._build_listing_job(card)
                    if job is not None:
                        candidates.append(job)

                if idx < len(listing_urls) and self.request_delay > 0:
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
