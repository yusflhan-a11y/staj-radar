from datetime import datetime
from typing import Dict, List, Optional, Tuple

from loguru import logger
from sqlalchemy import func, literal, or_, select
from sqlalchemy.orm import sessionmaker

from src.models.job import RawJobListing
from src.db.models import JobRecord
from src.db.session import SessionLocal


class JobRepository:
    """
    İlanları veritabanına kaydeden, güncelleyen (UPSERT) ve sorgulayan katman.
    Hem SQLite hem PostgreSQL ile aynı şekilde çalışır.
    """

    def __init__(self, session_factory: sessionmaker = SessionLocal):
        self.session_factory = session_factory

    def save_jobs(self, jobs: List[RawJobListing]) -> Tuple[int, int]:
        """
        İlan listesini veritabanına kaydeder:
        - Linki veritabanında yoksa yeni satır olarak ekler (INSERT)
        - Linki zaten kayıtlıysa bilgilerini günceller (UPDATE)

        Dönüş: (yeni_eklenen_sayisi, guncellenen_sayisi)
        """
        if not jobs:
            return 0, 0

        inserted = 0
        updated = 0
        urls = [str(job.job_url) for job in jobs]

        with self.session_factory() as session:
            existing_records = session.scalars(
                select(JobRecord).where(JobRecord.job_url.in_(urls))
            ).all()
            existing_by_url: Dict[str, JobRecord] = {
                record.job_url: record for record in existing_records
            }

            now = datetime.now()
            for job in jobs:
                url_str = str(job.job_url)
                logo_str = str(job.company_logo_url) if job.company_logo_url else None
                eligible_str = (
                    ", ".join(job.eligible_departments)
                    if job.eligible_departments
                    else job.department_category
                )

                if url_str in existing_by_url:
                    record = existing_by_url[url_str]
                    record.title = job.title
                    record.company_name = job.company_name
                    record.company_logo_url = logo_str
                    record.location = job.location
                    record.work_model = job.work_model
                    record.job_type = job.job_type
                    record.short_summary = job.short_summary
                    record.full_description = job.full_description
                    record.published_at = job.published_at
                    record.application_deadline = job.application_deadline
                    record.source_department = job.source_department
                    record.department_category = job.department_category
                    record.eligible_departments = eligible_str
                    record.source_platform = job.source_platform
                    record.scraped_at = job.scraped_at
                    record.updated_at = now
                    updated += 1
                else:
                    record = JobRecord(
                        title=job.title,
                        company_name=job.company_name,
                        company_logo_url=logo_str,
                        job_url=url_str,
                        location=job.location,
                        work_model=job.work_model,
                        job_type=job.job_type,
                        short_summary=job.short_summary,
                        full_description=job.full_description,
                        published_at=job.published_at,
                        application_deadline=job.application_deadline,
                        source_department=job.source_department,
                        department_category=job.department_category,
                        eligible_departments=eligible_str,
                        source_platform=job.source_platform,
                        scraped_at=job.scraped_at,
                        created_at=now,
                        updated_at=now,
                    )
                    session.add(record)
                    existing_by_url[url_str] = record
                    inserted += 1

            session.commit()

        logger.success(
            f"[DB] Kayıt tamamlandı: {inserted} yeni ilan eklendi, {updated} mevcut ilan güncellendi."
        )
        return inserted, updated

    def get_jobs(
        self,
        department_category: Optional[str] = None,
        source_platform: Optional[str] = None,
        limit: int = 50,
    ) -> List[JobRecord]:
        """
        Kayıtlı ilanları isteğe bağlı kategori ve platform filtresiyle getirir.
        Kategori filtresi hem görünen ana etikete hem de arka plandaki tüm uygun
        bölümlere (eligible_departments) bakar.
        """
        with self.session_factory() as session:
            stmt = select(JobRecord)
            if department_category:
                padded_eligible = literal(", ") + func.coalesce(JobRecord.eligible_departments, "") + literal(", ")
                stmt = stmt.where(
                    or_(
                        JobRecord.department_category == department_category,
                        padded_eligible.contains(f", {department_category}, "),
                    )
                )
            if source_platform:
                stmt = stmt.where(JobRecord.source_platform == source_platform)
            stmt = stmt.order_by(JobRecord.updated_at.desc(), JobRecord.id.desc()).limit(limit)
            return list(session.scalars(stmt).all())

    def count_jobs(self) -> int:
        """Veritabanındaki toplam kayıtlı ilan sayısını döndürür."""
        with self.session_factory() as session:
            result = session.scalar(select(func.count(JobRecord.id)))
            return int(result or 0)

    def category_summary(self) -> List[Tuple[str, int]]:
        """Kayıtlı ilanların bölüm kategorilerine göre dağılımını döndürür."""
        with self.session_factory() as session:
            rows = session.execute(
                select(JobRecord.department_category, func.count(JobRecord.id))
                .group_by(JobRecord.department_category)
                .order_by(func.count(JobRecord.id).desc())
            ).all()
            return [(cat or "Belirtilmemiş", int(count)) for cat, count in rows]
