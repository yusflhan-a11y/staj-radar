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


def clean_listing(job: RawJobListing) -> RawJobListing:
    """Bir RawJobListing kaydının tüm metin alanlarını temizleyip yeni kopya döner."""
    return job.model_copy(
        update={
            "title": clean_text(job.title) or job.title,
            "company_name": clean_text(job.company_name) or job.company_name,
            "location": normalize_location(job.location),
            "work_model": clean_text(job.work_model),
            "job_type": clean_text(job.job_type),
            "short_summary": clean_text(job.short_summary),
            "application_deadline": clean_text(job.application_deadline),
        }
    )
