import html
import json
import re
import time
from datetime import date
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlsplit, urlunsplit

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

_EVENT_URL_RE = re.compile(r"^/etkinlikler/([^/?#]+)/?$", re.IGNORECASE)
_EXCLUDED_CATEGORY_SLUGS: Set[str] = {
    "",
    "bootcamp",
    "hackathon",
    "hiring-challenge",
    "meetup",
    "meet-up",
    "yetenek-programi",
    "web3",
    "etkinlik",
    "etkinlikler",
}

_ATTENDANCE_MODE_MAP: Dict[str, str] = {
    "onlineeventattendancemode": "Uzaktan",
    "offlineeventattendancemode": "Ofiste",
    "mixedeventattendancemode": "Hibrit",
}

_ENDED_STATUS_MARKERS: Tuple[str, ...] = (
    "sona erdi",
    "başvurular kapandı",
    "etkinlik tamamlandı",
    "başvurular tamamlandı",
)

_GENERIC_ANCHOR_TEXTS: Set[str] = {
    "incele",
    "detay",
    "detaylar",
    "başvur",
    "hemen başvur",
    "etkinliğe git",
    "daha fazla",
}

_INTERN_TITLE_RE = re.compile(r"(?:staj|\bintern(?:ship|s)?\b)", re.IGNORECASE)
_ONLY_INTERNSHIPS_RE = re.compile(
    r"(?:staj|\bintern(?:ship|s)?\b|uzman\s+yardımcısı|müfettiş\s+yardımcısı|"
    r"genç\s+yetenek|\btrainee\b)",
    re.IGNORECASE,
)


def _tr_lower(text: str) -> str:
    """Türkçe büyük harfleri ('İ' -> 'i', 'I' -> 'ı') Unicode birleşik nokta üretmeden küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def _parse_to_date(raw_value: Optional[str]) -> Optional[date]:
    """ISO, DD.MM.YYYY veya Türkçe tarih metnini `datetime.date` nesnesine çevirir."""
    if not raw_value or not isinstance(raw_value, str):
        return None
    cleaned = " ".join(html.unescape(raw_value).split()).strip()
    if not cleaned:
        return None

    lowered = _tr_lower(cleaned)
    if lowered in _DATE_PLACEHOLDERS:
        return None

    iso_match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})(?:[T\s].*)?", cleaned)
    if iso_match:
        y, m, d = map(int, iso_match.groups())
        try:
            return date(y, m, d)
        except ValueError:
            return None

    dmy_match = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", cleaned)
    if dmy_match:
        d, m, y = map(int, dmy_match.groups())
        try:
            return date(y, m, d)
        except ValueError:
            return None

    tr_match = re.search(r"\b(\d{1,2})\s+([a-zçğıöşü]+)\.?\s+(\d{4})\b", lowered)
    if tr_match:
        day_str, month_name, year_str = tr_match.groups()
        month_num = _TR_MONTH_MAP.get(month_name)
        if month_num:
            try:
                return date(int(year_str), month_num, int(day_str))
            except ValueError:
                return None

    return None


class CoderspaceScraper(BaseScraper):
    """
    Coderspace (coderspace.io) üzerindeki bootcamp, hiring challenge, hackathon
    ve genç yetenek/staj programlarını toplayan scraper.
    Liste kartlarını ayıklar ve detay sayfalarındaki schema.org `Event` JSON-LD
    ile HTML durum rozetlerini ayrıştırır.
    """

    PRIMARY_LISTING_PATH = "/etkinlikler"
    EXTRA_LISTING_PATHS: Tuple[str, ...] = (
        "/etkinlikler/bootcamp/",
        "/etkinlikler/hiring-challenge/",
    )

    def __init__(
        self,
        max_pages: Optional[int] = 2,
        only_internships: bool = False,
        fetch_details: bool = True,
        request_delay: float = 0.5,
        known_urls: Optional[Set[str]] = None,
        include_past: bool = False,
    ):
        super().__init__(platform_name="Coderspace", base_url="https://coderspace.io")
        self.start_url = urljoin(self.base_url, self.PRIMARY_LISTING_PATH)
        self.max_pages = max_pages
        self.only_internships = only_internships
        self.fetch_details = fetch_details
        self.request_delay = request_delay
        self.known_urls = known_urls
        self.include_past = include_past
        self.last_scrape_completed: bool = False
        self.headers.update(
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Referer": self.start_url,
            }
        )

    def _get_listing_urls(self) -> List[str]:
        """`max_pages` değerine göre taranacak Coderspace liste URL'lerini döndürür."""
        urls = [urljoin(self.base_url, self.PRIMARY_LISTING_PATH)]
        if self.max_pages is None or self.max_pages > 1:
            for path in self.EXTRA_LISTING_PATHS:
                urls.append(urljoin(self.base_url, path))
        return urls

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
    def _clean_event_url(raw_href: str, base_url: str) -> Optional[str]:
        """
        Etkinlik bağlantısını kanonik mutlak URL'ye çevirir; kategori köklerini
        (`/etkinlikler/`, `/etkinlikler/bootcamp/` vb.) ve takip parametrelerini eler.
        """
        href = (raw_href or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            return None

        full = urljoin(base_url, href)
        parts = urlsplit(full)
        if parts.scheme not in ("http", "https"):
            return None
        if "coderspace.io" not in parts.netloc.lower():
            return None

        path = parts.path or ""
        match = _EVENT_URL_RE.match(path)
        if not match:
            return None

        slug = match.group(1).strip().lower()
        if slug in _EXCLUDED_CATEGORY_SLUGS:
            return None

        canonical_path = f"/etkinlikler/{match.group(1)}/"
        return urlunsplit((parts.scheme, parts.netloc, canonical_path, "", ""))

    @staticmethod
    def _normalize_date(raw_value: Optional[str]) -> Optional[str]:
        """ISO veya Türkçe tarih metnini DD.MM.YYYY biçimine çevirir."""
        parsed = _parse_to_date(raw_value)
        return parsed.strftime("%d.%m.%Y") if parsed else None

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
    def _map_job_type(title: Optional[str]) -> str:
        """Etkinlik başlığına göre standart `job_type` değerini atar."""
        if not title:
            return "Genç Yetenek Programı"
        tr_low = _tr_lower(title)
        en_low = title.lower()
        if _INTERN_TITLE_RE.search(tr_low) or _INTERN_TITLE_RE.search(en_low):
            return "Stajyer"
        if "bootcamp" in tr_low or "bootcamp" in en_low:
            return "Bootcamp"
        return "Genç Yetenek Programı"

    @staticmethod
    def _matches_only_internships(job: RawJobListing) -> bool:
        """`only_internships=True` açıkken yalnızca staj / uzman yrd. / genç yetenek başlıklarını tutar."""
        title = job.title or ""
        return bool(
            _ONLY_INTERNSHIPS_RE.search(_tr_lower(title))
            or _ONLY_INTERNSHIPS_RE.search(title.lower())
        )

    @staticmethod
    def _strip_country_suffix(text: str) -> str:
        """Sondaki `, Türkiye` veya `/ Türkiye` gibi ülke eklerini temizler."""
        return re.sub(
            r"(?:\s*[,/\-–]\s*|\s+)t[üu]rkiye\s*$",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip(" -–,/")

    @staticmethod
    def _normalize_city_part(raw_text: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Tek bir şehir/bölge metnini `(görünen_ad, temel_şehir)` çiftine çevirir.
        İstanbul yakası kesin olarak `İstanbul (Anadolu)` veya `İstanbul (Avrupa)`
        biçiminde standartlanır (asla `Asya` üretilmez).
        """
        cleaned = CoderspaceScraper._strip_country_suffix(" ".join(raw_text.split()))
        if not cleaned:
            return None, None

        lowered = _tr_lower(cleaned)
        if "tüm türkiye" in lowered or lowered in ("türkiye", "turkiye", "türkiye geneli"):
            return "Tüm Türkiye", None

        if "istanbul" in lowered and ("anadolu" in lowered or "asya" in lowered):
            return "İstanbul (Anadolu)", "İstanbul"
        if "istanbul" in lowered and ("avrupa" in lowered or re.search(r"\bavr\.?\b", lowered)):
            return "İstanbul (Avrupa)", "İstanbul"

        cleaned = re.sub(r"\(\s*asya\s*\)", "(Anadolu)", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\(\s*avr\.?\s*\)", "(Avrupa)", cleaned, flags=re.IGNORECASE)

        base_city = re.sub(r"\([^)]*\)", "", cleaned).strip(" -–,/")
        return cleaned, (base_city or cleaned)

    @staticmethod
    def _normalize_location_text(raw_text: Optional[str]) -> Tuple[Optional[str], List[str]]:
        """Düz lokasyon metnini temiz `location` ve `all_locations` alanlarına çevirir."""
        cleaned = CoderspaceScraper._clean_str(raw_text)
        if not cleaned:
            return None, []

        cleaned = CoderspaceScraper._strip_country_suffix(cleaned)
        if not cleaned:
            return None, []

        lowered_full = _tr_lower(cleaned)
        if lowered_full in ("online", "uzaktan", "virtual", "remote"):
            return "Türkiye (Uzaktan)", []
        if "tüm türkiye" in lowered_full or lowered_full in ("türkiye", "turkiye", "türkiye geneli"):
            return "Tüm Türkiye", []

        display_parts: List[str] = []
        seen_display: Set[str] = set()
        cities: List[str] = []
        seen_cities: Set[str] = set()
        for part in re.split(r"[,;/]+", cleaned):
            display_name, base_city = CoderspaceScraper._normalize_city_part(part)
            if display_name == "Tüm Türkiye":
                return "Tüm Türkiye", []
            if display_name:
                dk = _tr_lower(display_name)
                if dk not in seen_display:
                    seen_display.add(dk)
                    display_parts.append(display_name)
            if base_city:
                ck = _tr_lower(base_city)
                if ck not in seen_cities:
                    seen_cities.add(ck)
                    cities.append(base_city)

        if not display_parts:
            return None, []
        if len(display_parts) > 3:
            return f"{', '.join(display_parts[:2])} (+{len(display_parts) - 2} şehir)", cities
        return ", ".join(display_parts), cities

    @staticmethod
    def _extract_location_from_jsonld(location_raw: Any) -> Tuple[Optional[str], List[str]]:
        """JSON-LD `location` alanından (`Place` veya `VirtualLocation`) lokasyon bilgisini ayıklar."""
        if not location_raw:
            return None, []

        if isinstance(location_raw, list):
            for entry in location_raw:
                loc, cities = CoderspaceScraper._extract_location_from_jsonld(entry)
                if loc:
                    return loc, cities
            return None, []

        if isinstance(location_raw, str):
            return CoderspaceScraper._normalize_location_text(location_raw)

        if not isinstance(location_raw, dict):
            return None, []

        loc_type = str(location_raw.get("@type", "")).lower()
        if "virtuallocation" in loc_type:
            return "Türkiye (Uzaktan)", []

        address = location_raw.get("address")
        if isinstance(address, str):
            return CoderspaceScraper._normalize_location_text(address)
        if isinstance(address, dict):
            region = CoderspaceScraper._clean_str(address.get("addressRegion"))
            locality = CoderspaceScraper._clean_str(address.get("addressLocality"))
            street = CoderspaceScraper._clean_str(address.get("streetAddress"))

            if region and locality:
                reg_low = _tr_lower(region)
                loc_low = _tr_lower(locality)
                if "istanbul" in reg_low and ("anadolu" in loc_low or "asya" in loc_low):
                    return "İstanbul (Anadolu)", ["İstanbul"]
                if "istanbul" in reg_low and ("avrupa" in loc_low or "avr" in loc_low):
                    return "İstanbul (Avrupa)", ["İstanbul"]
                return CoderspaceScraper._normalize_location_text(f"{locality}, {region}")

            candidate = region or locality or street
            if candidate:
                return CoderspaceScraper._normalize_location_text(candidate)

        place_name = CoderspaceScraper._clean_str(location_raw.get("name"))
        if place_name:
            return CoderspaceScraper._normalize_location_text(place_name)

        return None, []

    @staticmethod
    def _extract_event_jsonld(soup: BeautifulSoup) -> Dict[str, Any]:
        """Sayfadaki schema.org `Event` JSON-LD verisini okur (dict, list veya @graph destekli)."""
        def _is_event(node: Any) -> bool:
            if not isinstance(node, dict):
                return False
            node_type = node.get("@type")
            if node_type == "Event":
                return True
            if isinstance(node_type, list) and "Event" in node_type:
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

            if _is_event(data):
                return data
            if isinstance(data, dict) and isinstance(data.get("@graph"), list):
                for item in data["@graph"]:
                    if _is_event(item):
                        return item
            if isinstance(data, list):
                for item in data:
                    if _is_event(item):
                        return item

        return {}

    @staticmethod
    def _extract_attendance_mode(raw_mode: Any) -> Optional[str]:
        """JSON-LD `eventAttendanceMode` değerini (`Uzaktan`/`Ofiste`/`Hibrit`) standartlar."""
        if not raw_mode or not isinstance(raw_mode, str):
            return None
        key = raw_mode.rsplit("/", 1)[-1].strip().lower()
        return _ATTENDANCE_MODE_MAP.get(key)

    def _extract_image_url(self, soup: BeautifulSoup, jsonld: Dict[str, Any]) -> Optional[str]:
        """JSON-LD `image` veya `og:image` meta etiketinden geçerli http(s) görsel URL'si çıkarır."""
        raw_image = jsonld.get("image")
        candidates: List[str] = []

        if isinstance(raw_image, str):
            candidates.append(raw_image)
        elif isinstance(raw_image, dict):
            url_val = raw_image.get("url")
            if isinstance(url_val, str):
                candidates.append(url_val)
        elif isinstance(raw_image, list):
            # Önce küçük/logo niteliğindeki görseli tercih et
            for item in raw_image:
                if isinstance(item, str):
                    candidates.append(item)
                elif isinstance(item, dict) and isinstance(item.get("url"), str):
                    candidates.append(item["url"])

        for candidate in candidates:
            resolved = urljoin(self.base_url, candidate.strip())
            if resolved.startswith(("http://", "https://")):
                return resolved

        og_image = soup.find("meta", property="og:image")
        if og_image and og_image.get("content"):
            resolved = urljoin(self.base_url, og_image["content"].strip())
            if resolved.startswith(("http://", "https://")):
                return resolved

        return None

    @staticmethod
    def _has_ended_marker(soup: BeautifulSoup) -> bool:
        """Görünür HTML metninde sona erme / başvuru kapanma ifadelerini arar."""
        clone = BeautifulSoup(str(soup), "html.parser")
        for tag in clone(["script", "style", "noscript"]):
            tag.decompose()
        visible_text = _tr_lower(" ".join(clone.get_text(" ", strip=True).split()))
        return any(marker in visible_text for marker in _ENDED_STATUS_MARKERS)

    @staticmethod
    def _extract_labeled_field(soup: BeautifulSoup, labels: Tuple[str, ...]) -> Optional[str]:
        """Detay sayfasındaki 'Şirket', 'Konum' gibi etiket-değer çiftlerini okur."""
        label_set = {_tr_lower(lbl) for lbl in labels}

        for dt in soup.find_all("dt"):
            dt_text = _tr_lower(CoderspaceScraper._clean_text(dt) or "").rstrip(":")
            if dt_text in label_set:
                dd = dt.find_next_sibling("dd")
                val = CoderspaceScraper._clean_text(dd)
                if val:
                    return val

        for el in soup.find_all(["span", "strong", "div", "p", "h3", "h4"]):
            if el.find(["p", "div", "section", "article"]):
                continue
            txt = _tr_lower(CoderspaceScraper._clean_text(el) or "").rstrip(":")
            if txt in label_set:
                sib = el.find_next_sibling()
                if sib:
                    val = CoderspaceScraper._clean_text(sib)
                    if val:
                        return val
        return None

    def _find_card_container(self, anchor: Tag) -> Tag:
        """Etkinlik bağlantısını çevreleyen en yakın kart kapsayıcısını bulur."""
        current: Optional[Tag] = anchor
        for _ in range(4):
            parent = current.parent if current else None
            if not isinstance(parent, Tag) or parent.name in ("body", "html", "[document]"):
                break
            event_links = {
                u
                for a in parent.select("a[href]")
                if (u := self._clean_event_url(a.get("href", ""), self.base_url))
            }
            if len(event_links) <= 1:
                current = parent
            else:
                break
        return current or anchor

    def _extract_partner_company(self, card: Tag, title: Optional[str]) -> Optional[str]:
        """Liste kartından partner şirket adını (örn. Garanti BBVA, Turkcell) çıkarmaya çalışır."""
        for sel in (
            '[class*="company"]',
            '[class*="partner"]',
            '[class*="sponsor"]',
            '[class*="sirket"]',
            '[class*="kurum"]',
            '[data-company]',
        ):
            el = card.select_one(sel)
            txt = self._clean_text(el)
            if txt and txt != title and _tr_lower(txt) != "coderspace":
                return txt

        # Görsel alt metninde 'Aktek Bilişim - ...' veya logo alt bilgisi varsa değerlendir
        for img in card.select("img[alt]"):
            alt = self._clean_str(img.get("alt"))
            if not alt:
                continue
            if title and _tr_lower(alt) == _tr_lower(title):
                continue
            if _tr_lower(alt) in ("coderspace", "logo", "etkinlik"):
                continue
            if len(alt) <= 50 and "logo" in _tr_lower(alt):
                cleaned_alt = re.sub(r"\blogo(?:su)?\b", "", alt, flags=re.IGNORECASE).strip(" -–")
                if cleaned_alt:
                    return cleaned_alt

        return None

    def _parse_card_anchor(self, anchor: Tag, event_url: str) -> Optional[RawJobListing]:
        """Liste sayfasındaki bir etkinlik kartından temel `RawJobListing` oluşturur."""
        card = self._find_card_container(anchor)

        title: Optional[str] = None
        for sel in ("h2", "h3", "h4", '[class*="title"]'):
            el = anchor.select_one(sel) or card.select_one(sel)
            txt = self._clean_text(el)
            if txt and _tr_lower(txt) not in _GENERIC_ANCHOR_TEXTS:
                title = txt
                break

        if not title:
            anchor_text = self._clean_text(anchor)
            if anchor_text and _tr_lower(anchor_text) not in _GENERIC_ANCHOR_TEXTS:
                title = anchor_text
            else:
                img = anchor.select_one("img[alt]") or card.select_one("img[alt]")
                if img:
                    title = self._clean_str(img.get("alt"))

        if not title:
            return None

        company_name = self._extract_partner_company(card, title) or "Coderspace"

        logo_url: Optional[str] = None
        img = card.select_one("img")
        if img:
            candidate = (img.get("src") or img.get("data-src") or "").strip()
            if candidate and not candidate.startswith("data:"):
                resolved = urljoin(self.base_url, candidate)
                if resolved.startswith(("http://", "https://")):
                    logo_url = resolved

        summary: Optional[str] = None
        desc_el = card.select_one("p")
        if desc_el:
            desc_txt = self._clean_text(desc_el)
            if desc_txt and desc_txt != title and desc_txt != company_name:
                summary = self._make_short_summary(desc_txt)

        job_type = self._map_job_type(title)

        try:
            return RawJobListing(
                title=title,
                company_name=company_name,
                company_logo_url=logo_url,
                job_url=event_url,
                job_type=job_type,
                short_summary=summary,
                source_platform=self.platform_name,
            )
        except ValidationError as e:
            logger.debug(f"[{self.platform_name}] Kart doğrulama hatası ({event_url}): {e}")
            return None

    def _parse_page(self, html_content: str) -> List[RawJobListing]:
        """Liste sayfasındaki tüm geçerli `/etkinlikler/<slug>/` kartlarını ayrıştırır."""
        soup = BeautifulSoup(html_content, "html.parser")
        listings_by_url: Dict[str, RawJobListing] = {}
        ordered_urls: List[str] = []

        for anchor in soup.select("a[href]"):
            event_url = self._clean_event_url(anchor.get("href", ""), self.base_url)
            if not event_url:
                continue

            parsed = self._parse_card_anchor(anchor, event_url)
            if not parsed:
                continue

            if event_url not in listings_by_url:
                listings_by_url[event_url] = parsed
                ordered_urls.append(event_url)
            else:
                existing = listings_by_url[event_url]
                if existing.company_name == "Coderspace" and parsed.company_name != "Coderspace":
                    listings_by_url[event_url] = parsed
                elif not existing.short_summary and parsed.short_summary:
                    listings_by_url[event_url] = parsed

        return [listings_by_url[u] for u in ordered_urls]

    def _parse_detail_with_status(
        self,
        detail_html: str,
        base_job: RawJobListing,
    ) -> Tuple[RawJobListing, bool]:
        """
        Detay sayfasındaki Event JSON-LD ve HTML içeriğinden ilanı zenginleştirir.
        Dönüş: `(zenginleştirilmiş_ilan, is_past_or_ended)`.
        """
        soup = BeautifulSoup(detail_html, "html.parser")
        jsonld = self._extract_event_jsonld(soup)

        title = self._clean_str(jsonld.get("name")) or base_job.title

        # Partner şirketi koru; detay sayfasındaki 'Şirket' alanı varsa öncelik ver,
        # en son çare olarak JSON-LD organizer.name kullan.
        company_name = base_job.company_name
        labeled_company = self._extract_labeled_field(soup, ("şirket", "kurum", "company"))
        if labeled_company and _tr_lower(labeled_company) != "coderspace":
            company_name = labeled_company
        elif company_name == "Coderspace":
            organizer = jsonld.get("organizer")
            if isinstance(organizer, dict):
                org_name = self._clean_str(organizer.get("name"))
                if org_name:
                    company_name = org_name
            elif isinstance(organizer, str):
                org_name = self._clean_str(organizer)
                if org_name:
                    company_name = org_name

        start_date_obj = _parse_to_date(jsonld.get("startDate"))
        end_date_obj = _parse_to_date(jsonld.get("endDate"))

        published_at = start_date_obj.strftime("%d.%m.%Y") if start_date_obj else base_job.published_at
        application_deadline = (
            end_date_obj.strftime("%d.%m.%Y") if end_date_obj else base_job.application_deadline
        )

        # Aktif/geçmiş kontrolü
        is_ended_by_date = end_date_obj is not None and end_date_obj < date.today()
        is_ended_by_marker = self._has_ended_marker(soup)
        is_past_or_ended = is_ended_by_date or is_ended_by_marker

        work_model = (
            self._extract_attendance_mode(jsonld.get("eventAttendanceMode"))
            or base_job.work_model
        )

        location_str, all_locations = self._extract_location_from_jsonld(jsonld.get("location"))
        if not location_str or location_str == "Türkiye (Uzaktan)":
            labeled_location = self._extract_labeled_field(soup, ("konum", "lokasyon", "yer"))
            if labeled_location:
                html_loc, html_all = self._normalize_location_text(labeled_location)
                if html_loc:
                    # VirtualLocation + HTML'de somut şehir yoksa Uzaktan kalsın
                    if location_str != "Türkiye (Uzaktan)" or html_loc != "Türkiye (Uzaktan)":
                        location_str = html_loc
                        all_locations = html_all

        if not location_str:
            location_str = base_job.location
            all_locations = list(base_job.all_locations)

        jsonld_desc = self._clean_description_html(jsonld.get("description"))
        body_desc: Optional[str] = None
        for sel in (
            "main article",
            '[class*="event-detail"]',
            '[class*="description"]',
            "main",
        ):
            container = soup.select_one(sel)
            if container:
                body_clone = BeautifulSoup(str(container), "html.parser")
                for noise in body_clone(["script", "style", "noscript", "nav", "footer"]):
                    noise.decompose()
                candidate = self._clean_description_html(str(body_clone))
                if candidate and len(candidate) > 40:
                    body_desc = candidate
                    break

        if jsonld_desc and body_desc:
            if _tr_lower(jsonld_desc) in _tr_lower(body_desc):
                full_description = body_desc
            else:
                full_description = f"{jsonld_desc}\n\n{body_desc}"
        else:
            full_description = jsonld_desc or body_desc or base_job.full_description

        short_summary = (
            self._make_short_summary(jsonld_desc or full_description, max_length=220)
            or base_job.short_summary
        )

        company_logo_url = self._extract_image_url(soup, jsonld) or base_job.company_logo_url
        job_type = self._map_job_type(title)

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
                    "full_description": full_description,
                    "short_summary": short_summary,
                }
            )
            return RawJobListing.model_validate(payload), is_past_or_ended
        except ValidationError as e:
            logger.debug(
                f"[{self.platform_name}] Detay doğrulama hatası ({base_job.job_url}): {e}"
            )
            return base_job, is_past_or_ended

    def _parse_detail_page(self, detail_html: str, base_job: RawJobListing) -> RawJobListing:
        """Detay sayfasından `RawJobListing` alanlarını tamamlar."""
        job, _ = self._parse_detail_with_status(detail_html, base_job)
        return job

    def scrape(self) -> List[RawJobListing]:
        """Coderspace etkinlik/program sayfalarını tarar ve aktif fırsatları döndürür."""
        all_listings: List[RawJobListing] = []
        seen_urls: Set[str] = set()
        had_fetch_or_parse_error = False
        self.last_scrape_completed = False

        listing_urls = self._get_listing_urls()
        try:
            for idx, url in enumerate(listing_urls, start=1):
                logger.info(f"[{self.platform_name}] Liste {idx}/{len(listing_urls)} taranıyor: {url}")
                page_html = self.fetch_page(url)
                if not page_html:
                    had_fetch_or_parse_error = True
                    logger.warning(
                        f"[{self.platform_name}] Liste indirilemedi ({url}); tarama kısmi kaldı."
                    )
                    continue

                page_listings = self._parse_page(page_html)
                if not page_listings and idx == 1:
                    had_fetch_or_parse_error = True
                    logger.warning(
                        f"[{self.platform_name}] Ana liste indirildi fakat 0 etkinlik ayrıştırıldı; "
                        "tarama kısmi işaretlendi."
                    )

                added_count = 0
                for job in page_listings:
                    url_key = str(job.job_url)
                    if url_key not in seen_urls:
                        seen_urls.add(url_key)
                        all_listings.append(job)
                        added_count += 1

                logger.info(
                    f"[{self.platform_name}] Liste {idx} tamamlandı: "
                    f"{added_count} yeni etkinlik eklendi (toplam: {len(all_listings)})."
                )

                if idx < len(listing_urls) and self.request_delay > 0:
                    time.sleep(self.request_delay)

            self.last_scrape_completed = (not had_fetch_or_parse_error) and len(all_listings) > 0

            if self.known_urls is not None:
                new_listings = [
                    job for job in all_listings if str(job.job_url) not in self.known_urls
                ]
                skipped = len(all_listings) - len(new_listings)
                logger.info(
                    f"[{self.platform_name}] Hızlı kontrol: {len(new_listings)} yepyeni etkinlik bulundu "
                    f"({skipped} kayıtlı etkinlik atlandı)."
                )
                all_listings = new_listings

            if self.fetch_details and all_listings:
                logger.info(
                    f"[{self.platform_name}] {len(all_listings)} etkinliğin detay sayfaları okunuyor..."
                )
                enriched: List[RawJobListing] = []
                for idx, job in enumerate(all_listings, start=1):
                    detail_html = self.fetch_page(str(job.job_url))
                    if detail_html:
                        updated_job, is_past_or_ended = self._parse_detail_with_status(
                            detail_html, job
                        )
                    else:
                        updated_job, is_past_or_ended = job, False

                    if not self.include_past and is_past_or_ended:
                        logger.info(
                            f"[{self.platform_name}] Geçmiş/kapalı etkinlik atlandı: {updated_job.title}"
                        )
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
            f"[{self.platform_name}] Tarama bitti! Toplam {len(all_listings)} benzersiz etkinlik toplandı."
        )
        return all_listings
