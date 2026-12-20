from contextlib import asynccontextmanager
import math
import time
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from src.api.auth import create_auth_router
from src.api.notifications import create_notifications_router
from src.api.schemas import (
    CategoriesResponse,
    CategoryItem,
    FilterOptionsResponse,
    HealthResponse,
    JobDetailResponse,
    JobSummaryResponse,
    PaginatedJobsResponse,
)
from src.config import settings
from src.db import JobRepository, init_db


def create_app(
    repository: Optional[JobRepository] = None,
    refresh_interval_seconds: int = 300,
) -> FastAPI:
    """
    Staj Radar FastAPI uygulamasını oluşturur.
    Testlerde izole bir JobRepository enjekte edilebilir; varsayılan durumda
    veritabanı başlangıçta otomatik hazırlanır.
    """
    use_default_db = repository is None
    repo = repository or JobRepository()
    last_refresh_at = 0.0

    def maybe_refresh_expired() -> None:
        nonlocal last_refresh_at
        now_mono = time.monotonic()
        if now_mono - last_refresh_at >= refresh_interval_seconds:
            repo.refresh_expired_jobs()
            last_refresh_at = now_mono

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if use_default_db:
            init_db()
        repo.deduplicate_existing_jobs()
        maybe_refresh_expired()
        yield

    api = FastAPI(
        title="Staj Radar API",
        description=(
            "Üniversite öğrencileri ve yeni mezunlar için staj/iş ilanlarını "
            "bölüm, şehir, çalışma şekli ve duruma göre sunan arka plan servisi."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    api.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    api.include_router(create_auth_router(repo))
    api.include_router(create_notifications_router(repo))

    @api.get("/health", response_model=HealthResponse, tags=["Sistem"])
    def health_check() -> HealthResponse:
        """Servisin ayakta olduğunu ve veritabanındaki aktif/kapanan ilan sayılarını döner."""
        maybe_refresh_expired()
        active_count = repo.count_jobs(active_only=True)
        expired_count = repo.count_jobs(active_only=False)
        return HealthResponse(
            status="ok",
            app_name=settings.APP_NAME,
            active_jobs=active_count,
            expired_jobs=expired_count,
            total_jobs=active_count + expired_count,
        )

    @api.get("/categories", response_model=CategoriesResponse, tags=["Kategoriler"])
    def list_categories() -> CategoriesResponse:
        """
        Uygulama sekmeleri için bölümleri ve aktif ilan sayılarını döner.
        Sayılar /jobs?department=... filtresiyle birebir aynı çoklu bölüm mantığıyla hesaplanır.
        """
        maybe_refresh_expired()
        summary = repo.category_summary(active_only=True)
        return CategoriesResponse(
            total_active_jobs=repo.count_jobs(active_only=True),
            categories=[CategoryItem(name=name, count=count) for name, count in summary],
        )

    @api.get("/filters", response_model=FilterOptionsResponse, tags=["Filtreler"])
    def list_filter_options() -> FilterOptionsResponse:
        """
        Arayüzün sabit liste yazmadan kullanabileceği mevcut platform, şehir,
        çalışma şekli, ilan türü ve sıralama seçeneklerini döndürür.
        """
        maybe_refresh_expired()
        opts = repo.get_filter_options(active_only=True)
        return FilterOptionsResponse(
            platforms=[CategoryItem(name=name, count=count) for name, count in opts["platforms"]],
            cities=opts["cities"],
            work_models=opts["work_models"],
            job_types=opts["job_types"],
            candidate_levels=opts["candidate_levels"],
            sort_options=opts["sort_options"],
        )

    @api.get("/jobs", response_model=PaginatedJobsResponse, tags=["İlanlar"])
    def list_active_jobs(
        department: Optional[str] = Query(None, description="Bölüm filtresi (çoklu bölüm dahil)"),
        city: Optional[str] = Query(None, description="Şehir filtresi (ör. İstanbul, İzmir)"),
        include_nationwide: bool = Query(
            True, description="'Tüm Türkiye' ilanlarını şehir filtresine dahil et"
        ),
        work_model: Optional[str] = Query(
            None, description="Çalışma şekli filtresi (Hibrit, Uzaktan, Ofiste)"
        ),
        job_type: Optional[str] = Query(
            None, description="İlan türü filtresi (Stajyer, Tam Zamanlı vb.)"
        ),
        candidate_level: Optional[str] = Query(
            None,
            description="Aday seviyesi filtresi (Stajyer, Mezun / Çalışan, Genç Yetenek / Program)",
        ),
        q: Optional[str] = Query(None, description="Başlık, şirket adı veya özette arama kelimesi"),
        platform: Optional[str] = Query(None, description="Kaynak platform (ör. Youthall, Toptalent)"),
        sort: Literal["newest", "deadline_asc", "deadline_desc", "company_asc"] = Query(
            "newest",
            description="Sıralama ölçütü (newest, deadline_asc, deadline_desc, company_asc)",
        ),
        page: int = Query(1, ge=1, description="Sayfa numarası (1'den başlar)"),
        limit: int = Query(20, ge=1, le=100, description="Sayfa başına ilan sayısı (en fazla 100)"),
    ) -> PaginatedJobsResponse:
        """Başvurusu açık (aktif) ilanları filtreli, sıralı ve sayfalı olarak döndürür."""
        maybe_refresh_expired()
        offset = (page - 1) * limit
        records, total = repo.search_jobs(
            department_category=department,
            city=city,
            include_nationwide=include_nationwide,
            work_model=work_model,
            job_type=job_type,
            candidate_level=candidate_level,
            search=q,
            source_platform=platform,
            active_only=True,
            sort=sort,
            limit=limit,
            offset=offset,
        )
        total_pages = math.ceil(total / limit) if total > 0 else 0
        return PaginatedJobsResponse(
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
            has_next=page < total_pages,
            items=[JobSummaryResponse.model_validate(rec) for rec in records],
        )

    @api.get("/jobs/expired", response_model=PaginatedJobsResponse, tags=["İlanlar"])
    def list_recently_expired_jobs(
        days: int = Query(30, ge=1, le=30, description="Kaç gün içinde kapanan ilanlar (en fazla 30)"),
        department: Optional[str] = Query(None, description="Bölüm filtresi"),
        city: Optional[str] = Query(None, description="Şehir filtresi"),
        include_nationwide: bool = Query(True, description="'Tüm Türkiye' ilanlarını dahil et"),
        work_model: Optional[str] = Query(None, description="Çalışma şekli filtresi"),
        job_type: Optional[str] = Query(None, description="İlan türü filtresi"),
        candidate_level: Optional[str] = Query(None, description="Aday seviyesi filtresi"),
        q: Optional[str] = Query(None, description="Arama kelimesi"),
        platform: Optional[str] = Query(None, description="Kaynak platform"),
        sort: Literal["expired_desc", "deadline_desc", "deadline_asc", "company_asc"] = Query(
            "expired_desc",
            description="Sıralama ölçütü (expired_desc, deadline_desc, deadline_asc, company_asc)",
        ),
        page: int = Query(1, ge=1, description="Sayfa numarası"),
        limit: int = Query(20, ge=1, le=100, description="Sayfa başına ilan sayısı"),
    ) -> PaginatedJobsResponse:
        """Son 30 gün içinde başvurusu kapanmış ilanları listeler."""
        maybe_refresh_expired()
        offset = (page - 1) * limit
        records, total = repo.search_recently_expired_jobs(
            days=days,
            department_category=department,
            city=city,
            include_nationwide=include_nationwide,
            work_model=work_model,
            job_type=job_type,
            candidate_level=candidate_level,
            search=q,
            source_platform=platform,
            sort=sort,
            limit=limit,
            offset=offset,
        )
        total_pages = math.ceil(total / limit) if total > 0 else 0
        return PaginatedJobsResponse(
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
            has_next=page < total_pages,
            items=[JobSummaryResponse.model_validate(rec) for rec in records],
        )

    @api.get("/jobs/{job_id}", response_model=JobDetailResponse, tags=["İlanlar"])
    def get_job_detail(job_id: int) -> JobDetailResponse:
        """Tek bir ilanın tam açıklamasını ve tüm detaylarını döndürür."""
        maybe_refresh_expired()
        record = repo.get_job_by_id(job_id)
        if record is None:
            raise HTTPException(status_code=404, detail="İlan bulunamadı.")
        return JobDetailResponse.model_validate(record)

    return api


app = create_app()
