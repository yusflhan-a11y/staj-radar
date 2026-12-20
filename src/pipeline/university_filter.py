import re
from typing import Any, Optional, Tuple

CANDIDATE_LEVEL_INTERN = "Stajyer"
CANDIDATE_LEVEL_GRADUATE = "Mezun / Çalışan"
CANDIDATE_LEVEL_PROGRAM = "Genç Yetenek / Program"
CANDIDATE_LEVEL_ORDER: Tuple[str, ...] = (
    CANDIDATE_LEVEL_INTERN,
    CANDIDATE_LEVEL_GRADUATE,
    CANDIDATE_LEVEL_PROGRAM,
)

_TR_WORD_CHARS = r"a-zçğıöşü0-9"


def _tr_lower(text: str) -> str:
    """Türkçe İ/I harflerini bozmadan küçük harfe çevirir."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def _tr_boundary_regex(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![{_TR_WORD_CHARS}])(?:{pattern})(?![{_TR_WORD_CHARS}])")


def _extract_job_fields(job: Any) -> Tuple[str, str, str, str, str, str]:
    """RawJobListing veya JobRecord nesnesinden filtreleme alanlarını çıkarır."""
    title = str(getattr(job, "title", None) or "")
    company_name = str(getattr(job, "company_name", None) or "")
    short_summary = str(getattr(job, "short_summary", None) or "")
    full_description = str(getattr(job, "full_description", None) or "")
    job_type = str(getattr(job, "job_type", None) or "")
    source_department = str(getattr(job, "source_department", None) or "")
    return title, company_name, short_summary, full_description, job_type, source_department


# 1. Perakende / Hizmet / Mavi Yaka (başlıkta eşleşir)
_RETAIL_SERVICE_PATTERN = _tr_boundary_regex(
    "|".join(
        [
            r"garson(?:luk)?",
            r"komi",
            r"bar[ıi]sta",
            r"bulaşıkçı",
            r"bulaşıkhane",
            r"kasiyer",
            r"satış\s+görevlisi",
            r"mağaza\s+satış\s+danışmanı",
            r"mağaza\s+satış\s+görevlisi",
            r"reyon\s+görevlisi",
            r"tezgâhtar",
            r"tezgahtar",
            r"tezgahdar",
            r"depo\s+görevlisi",
            r"depocu",
            r"forklift",
            r"kurye",
            r"şoför",
            r"temizlik\s+görevlisi",
            r"güvenlik\s+görevlisi",
            r"çağrı\s+merkezi",
            r"sekreter(?:i)?",
            r"paket\s+servis",
            r"servis\s+elemanı",
            r"mutfak\s+elemanı",
            r"mutfak\s+personeli",
            r"kahvaltı\s+hazırlama",
        ]
    )
)

# 2. Güzellik / Kuaför / Estetik / Zanaat
_BEAUTY_CRAFT_TITLE_PATTERN = _tr_boundary_regex(
    "|".join(
        [
            r"kuaför",
            r"berber",
            r"güzellik\s+salonu",
            r"güzellik\s+merkezi",
            r"güzellik\s+uzmanı",
            r"estetisyen",
            r"saç\s+ekim",
            r"manikür",
            r"pedikür",
            r"protez\s+tırnak",
            r"kalıcı\s+makyaj",
            r"lazer\s+epilasyon",
            r"kozmetik\s+ve\s+güzellik",
            r"terzi",
            r"oto\s+tamir",
            r"oto\s+yıkama",
            r"lastikçi",
            r"kaynakçı",
            r"marangoz",
            r"tesisatçı",
            r"usta",
            r"ustabaşı",
            r"kalfa",
            r"ara\s+eleman",
        ]
    )
)
_BEAUTY_COMPANY_PATTERN = re.compile(
    r"güzellik|kuaför|saç\s+ekim|berber|estetik\s+merkezi|lazer\s+epilasyon|"
    r"protez\s+tırnak|oto\s+tamir|oto\s+yıkama|lastikçi"
)
_BEAUTY_SALON_SUMMARY_PATTERN = _tr_boundary_regex(
    "|".join(
        [
            r"güzellik\s+salonu",
            r"güzellik\s+merkezi",
            r"güzellik\s+uzmanı",
            r"estetisyen",
            r"kuaför",
            r"saç\s+ekim",
            r"kozmetik\s+ve\s+güzellik",
        ]
    )
)

# 3. Fast-food / Kafe / Restoran / Fırın / Mutfak
_CAMPUS_AMBASSADOR_PATTERN = _tr_boundary_regex(
    r"kampüs\s+elçiliği|kampüs\s+elçisi|campus\s+ambassador|ambassador"
)
_KITCHEN_HELPER_TITLE_PATTERN = _tr_boundary_regex(
    r"stajyer\s+aşçı|mutfak\s+stajyeri"
)
_STRICT_FAST_FOOD_PATTERN = _tr_boundary_regex(
    "|".join(
        [
            r"(?:ham)?burger\w*",
            r"pide(?:ci(?:si)?)?",
            r"kebap(?:çı(?:sı)?)?",
            r"döner(?:ci(?:si)?)?(?!\s+sermaye)",
            r"lahmacun\w*",
            r"çiğ\s*köfte\w*",
            r"börek(?:çi(?:si)?)?",
            r"pastane(?:si)?",
            r"fırın(?:ı|cı)?",
            r"cafe",
            r"kafe",
            r"lounge",
            r"bulut\s+mutfak",
            r"mag[ıi]c\s+fry",
            r"pral[ıi]ne",
        ]
    )
)
_HOSPITALITY_FOOD_PATTERN = _tr_boundary_regex(
    r"cater[ıi]ng|restorant|restoran|food\s*&\s*dr[ıi]nk"
)
_HOTEL_TOURISM_PATTERN = _tr_boundary_regex(
    r"hotel|otel|turizm|tour[ıi]sm|resort"
)

# 4. Lise / MESEM
_HIGH_SCHOOL_MESEM_PATTERN = _tr_boundary_regex(
    r"mesem|meslek\s+lisesi|mesleki\s+eğitim\s+merkezi|lise\s+stajyeri|"
    r"lise\s+öğrencisi|ticaret\s+lisesi"
)
_UNIVERSITY_PATTERN = _tr_boundary_regex(
    r"üniversite\w*|lisans|ön\s*lisans|yüksekokul\w*|yüksek\s+lisans|fakülte\w*"
)
_DRIVER_LICENSE_PATTERN = re.compile(r"sürücü\s+lisans\w*")

# 5. Üniversite dışı teknisyen / tamir
_TECHNICIAN_INTERN_TITLE_PATTERN = _tr_boundary_regex(
    r"stajyer\s+teknisyen|teknisyen\s+stajyer\w*"
)
_UNI_ENG_CS_PATTERN = _tr_boundary_regex(
    r"üniversite\w*|lisans|ön\s*lisans|yüksekokul\w*|mühendislik\w*|"
    r"bilgisayar\s+müh\w*|elektrik[\s-]+elektronik\s+müh\w*|makine\s+müh\w*|"
    r"endüstri\s+müh\w*|yazılım\w*|bilişim\w*"
)
_BASIC_TRADE_REPAIR_PATTERN = _tr_boundary_regex(
    r"elektrik|tesisat\w*|tamir\w*|arıza\w*|onarım\w*|klima|kombi|"
    r"beyaz\s+eşya|oto\s+elektrik|oto\s+tamir|bobinaj|mesem|meslek\s+lisesi|"
    r"çırak|kalfa|usta|lise"
)

# 6. Deneyimli / Müdür / Giriş seviyesi olmayan roller
_SENIOR_TITLE_PATTERN = re.compile(
    rf"(?<![{_TR_WORD_CHARS}])(?:"
    r"şube\s+müdürü|müdür(?:ü)?|d[ıi]rektör|d[ıi]rector|kıdemli|sen[ıi]or|team\s+lead|tecrübeli"
    rf")(?![{_TR_WORD_CHARS}])"
    rf"|(?<![{_TR_WORD_CHARS}])sr\."
)
_NON_ENTRY_SPECIALIST_PATTERN = _tr_boundary_regex(
    r"ihracat\s+satış\s+uzmanı|satış\s+uzmanı|muhasebe\s+elemanı"
)
_ENTRY_QUALIFIER_PATTERN = _tr_boundary_regex(
    r"yardımcısı|yardimcisi|staj\w*|[ıi]ntern\w*|w[ıi]ntern|jun[ıi]or|yeni\s+mezun|aday|tra[ıi]nee"
)

# Aday Seviyesi (candidate_level) kuralları
_INTERN_LEVEL_PATTERN = _tr_boundary_regex(
    r"staj\w*|[ıi]ntern(?:sh[ıi]p|s)?|w[ıi]ntern|aday\s+mühendis|öğrenci\s+asistan|"
    r"part[\s-]*t[ıi]me\s+student"
)
_PROGRAM_JOB_TYPES = {
    "Genç Yetenek Programı",
    "Bootcamp",
    "Gönüllü",
}
_PROGRAM_LEVEL_PATTERN = _tr_boundary_regex(
    r"akademi\w*|academy|fellowsh[ıi]p|bootcamp|camp|kamp|hackathon|"
    r"career\s+days|kariyer\s+gün\w*|yarışma\w*|talks|buluşma\w*|"
    r"elçiliği|ambassador|fırsatım|gelişim\s+programı|yetenek\s+programı|"
    r"future\s+talent|genç\s+yetenek"
)


def _has_university_mention(text: str) -> bool:
    sanitized = _DRIVER_LICENSE_PATTERN.sub(" ", text)
    return bool(_UNIVERSITY_PATTERN.search(sanitized))


def is_university_level_job(job: Any) -> Tuple[bool, Optional[str]]:
    """
    İlanın üniversite öğrencisi / yeni mezun seviyesine uygun olup olmadığını denetler.
    Dönüş: (uygun_mu, red_nedeni)
    """
    title, company_name, short_summary, full_description, _job_type, source_dept = (
        _extract_job_fields(job)
    )

    title_l = _tr_lower(title)
    company_l = _tr_lower(company_name)
    summary_l = _tr_lower(short_summary)
    desc_l = _tr_lower(full_description)
    source_dept_l = _tr_lower(source_dept)

    title_summary_desc = f"{title_l} {summary_l} {desc_l}"
    title_company = f"{title_l} {company_l}"
    has_uni = _has_university_mention(title_summary_desc)
    has_mesem = bool(
        _HIGH_SCHOOL_MESEM_PATTERN.search(title_summary_desc)
        or _HIGH_SCHOOL_MESEM_PATTERN.search(company_l)
    )

    # 4. Lise / MESEM-only
    if has_mesem and not has_uni:
        return False, "lise_mesem"

    # 1. Perakende / Hizmet / Mavi Yaka
    if _RETAIL_SERVICE_PATTERN.search(title_l):
        return False, "perakende_hizmet_mavi_yaka"

    # 2. Güzellik / Kuaför / Estetik / Zanaat
    if _BEAUTY_CRAFT_TITLE_PATTERN.search(title_l):
        return False, "guzellik_zanaat"
    if _BEAUTY_COMPANY_PATTERN.search(company_l):
        return False, "guzellik_zanaat_sirket"
    if _BEAUTY_SALON_SUMMARY_PATTERN.search(summary_l):
        return False, "guzellik_zanaat_ozet"

    # 3. Fast-food / Kafe / Fırın / Mutfak yardımcılığı
    is_campus_ambassador = bool(_CAMPUS_AMBASSADOR_PATTERN.search(title_l))
    if not is_campus_ambassador:
        is_kitchen_helper = bool(_KITCHEN_HELPER_TITLE_PATTERN.search(title_l))
        # Özet içinde 'restoran kartı' gibi yan hak ifadeleri yanlış pozitif üretmesin
        cleaned_summary = re.sub(r"restoran\s+kart\w*|kafe\s+alan\w*", " ", summary_l)
        has_strict_ff_tc = bool(_STRICT_FAST_FOOD_PATTERN.search(title_company))
        has_strict_ff_summary = bool(_STRICT_FAST_FOOD_PATTERN.search(cleaned_summary))
        has_hosp_food = bool(
            _HOSPITALITY_FOOD_PATTERN.search(title_company)
            or _HOSPITALITY_FOOD_PATTERN.search(cleaned_summary)
        )

        if is_kitchen_helper or has_strict_ff_tc or has_strict_ff_summary or has_hosp_food:
            is_hotel_tourism = bool(_HOTEL_TOURISM_PATTERN.search(title_company))
            has_any_strict_ff = has_strict_ff_tc or has_strict_ff_summary
            is_legit_hotel_program = (
                is_hotel_tourism and not has_any_strict_ff and not has_mesem
            )
            is_legit_uni_food_program = (
                has_uni
                and not has_mesem
                and not has_strict_ff_tc
                and not is_kitchen_helper
            )
            if not (is_legit_hotel_program or is_legit_uni_food_program):
                return False, "fast_food_kafe_mutfak"

    # 5. Üniversite dışı teknisyen / tamir
    if _TECHNICIAN_INTERN_TITLE_PATTERN.search(title_l):
        combined_tech = f"{title_l} {company_l} {summary_l} {desc_l} {source_dept_l}"
        sanitized_tech = _DRIVER_LICENSE_PATTERN.sub(" ", combined_tech)
        has_uni_eng = bool(_UNI_ENG_CS_PATTERN.search(sanitized_tech))
        has_basic_trade = bool(_BASIC_TRADE_REPAIR_PATTERN.search(sanitized_tech))
        if has_basic_trade and not has_uni_eng:
            return False, "universite_disi_teknisyen"

    # 6. Deneyimli / Müdür / Giriş seviyesi olmayan roller
    if _SENIOR_TITLE_PATTERN.search(title_l):
        return False, "deneyimli_yonetici"
    if _NON_ENTRY_SPECIALIST_PATTERN.search(title_l) and not _ENTRY_QUALIFIER_PATTERN.search(
        title_l
    ):
        return False, "deneyimli_uzman"

    return True, None


def classify_candidate_level(job: Any) -> str:
    """
    İlanı 3 kanonik aday seviyesinden birine sınıflandırır:
    - "Stajyer"
    - "Genç Yetenek / Program"
    - "Mezun / Çalışan"
    """
    title = str(getattr(job, "title", None) or "")
    job_type = str(getattr(job, "job_type", None) or "").strip()

    title_l = _tr_lower(title)
    job_type_l = _tr_lower(job_type)

    # 1. Stajyer (önce kontrol edilir: "Stajyer Avukat" Tam Zamanlı olsa bile Stajyer sayılır)
    if (
        job_type == CANDIDATE_LEVEL_INTERN
        or _INTERN_LEVEL_PATTERN.search(title_l)
        or _INTERN_LEVEL_PATTERN.search(job_type_l)
    ):
        return CANDIDATE_LEVEL_INTERN

    # 2. Genç Yetenek / Program
    if job_type in _PROGRAM_JOB_TYPES or _PROGRAM_LEVEL_PATTERN.search(title_l):
        return CANDIDATE_LEVEL_PROGRAM

    # 3. Mezun / Çalışan
    return CANDIDATE_LEVEL_GRADUATE
