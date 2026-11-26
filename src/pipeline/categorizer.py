import re
from typing import Dict, List, Tuple

from src.models.job import RawJobListing

DEFAULT_CATEGORY = "Genel / Çok Disiplinli"

# Her kategori için (tam_kelime_listesi, ifade_listesi) tanımları.
# Tam kelimeler kelime sınırı kontrolüyle aranır (ör. "it" kelimesi "hibrit" içinde eşleşmez).
# İfadeler ise doğrudan metin içinde aranır (ör. "yazılım" -> "yazılımcı" ile de eşleşir).
DEPARTMENT_RULES: Dict[str, Tuple[List[str], List[str]]] = {
    "Bilgisayar & Yazılım": (
        [
            "it",
            "ai",
            "ml",
            "qa",
            "sql",
            "java",
            "python",
            "react",
            "devops",
            "cloud",
            "siber",
            "cyber",
            "frontend",
            "backend",
            "fullstack",
            "software",
            "developer",
        ],
        [
            "yazılım",
            "bilgisayar",
            "veri bilim",
            "veri analist",
            "data scien",
            "data analy",
            "data engineer",
            "yapay zeka",
            "machine learning",
            "deep learning",
            "siber güvenlik",
            "cybersecurity",
            "bilgi teknolojileri",
            "bilişim",
            "bulut bilişim",
            "mobil uygulama",
            "web geliştirme",
            "test mühendis",
            "ağ güvenliği",
            "it infrastructure",
            "software engineer",
        ],
    ),
    "Elektrik & Elektronik": (
        [
            "plc",
            "pcb",
            "rf",
            "embedded",
            "hardware",
            "donanım",
        ],
        [
            "elektrik",
            "elektronik",
            "gömülü sistem",
            "mekatronik",
            "otomasyon",
            "haberleşme",
            "telekomünikasyon",
            "kontrol mühendis",
        ],
    ),
    "Makine & Havacılık & Üretim": (
        [
            "cad",
            "cam",
            "solidworks",
            "aerospace",
            "mechanical",
        ],
        [
            "makine mühendis",
            "otomotiv",
            "havacılık",
            "uzay mühendis",
            "üretim mühendis",
            "imalat",
            "metalurji",
            "malzeme mühendis",
            "enerji sistem",
            "uçak mühendis",
            "motor sanayi",
        ],
    ),
    "Endüstri & Operasyon": (
        [
            "lojistik",
            "operasyon",
            "planlama",
            "kalite",
            "scrum",
        ],
        [
            "endüstri mühendis",
            "tedarik zinciri",
            "supply chain",
            "süreç geliştirme",
            "iş analisti",
            "business analyst",
            "proje yöneti",
            "project manag",
            "ürün yöneti",
            "product manag",
            "satın alma",
            "procurement",
        ],
    ),
    "Pazarlama & Satış": (
        [
            "satış",
            "sales",
            "marketing",
            "pazarlama",
            "crm",
            "growth",
            "reklam",
            "marka",
            "brand",
        ],
        [
            "dijital pazarlama",
            "sosyal medya",
            "kurumsal iletişim",
            "halkla ilişkiler",
            "e-ticaret",
            "müşteri ilişkileri",
            "iş geliştirme",
            "business development",
            "ticari pazarlama",
        ],
    ),
    "Finans & Ekonomi & İşletme": (
        [
            "finans",
            "finance",
            "muhasebe",
            "accounting",
            "audit",
            "denetim",
            "vergi",
            "ekonomi",
            "iktisat",
            "bankacılık",
            "yatırım",
            "bütçe",
            "aktüerya",
        ],
        [
            "mali işler",
            "risk yönetimi",
            "finansal analiz",
            "kredi riski",
            "sigortacılık",
        ],
    ),
    "İnsan Kaynakları": (
        [
            "ik",
            "hr",
            "recruitment",
            "personel",
        ],
        [
            "insan kaynakları",
            "human resources",
            "işe alım",
            "yetenek kazanımı",
            "talent acquisition",
            "işveren markası",
            "organizasyonel gelişim",
            "ücretlendirme",
        ],
    ),
    "Hukuk": (
        [
            "hukuk",
            "avukat",
            "legal",
            "compliance",
            "mevzuat",
        ],
        [
            "hukuk müşavir",
            "stajyer avukat",
            "sözleşme yönetimi",
            "kvkk",
        ],
    ),
    "Tasarım & Medya": (
        [
            "tasarımcı",
            "design",
            "designer",
            "grafik",
            "mimarlık",
            "video",
            "ux",
            "ui",
        ],
        [
            "ui/ux",
            "grafik tasarım",
            "görsel tasarım",
            "ürün tasarım",
            "web tasarım",
            "kullanıcı deneyimi",
            "görsel iletişim",
            "içerik üreti",
            "iç mimarlık",
            "endüstriyel tasarım",
        ],
    ),
}

# Türkçe harfleri de kelime karakteri sayan sınır deseni
_WORD_CHAR = r"[a-zçğıöşü0-9]"


def turkish_lower(text: str) -> str:
    """Türkçe büyük İ ve I harflerini doğru şekilde küçültür."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def _text_variants(text: str) -> List[str]:
    """
    Hem Türkçe ('I' -> 'ı') hem İngilizce ('I' -> 'i') küçük harf varyantlarını döndürür.
    Böylece 'IT Infrastructure' veya 'UI/UX' gibi İngilizce kısaltmalar da doğru yakalanır.
    """
    tr_ver = turkish_lower(text)
    en_ver = text.replace("İ", "i").lower()
    return [tr_ver] if tr_ver == en_ver else [tr_ver, en_ver]


def _count_matches(text: str, exact_words: List[str], phrases: List[str]) -> int:
    """Bir metindeki kategori eşleşme sayısını hesaplar."""
    if not text:
        return 0

    variants = _text_variants(text)
    matches = 0

    for word in exact_words:
        pattern = rf"(?<!{_WORD_CHAR}){re.escape(word)}(?!{_WORD_CHAR})"
        if any(re.search(pattern, variant) for variant in variants):
            matches += 1

    for phrase in phrases:
        if any(phrase in variant for variant in variants):
            matches += 1

    return matches


def categorize_job(job: RawJobListing) -> str:
    """
    İlan başlığı ve kısa özetine bakarak en uygun üniversite/kariyer kategorisini belirler.
    Başlıktaki eşleşmeler özetten daha yüksek ağırlığa (3x) sahiptir.
    """
    title_text = job.title or ""
    summary_text = job.short_summary or ""

    best_category = DEFAULT_CATEGORY
    best_score = 0

    for category, (exact_words, phrases) in DEPARTMENT_RULES.items():
        title_hits = _count_matches(title_text, exact_words, phrases)
        summary_hits = _count_matches(summary_text, exact_words, phrases)
        score = (title_hits * 3) + summary_hits

        if score > best_score:
            best_score = score
            best_category = category

    return best_category
