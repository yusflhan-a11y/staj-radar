from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.db.repository import parse_alternate_urls


class AlternateSource(BaseModel):
    """Aynı ilanın çapraz platform tekilleştirme sonrası birleştirilen alternatif kaynağı."""

    platform: str
    url: str


class JobSummaryResponse(BaseModel):
    """
    Liste ekranlarında (/jobs ve /jobs/expired) dönen hafif ilan kartı paketi.
    Arka plandaki çoklu bölüm/şehir listeleri ve uzun tam metin burada yer almaz.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company_name: str
    company_logo_url: Optional[str] = None
    job_url: str
    location: Optional[str] = None
    work_model: Optional[str] = None
    job_type: Optional[str] = None
    candidate_level: Optional[str] = None
    short_summary: Optional[str] = None
    published_at: Optional[str] = None
    application_deadline: Optional[str] = None
    department_category: Optional[str] = None
    source_platform: str
    alternate_sources: List[AlternateSource] = Field(default_factory=list)
    is_active: bool
    expired_at: Optional[datetime] = None
    scraped_at: datetime
    created_at: Optional[datetime] = None

    @model_validator(mode="before")
    @classmethod
    def _populate_alternate_sources(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "alternate_sources" not in data and "alternate_urls" in data:
                return {
                    **data,
                    "alternate_sources": parse_alternate_urls(data.get("alternate_urls")),
                }
            return data
        if hasattr(data, "alternate_urls"):
            result = {
                field: getattr(data, field)
                for field in cls.model_fields
                if field != "alternate_sources" and hasattr(data, field)
            }
            result["alternate_sources"] = parse_alternate_urls(
                getattr(data, "alternate_urls", None)
            )
            return result
        return data


class JobDetailResponse(JobSummaryResponse):
    """Tek bir ilana tıklandığında (/jobs/{id}) dönen tam detaylı paket."""

    full_description: Optional[str] = None
    source_department: Optional[str] = None


class PaginatedJobsResponse(BaseModel):
    """Sayfalı ilan listesi cevabı (toplam sayı ve sayfa bilgisiyle birlikte)."""

    total: int
    page: int
    limit: int
    total_pages: int
    has_next: bool
    items: List[JobSummaryResponse]


class CategoryItem(BaseModel):
    """Tek bir bölüm sekmesinin adı ve o bölümdeki aktif ilan sayısı."""

    name: str
    count: int


class CategoriesResponse(BaseModel):
    """Uygulama sekmelerini doldurmak için tüm bölümler ve ilan sayıları."""

    total_active_jobs: int
    categories: List[CategoryItem]


class FilterOptionsResponse(BaseModel):
    """Arayüzün filtre seçeneklerini dinamik olarak doldurabileceği canlı özet."""

    platforms: List[CategoryItem]
    cities: List[str]
    work_models: List[str]
    job_types: List[str]
    candidate_levels: List[str] = Field(default_factory=list)
    sort_options: List[str]


class HealthResponse(BaseModel):
    """Servis sağlık durumu ve veritabanı özet sayıları."""

    status: str
    app_name: str
    active_jobs: int
    expired_jobs: int
    total_jobs: int
