import html
import re
from typing import Optional

from bs4 import BeautifulSoup

from src.models.job import RawJobListing


def clean_text(text: Optional[str]) -> Optional[str]:
    """
    Metin içindeki HTML etiketlerini, HTML karakter kodlarını (&amp; vb.)
    ve gereksiz boşluk / satır sonlarını temizler.
    """
    if not text:
        return None

    # HTML karakterlerini çöz (&nbsp;, &amp; vb.) ve olası HTML etiketlerini kaldır
    unescaped = html.unescape(text)
    if "<" in unescaped and ">" in unescaped:
        unescaped = BeautifulSoup(unescaped, "html.parser").get_text(separator=" ")

    # Görünmez boşlukları ve birden fazla boşluğu tek boşluğa indir
    cleaned = re.sub(r"\s+", " ", unescaped).strip()
    return cleaned or None


def normalize_location(location: Optional[str]) -> Optional[str]:
    """
    Konum bilgisini standartlaştırır.
    Örneğin Youthall'daki 'İstanbul +' ifadesini 'İstanbul (Çoklu Şehir)' yapar.
    """
    cleaned = clean_text(location)
    if not cleaned:
        return None

    cleaned = re.sub(r"\s*\+$", " (Çoklu Şehir)", cleaned)
    return cleaned


MISSING_VALUE_LABEL = "Bilinmiyor"


def clean_listing(job: RawJobListing) -> RawJobListing:
    """
    Bir RawJobListing kaydının tüm metin alanlarını temizleyip yeni kopya döner.
    İlan sahibinin girmediği veya sitede bulunmayan tüm metin alanlarına 'Bilinmiyor' yazar.
    """
    cleaned_location = normalize_location(job.location) or MISSING_VALUE_LABEL

    cleaned_all_locations = []
    seen_loc = set()
    for city in job.all_locations:
        c = clean_text(city)
        if c:
            c = re.sub(r"\s*\+$", "", c).strip()
            key = c.lower()
            if c and key not in seen_loc and key not in ("bilinmiyor", "belirtilmemiş"):
                seen_loc.add(key)
                cleaned_all_locations.append(c)

    if not cleaned_all_locations and cleaned_location != MISSING_VALUE_LABEL:
        # "İstanbul, Kocaeli" gibi tek-iki şehirli kayıtları parçala, "(Çoklu Şehir)" ekini ayıkla
        base_loc = re.sub(r"\s*\([^)]*\)$", "", cleaned_location).strip()
        for part in base_loc.split(","):
            c = part.strip()
            if c and c.lower() not in seen_loc:
                seen_loc.add(c.lower())
                cleaned_all_locations.append(c)

    return job.model_copy(
        update={
            "title": clean_text(job.title) or job.title,
            "company_name": clean_text(job.company_name) or job.company_name,
            "location": cleaned_location,
            "all_locations": cleaned_all_locations,
            "work_model": clean_text(job.work_model) or MISSING_VALUE_LABEL,
            "job_type": clean_text(job.job_type) or MISSING_VALUE_LABEL,
            "short_summary": clean_text(job.short_summary) or MISSING_VALUE_LABEL,
            "full_description": clean_text(job.full_description) or MISSING_VALUE_LABEL,
            "published_at": clean_text(job.published_at) or MISSING_VALUE_LABEL,
            "application_deadline": clean_text(job.application_deadline) or MISSING_VALUE_LABEL,
            "source_department": clean_text(job.source_department) or MISSING_VALUE_LABEL,
        }
    )
