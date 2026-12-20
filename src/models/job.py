from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, HttpUrl, Field


class RawJobListing(BaseModel):
    """
    Ürün Sahibi kararları doğrultusunda oluşturulan ham ilan verisi kalıbı.
    """
    # 1. Temel Bilgiler
    title: str = Field(..., description="İlan başlığı")
    company_name: str = Field(..., description="Şirket adı")
    company_logo_url: Optional[HttpUrl] = Field(None, description="Şirket logosu internet adresi")
    job_url: HttpUrl = Field(..., description="Orijinal başvuru adresi")

    # 2. Lokasyon ve Çalışma Şekli
    location: Optional[str] = Field(None, description="İlanda görünen kısa şehir / lokasyon bilgisi")
    all_locations: List[str] = Field(
        default_factory=list,
        description="Arka planda şehir filtresi için ilanın kapsadığı tüm şehirler",
    )
    work_model: Optional[str] = Field(None, description="Uzaktan / Hibrit / Ofiste")
    job_type: Optional[str] = Field(None, description="İlan türü ve tecrübe seviyesi (Staj, Yeni Mezun vb.)")
    candidate_level: Optional[str] = Field(
        None,
        description="Aday seviyesi (Stajyer, Mezun / Çalışan, Genç Yetenek / Program)",
    )

    # 3. Özet, Tam Açıklama ve Tarihler
    short_summary: Optional[str] = Field(None, description="Spesifik 1-2 cümlelik kısa özet")
    full_description: Optional[str] = Field(None, description="İlanın detay sayfasındaki tam açıklaması")
    published_at: Optional[str] = Field(None, description="İlanın yayınlanma tarihi")
    application_deadline: Optional[str] = Field(None, description="Son başvuru tarihi")

    # 4. Uygulama Sekme Kategorisi ve Kaynak Departman
    source_department: Optional[str] = Field(None, description="Sitenin kendi belirttiği departman")
    department_category: Optional[str] = Field(None, description="İlanda görünen ana kategori etiketi")
    eligible_departments: List[str] = Field(
        default_factory=list,
        description="Arka planda filtreleme için ilanın uygun olduğu tüm bölümler",
    )

    # 5. Sistem Takip Bilgileri
    source_platform: str = Field(..., description="Hangi siteden çekildi (Örn: Youthall)")
    scraped_at: datetime = Field(default_factory=datetime.now, description="Verinin çekildiği an")
