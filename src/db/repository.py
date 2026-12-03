from datetime import date, datetime, timedelta
from typing import Dict, Iterable, List, Optional, Set, Tuple

from loguru import logger
from sqlalchemy import delete, func, literal, or_, select, update
from sqlalchemy.orm import sessionmaker

from src.db.models import JobRecord, SyncState
from src.db.session import SessionLocal
from src.models.job import RawJobListing

_PLACEHOLDER_VALUES = {"bilinmiyor", "belirtilmemiş"}


def _has_real_value(value: Optional[str]) -> bool:
    """Değerin boş veya 'Bilinmiyor' olmadığını doğrular."""
    if not value:
        return False
    return value.strip().lower() not in _PLACEHOLDER_VALUES


def _prefer_richer(new_val: Optional[str], existing_val: Optional[str]) -> Optional[str]:
    """
    Yeni değer gerçek bir bilgi taşıyorsa onu kullanır;
    boş veya 'Bilinmiyor' ise mevcut dolu veriyi korur (ezmez).
    """
    if _has_real_value(new_val):
        return new_val
    if _has_real_value(existing_val):
        return existing_val
    return new_val if new_val is not None else existing_val


def parse_deadline_date(deadline_str: Optional[str]) -> Optional[date]:
    """
    '07.12.2026', '07/12/2026' veya '2026-12-07' biçimindeki son başvuru
    metnini karşılaştırılabilir tarih (date) nesnesine çevirir.
    """
    if not deadline_str:
        return None

    cleaned = deadline_str.strip()
    if not cleaned or cleaned.lower() in _PLACEHOLDER_VALUES:
        return None

    for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned[:10], fmt).date()
        except ValueError:
            continue

    return None


class JobRepository:
    """
    İlanları veritabanına kaydeden, güncelleyen (UPSERT), aktif/süresi doldu
    durumlarını yöneten, son 30 günde kapananları sergileyen ve 30 günü
    geçen eski ilanları temizleyen katman.
    """

    def __init__(self, session_factory: sessionmaker = SessionLocal):
        self.session_factory = session_factory

    def get_sync_timestamp(self, key: str) -> Optional[datetime]:
        """Veritabanındaki sistem durum tablosundan zaman damgası okur."""
        with self.session_factory() as session:
            state = session.get(SyncState, key)
            if not state:
                return None
            try:
                return datetime.fromisoformat(state.value)
            except ValueError:
                return None

    def set_sync_timestamp(self, key: str, value: datetime) -> None:
        """Sistem durum tablosuna zaman damgası yazar (yeniden başlatmalarda kaybolmaz)."""
        with self.session_factory() as session:
            state = session.get(SyncState, key)
            iso_val = value.isoformat()
            now = datetime.now()
            if state:
                state.value = iso_val
                state.updated_at = now
            else:
                session.add(SyncState(key=key, value=iso_val, updated_at=now))
            session.commit()

    def get_known_urls(
        self,
        source_platform: Optional[str] = None,
        active_only: bool = False,
    ) -> Set[str]:
        """
        Veritabanında kayıtlı olan ilan linklerini döndürür.
        active_only=True verildiğinde sadece aktif ilanların linkleri döner;
        böylece pasife düşmüş ama sitede yeniden açılan ilanlar tekrar yakalanabilir.
        """
        with self.session_factory() as session:
            stmt = select(JobRecord.job_url)
            if source_platform:
                stmt = stmt.where(JobRecord.source_platform == source_platform)
            if active_only:
                stmt = stmt.where(JobRecord.is_active.is_(True))
            return set(session.scalars(stmt).all())

    def save_jobs(self, jobs: List[RawJobListing]) -> Tuple[int, int]:
        """
        İlan listesini veritabanına kaydeder:
        - Linki veritabanında yoksa yeni satır olarak ekler (INSERT)
        - Linki zaten kayıtlıysa bilgilerini günceller (UPDATE); geçici bir detay hatası
          veya --hizli tarama sırasında mevcut dolu alanları (full_description vb.) ezmez.
        - Son başvuru tarihine göre aktif/pasif durumunu otomatik belirler.

        Dönüş: (yeni_eklenen_sayisi, guncellenen_sayisi)
        """
        if not jobs:
            return 0, 0

        inserted = 0
        updated = 0
        urls = [str(job.job_url) for job in jobs]
        today = date.today()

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
                parsed_deadline = parse_deadline_date(job.application_deadline)
                is_active = parsed_deadline is None or parsed_deadline >= today
                expired_at = (
                    None
                    if is_active
                    else (
                        datetime.combine(parsed_deadline, datetime.min.time())
                        if parsed_deadline
                        else now
                    )
                )

                if url_str in existing_by_url:
                    record = existing_by_url[url_str]
                    had_full_desc = _has_real_value(record.full_description)
                    has_new_full_desc = _has_real_value(job.full_description)

                    record.title = job.title
                    record.company_name = job.company_name
                    record.company_logo_url = logo_str or record.company_logo_url
                    record.location = _prefer_richer(job.location, record.location)
                    record.work_model = _prefer_richer(job.work_model, record.work_model)
                    record.job_type = _prefer_richer(job.job_type, record.job_type)
                    record.full_description = _prefer_richer(job.full_description, record.full_description)
                    record.published_at = _prefer_richer(job.published_at, record.published_at)
                    record.source_department = _prefer_richer(job.source_department, record.source_department)

                    # Önceki kayıt tam detayla çekildiyse ve bu tur detaysız (--hizli / hata) geldiyse,
                    # daha kaliteli özet ve bölüm etiketlerini koru.
                    if has_new_full_desc or not had_full_desc:
                        record.short_summary = _prefer_richer(job.short_summary, record.short_summary)
                        record.department_category = job.department_category or record.department_category
                        record.eligible_departments = eligible_str or record.eligible_departments

                    effective_deadline_str = _prefer_richer(job.application_deadline, record.application_deadline)
                    effective_deadline_date = parsed_deadline or record.deadline_date
                    effective_is_active = (
                        effective_deadline_date is None or effective_deadline_date >= today
                    )
                    record.application_deadline = effective_deadline_str
                    record.deadline_date = effective_deadline_date
                    record.source_platform = job.source_platform
                    record.is_active = effective_is_active
                    if effective_is_active:
                        record.expired_at = None
                    elif record.expired_at is None:
                        record.expired_at = (
                            datetime.combine(effective_deadline_date, datetime.min.time())
                            if effective_deadline_date
                            else now
                        )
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
                        deadline_date=parsed_deadline,
                        source_department=job.source_department,
                        department_category=job.department_category,
                        eligible_departments=eligible_str,
                        source_platform=job.source_platform,
                        is_active=is_active,
                        expired_at=expired_at,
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

    def refresh_expired_jobs(self, reference_date: Optional[date] = None) -> int:
        """
        Son başvuru tarihi geçmiş aktif ilanları tüm tabloyu belleğe yüklemeden,
        doğrudan filtrelenmiş SQL sorgularıyla pasif (süresi doldu) yapar.
        """
        today = reference_date or date.today()
        now = datetime.now()
        deactivated = 0

        with self.session_factory() as session:
            # 1. Yalnızca deadline_date alanı eksik eski kayıtları tamamla (normalde 0 satır)
            missing_date_rows = session.execute(
                select(JobRecord.id, JobRecord.application_deadline).where(
                    JobRecord.deadline_date.is_(None),
                    JobRecord.application_deadline.is_not(None),
                    JobRecord.application_deadline.notin_(["Bilinmiyor", "Belirtilmemiş", ""]),
                )
            ).all()
            for row_id, deadline_str in missing_date_rows:
                parsed = parse_deadline_date(deadline_str)
                if parsed is not None:
                    session.execute(
                        update(JobRecord)
                        .where(JobRecord.id == row_id)
                        .values(deadline_date=parsed)
                    )

            # 2. Yalnızca tarihi geçmiş ve hâlâ aktif olan kayıtların id + deadline_date bilgisini çek
            expired_rows = session.execute(
                select(JobRecord.id, JobRecord.deadline_date, JobRecord.expired_at).where(
                    JobRecord.is_active.is_(True),
                    JobRecord.deadline_date.is_not(None),
                    JobRecord.deadline_date < today,
                )
            ).all()

            for row_id, d_date, existing_exp in expired_rows:
                exp_ts = existing_exp or datetime.combine(d_date, datetime.min.time())
                session.execute(
                    update(JobRecord)
                    .where(JobRecord.id == row_id)
                    .values(is_active=False, expired_at=exp_ts, updated_at=now)
                )
                deactivated += 1

            # 3. Pasif olup expired_at'i boş kalmış olası kayıtları tek sorguda doldur
            session.execute(
                update(JobRecord)
                .where(JobRecord.is_active.is_(False), JobRecord.expired_at.is_(None))
                .values(expired_at=now)
            )

            session.commit()

        if deactivated:
            logger.info(
                f"[DB] Son başvuru tarihi geçen {deactivated} ilan pasif (süresi doldu) olarak işaretlendi."
            )
        return deactivated

    def mark_missing_as_inactive(self, source_platform: str, active_urls: Iterable[str]) -> int:
        """
        Bir sitenin TAM ve HATASIZ taraması yapıldığında, artık sitede görünmeyen
        eski aktif ilanları pasif (süresi doldu / yayından kalktı) olarak işaretler.
        """
        active_url_set: Set[str] = {str(u) for u in active_urls}
        if not active_url_set:
            return 0

        now = datetime.now()
        with self.session_factory() as session:
            result = session.execute(
                update(JobRecord)
                .where(
                    JobRecord.source_platform == source_platform,
                    JobRecord.is_active.is_(True),
                    JobRecord.job_url.notin_(active_url_set),
                )
                .values(
                    is_active=False,
                    expired_at=func.coalesce(JobRecord.expired_at, now),
                    updated_at=now,
                )
            )
            deactivated = int(result.rowcount or 0)
            session.commit()

        if deactivated:
            logger.info(
                f"[DB] [{source_platform}] Artık yayında olmayan {deactivated} ilan pasif olarak işaretlendi."
            )
        return deactivated

    def purge_old_expired_jobs(self, days: int = 30, reference_time: Optional[datetime] = None) -> int:
        """
        Kapanmasının üzerinden belirtilen günden (varsayılan: 30 gün) fazla süre geçmiş
        pasif ilanları veritabanından kalıcı olarak siler.
        """
        now = reference_time or datetime.now()
        cutoff = now - timedelta(days=days)

        with self.session_factory() as session:
            result = session.execute(
                delete(JobRecord).where(
                    JobRecord.is_active.is_(False),
                    JobRecord.expired_at.is_not(None),
                    JobRecord.expired_at < cutoff,
                )
            )
            deleted_count = int(result.rowcount or 0)
            session.commit()

        if deleted_count:
            logger.info(
                f"[DB] Kapanmasının üzerinden {days} günden fazla geçen {deleted_count} eski ilan silindi."
            )
        return deleted_count

    def get_jobs(
        self,
        department_category: Optional[str] = None,
        source_platform: Optional[str] = None,
        active_only: bool = True,
        limit: int = 50,
    ) -> List[JobRecord]:
        """
        Kayıtlı ilanları isteğe bağlı kategori, platform ve aktiflik filtresiyle getirir.
        Varsayılan olarak yalnızca aktif (başvurusu açık) ilanları döndürür.
        """
        with self.session_factory() as session:
            stmt = select(JobRecord)
            if active_only:
                stmt = stmt.where(JobRecord.is_active.is_(True))
            if department_category:
                padded_eligible = (
                    literal(", ") + func.coalesce(JobRecord.eligible_departments, "") + literal(", ")
                )
                stmt = stmt.where(
                    or_(
                        JobRecord.department_category == department_category,
                        padded_eligible.contains(f", {department_category}, "),
                    )
                )
            if source_platform:
                stmt = stmt.where(JobRecord.source_platform == source_platform)
            stmt = stmt.order_by(
                JobRecord.is_active.desc(), JobRecord.updated_at.desc(), JobRecord.id.desc()
            ).limit(limit)
            return list(session.scalars(stmt).all())

    def get_recently_expired_jobs(
        self,
        days: int = 30,
        department_category: Optional[str] = None,
        source_platform: Optional[str] = None,
        limit: int = 50,
        reference_time: Optional[datetime] = None,
    ) -> List[JobRecord]:
        """
        Son X gün (varsayılan: 30 gün) içinde kapanmış ilanları en yeniden eskiye sıralar.
        Merak eden kullanıcıların yakın zamanda kaçırdığı fırsatları görmesi için kullanılır.
        """
        now = reference_time or datetime.now()
        cutoff = now - timedelta(days=days)

        with self.session_factory() as session:
            stmt = select(JobRecord).where(
                JobRecord.is_active.is_(False),
                or_(JobRecord.expired_at.is_(None), JobRecord.expired_at >= cutoff),
            )
            if department_category:
                padded_eligible = (
                    literal(", ") + func.coalesce(JobRecord.eligible_departments, "") + literal(", ")
                )
                stmt = stmt.where(
                    or_(
                        JobRecord.department_category == department_category,
                        padded_eligible.contains(f", {department_category}, "),
                    )
                )
            if source_platform:
                stmt = stmt.where(JobRecord.source_platform == source_platform)
            stmt = stmt.order_by(JobRecord.expired_at.desc(), JobRecord.id.desc()).limit(limit)
            return list(session.scalars(stmt).all())

    def count_jobs(self, active_only: Optional[bool] = None) -> int:
        """Veritabanındaki toplam, sadece aktif veya sadece pasif ilan sayısını döndürür."""
        with self.session_factory() as session:
            stmt = select(func.count(JobRecord.id))
            if active_only is True:
                stmt = stmt.where(JobRecord.is_active.is_(True))
            elif active_only is False:
                stmt = stmt.where(JobRecord.is_active.is_(False))
            result = session.scalar(stmt)
            return int(result or 0)

    def category_summary(self, active_only: bool = True) -> List[Tuple[str, int]]:
        """Kayıtlı ilanların bölüm kategorilerine göre dağılımını döndürür."""
        with self.session_factory() as session:
            stmt = select(JobRecord.department_category, func.count(JobRecord.id))
            if active_only:
                stmt = stmt.where(JobRecord.is_active.is_(True))
            rows = session.execute(
                stmt.group_by(JobRecord.department_category).order_by(func.count(JobRecord.id).desc())
            ).all()
            return [(cat or "Bilinmiyor", int(count)) for cat, count in rows]
