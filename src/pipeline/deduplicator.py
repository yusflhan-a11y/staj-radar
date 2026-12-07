from difflib import SequenceMatcher
import re
from typing import FrozenSet

# Şirket adlarında platformlar arası farklı yazılabilen hukuki/gürültü ekleri
_COMPANY_NOISE_TOKENS: FrozenSet[str] = frozenset(
    {
        "a.ş",
        "aş",
        "as",
        "anonim",
        "şirketi",
        "sirketi",
        "ltd",
        "şti",
        "sti",
        "limited",
        "sanayi",
        "ticaret",
        "san",
        "tic",
        "holding",
        "grup",
        "grubu",
        "group",
        "türkiye",
        "turkiye",
        "turkey",
        "inc",
        "llc",
        "corp",
        "gmbh",
        "co",
        "ve",
    }
)


def _dedup_lower(text: str) -> str:
    """
    İngilizce/Türkçe karışık başlıklarda 'Intern'/'intern' ve 'İstanbul'/'Istanbul'
    farklarının aynı ilanı bölmemsi için I/İ/ı karakterlerini 'i'ye indirger.
    """
    return text.replace("İ", "i").replace("I", "i").replace("ı", "i").lower()

_DOT_ABBR_RE = re.compile(r"\b(?:a\s*\.\s*[şs]\.?)\b", re.IGNORECASE)
_PUNCT_SPACE_RE = re.compile(r"[.,\-–—/|()\[\]{}:;!?&'’\"`]+")
_WHITESPACE_RE = re.compile(r"\s+")
_EMOJI_MISC_RE = re.compile(r"[^\w\sçğıöşü]", re.IGNORECASE)
_YEAR_TOKEN_RE = re.compile(r"\b(20\d{2})\b")


def normalize_company_name(name: str) -> str:
    """
    Şirket adını çapraz platform karşılaştırması için standart hale getirir.
    Örn: 'Altınmarka Grubu' ve 'Altınmarka A.Ş.' -> 'altınmarka'.
    Şirket adı tamamen gürültü kelimelerinden oluşuyorsa boş string döndürmez.
    """
    lowered = _DOT_ABBR_RE.sub(" aş ", _dedup_lower(name or ""))
    cleaned = _PUNCT_SPACE_RE.sub(" ", lowered)
    tokens = [tok for tok in _WHITESPACE_RE.split(cleaned.strip()) if tok]
    if not tokens:
        return ""

    filtered = [tok for tok in tokens if tok not in _COMPANY_NOISE_TOKENS]
    result_tokens = filtered if filtered else tokens
    return " ".join(result_tokens)


def normalize_job_title(title: str) -> str:
    """
    İlan başlığını noktalama, emoji ve fazla boşluklardan arındırır;
    2026 / 2027 gibi dönem yıllarını korur.
    """
    lowered = _dedup_lower(title or "")
    spaced = _PUNCT_SPACE_RE.sub(" ", lowered)
    stripped = _EMOJI_MISC_RE.sub(" ", spaced)
    return _WHITESPACE_RE.sub(" ", stripped).strip()


def build_dedup_key(company_name: str, title: str) -> str:
    """Şirket adı ve ilan başlığından deterministik tekilleştirme anahtarı üretir."""
    return f"{normalize_company_name(company_name)}::{normalize_job_title(title)}"


def are_fuzzy_duplicate(
    company_a: str,
    title_a: str,
    company_b: str,
    title_b: str,
) -> bool:
    """
    Aynı şirkete ait iki ilanın başlıkları ufak yazım/noktalama farkları
    taşısa bile aynı ilan olup olmadığını güvenli eşiklerle kontrol eder.
    """
    norm_company_a = normalize_company_name(company_a)
    norm_company_b = normalize_company_name(company_b)
    if not norm_company_a or norm_company_a != norm_company_b:
        return False

    norm_title_a = normalize_job_title(title_a)
    norm_title_b = normalize_job_title(title_b)
    if not norm_title_a or not norm_title_b:
        return False

    if norm_title_a == norm_title_b:
        return True

    if len(norm_company_a) < 3:
        return False

    # Farklı yıl kohortları (2025 vs 2026) birbirinin kopyası sayılmaz
    years_a = set(_YEAR_TOKEN_RE.findall(norm_title_a))
    years_b = set(_YEAR_TOKEN_RE.findall(norm_title_b))
    if years_a and years_b and years_a != years_b:
        return False

    tokens_a = set(norm_title_a.split())
    tokens_b = set(norm_title_b.split())
    union_size = len(tokens_a | tokens_b)
    if union_size == 0:
        return False

    jaccard = len(tokens_a & tokens_b) / union_size
    ratio = SequenceMatcher(None, norm_title_a, norm_title_b).ratio()
    return ratio >= 0.88 and jaccard >= 0.80


__all__ = [
    "are_fuzzy_duplicate",
    "build_dedup_key",
    "normalize_company_name",
    "normalize_job_title",
]
