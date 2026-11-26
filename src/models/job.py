from datetime import datetime
from typing import Optional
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
    location: Optional[str] = Field(None, description="Şehir / Lokasyon")
    work_model: Optional[str] = Field(None, description="Uzaktan / Hibrit / Ofiste")
    job_type: Optional[str] = Field(None, description="İlan türü ve tecrübe seviyesi (Staj, Yeni Mezun vb.)")

    # 3. Kısa Özet ve Tarih
    short_summary: Optional[str] = Field(None, description="Spesifik 1-2 cümlelik kısa özet")
    application_deadline: Optional[str] = Field(None, description="Son başvuru tarihi")

    # 4. Uygulama Sekme Kategorisi
    department_category: Optional[str] = Field(None, description="Uygulama sekmesi (Bilgisayar Müh., Pazarlama vb.)")

    # 5. Sistem Takip Bilgileri
    source_platform: str = Field(..., description="Hangi siteden çekildi (Örn: Youthall)")
    scraped_at: datetime = Field(default_factory=datetime.now, description="Verinin çekildiği an")
