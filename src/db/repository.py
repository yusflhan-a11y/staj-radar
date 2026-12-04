from collections import Counter
from datetime import date, datetime, timedelta
import re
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


def _turkish_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def _turkish_title_word(word: str) -> str:
    if not word:
        return word
    first = word[0]
    rest = _turkish_lower(word[1:])
    if first == "i":
        first_up = "İ"
    elif first == "ı":
        first_up = "I"
    else:
        first_up = first.upper()
    return first_up + rest


def _turkish_case_variants(text: str) -> List[str]:
    """
    SQLite'ın yerleşik LOWER/LIKE fonksiyonu Türkçe İ/ı/Ş/Ğ harflerini büyük-küçük
    çeviremediği için aranan kelimenin Türkçe harf varyantlarını üretir.
    Örn: 'izmir' -> ['izmir', 'İzmir'], 'istanbul' -> ['istanbul', 'İstanbul']
    """
    cleaned = text.strip()
    if not cleaned:
        return []
    tr_low = _turkish_lower(cleaned)
    tr_title = " ".join(_turkish_title_word(w) for w in tr_low.split())
    tr_upper = (
        tr_low.replace("i", "İ").replace("ı", "I").upper()
    )
    variants: List[str] = []
    for v in (cleaned, tr_title, tr_low, tr_upper):
        if v and v not in variants:
            variants.append(v)
    return variants


_MONTH_NAME_TO_NUM: Dict[str, int] = {
    # Türkçe tam ve kısaltılmış / ASCII varyantlar
    "ocak": 1, "oca": 1,
    "şubat": 2, "subat": 2, "şub": 2, "sub": 2,
    "mart": 3, "mar": 3,
    "nisan": 4, "nis": 4,
    "mayıs": 5, "mayis": 5, "may": 5,
    "haziran": 6, "haz": 6,
    "temmuz": 7, "tem": 7,
    "ağustos": 8, "agustos": 8, "ağu": 8, "agu": 8,
    "eylül": 9, "eylul": 9, "eyl": 9,
    "ekim": 10, "eki": 10,
    "kasım": 11, "kasim": 11, "kas": 11,
    "aralık": 12, "aralik": 12, "ara": 12,
    # İngilizce tam ve kısaltılmış
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3,
    "april": 4, "apr": 4,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}


def parse_deadline_date(deadline_str: Optional[str]) -> Optional[date]:
    """
    Aşağıdaki tüm son başvuru biçimlerini tarih (date) nesnesine çevirir:
    - '07.12.2026', '07/12/2026', '07-12-2026'
    - '2026-12-07', '2026-12-07T23:59:59+03:00', '2026/12/07'
    - 'Son başvuru: 31.12.2026' (metin içinde gömülü tarih)
    - '31 Aralık 2026', '7 Ara 2026', '31 December 2026', 'December 31, 2026'
    """
    if not deadline_str:
        return None

    cleaned = " ".join(deadline_str.strip().split())
    if not cleaned or _turkish_lower(cleaned) in _PLACEHOLDER_VALUES:
        return None

    # 1. Metin içinde YYYY-MM-DD veya YYYY/MM/DD (ISO '2026-12-31T23:59:59' dahil)
    iso_match = re.search(r"(?<!\d)(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)", cleaned)
    if iso_match:
        y, m, d = map(int, iso_match.groups())
        try:
            return date(y, m, d)
        except ValueError:
            pass

    # 2. Metin içinde DD.MM.YYYY, DD/MM/YYYY veya DD-MM-YYYY
    dmy_match = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", cleaned)
    if dmy_match:
        d, m, y = map(int, dmy_match.groups())
        try:
            return date(y, m, d)
        except ValueError:
            pass

    # 3. Türkçe veya İngilizce ay isimli tarihler: '31 Aralık 2026' / '31 Dec 2026'
    lowered = _turkish_lower(cleaned)
    day_month_year = re.search(r"\b(\d{1,2})\s+([a-zçğıöşü]+)\.?\s+(\d{4})\b", lowered)
    if day_month_year:
        d_str, month_name, y_str = day_month_year.groups()
        month_num = _MONTH_NAME_TO_NUM.get(month_name)
        if month_num:
            try:
                return date(int(y_str), month_num, int(d_str))
            except ValueError:
                pass

    # 4. İngilizce 'December 31, 2026' biçimi
    month_day_year = re.search(r"\b([a-zçğıöşü]+)\.?\s+(\d{1,2}),?\s+(\d{4})\b", lowered)
    if month_day_year:
        month_name, d_str, y_str = month_day_year.groups()
        month_num = _MONTH_NAME_TO_NUM.get(month_name)
        if month_num:
            try:
                return date(int(y_str), month_num, int(d_str))
            except ValueError:
                pass

    return None


class JobRepository:
    """
    İlanları veritabanına kaydeden, güncelleyen (UPSERT), aktif/süresi doldu
    durumlarını yöneten, zengin filtre + sayfalama ile sorgulayan ve
    30 günü geçen eski ilanları temizleyen katman.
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
          veya --hizli tarama sırasında mevcut dolu alanları (full_description, all_locations vb.) ezmez.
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
                all_locations_str = (
                    ", ".join(job.all_locations)
                    if job.all_locations
                    else (job.location if _has_real_value(job.location) else None)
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
                    record.work_model = _prefer_richer(job.work_model, record.work_model)
                    record.job_type = _prefer_richer(job.job_type, record.job_type)
                    record.full_description = _prefer_richer(job.full_description, record.full_description)
                    record.published_at = _prefer_richer(job.published_at, record.published_at)
                    record.source_department = _prefer_richer(job.source_department, record.source_department)

                    # Önceki kayıt tam detayla çekildiyse ve bu tur detaysız (--hizli / hata) geldiyse,
                    # daha kaliteli özet, şehir listesi ve bölüm etiketlerini koru.
                    if has_new_full_desc or not had_full_desc:
                        record.location = _prefer_richer(job.location, record.location)
                        record.all_locations = _prefer_richer(all_locations_str, record.all_locations)
                        record.short_summary = _prefer_richer(job.short_summary, record.short_summary)
                        record.department_category = job.department_category or record.department_category
                        record.eligible_departments = eligible_str or record.eligible_departments
                    else:
                        record.location = _prefer_richer(record.location, job.location)
                        record.all_locations = _prefer_richer(record.all_locations, all_locations_str)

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
                        all_locations=all_locations_str,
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

    def mark_missing_as_inactive(
        self,
        source_platform: str,
        active_urls: Iterable[str],
        max_deactivation_ratio: float = 0.5,
        min_active_for_guard: int = 10,
        force: bool = False,
    ) -> Optional[int]:
        """
        Bir sitenin TAM ve HATASIZ taraması yapıldığında, artık sitede görünmeyen
        eski aktif ilanları pasif (süresi doldu / yayından kalktı) olarak işaretler.

        Güvenlik koruması: Eğer veritabanında en az 10 aktif ilan varken tek bir tarama
        bunların %50'sinden fazlasını birden pasife çekmek istiyorsa (ör. site HTML yapısı
        değişip eksik ilan döndürdüyse) işlemi durdurur, uyarı basar ve None döndürür.

        Dönüş:
        - int (>= 0): Kontrol normal tamamlandı, pasif yapılan ilan sayısı.
        - None: Güvenlik koruması tetiklendi, toplu pasifleme iptal edildi.
        """
        active_url_set: Set[str] = {str(u) for u in active_urls}
        if not active_url_set:
            return None

        now = datetime.now()
        with self.session_factory() as session:
            current_active_total = int(
                session.scalar(
                    select(func.count(JobRecord.id)).where(
                        JobRecord.source_platform == source_platform,
                        JobRecord.is_active.is_(True),
                    )
                )
                or 0
            )
            would_deactivate = int(
                session.scalar(
                    select(func.count(JobRecord.id)).where(
                        JobRecord.source_platform == source_platform,
                        JobRecord.is_active.is_(True),
                        JobRecord.job_url.notin_(active_url_set),
                    )
                )
                or 0
            )

            if (
                not force
                and current_active_total >= min_active_for_guard
                and (would_deactivate / current_active_total) > max_deactivation_ratio
            ):
                logger.warning(
                    f"[DB] [{source_platform}] GÜVENLİK KORUMASI: Tek turda {current_active_total} aktif ilanın "
                    f"{would_deactivate} tanesi ({would_deactivate / current_active_total:.0%}) pasif yapılacaktı. "
                    "Site HTML yapısı değişmiş olabileceğinden toplu pasifleme iptal edildi!"
                )
                return None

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

    @staticmethod
    def _apply_common_filters(
        stmt,
        *,
        department_category: Optional[str] = None,
        city: Optional[str] = None,
        include_nationwide: bool = True,
        work_model: Optional[str] = None,
        job_type: Optional[str] = None,
        search: Optional[str] = None,
        source_platform: Optional[str] = None,
    ):
        """Tüm sorgu metodlarının paylaştığı ortak filtreleme kuralları."""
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

        if city:
            variants = _turkish_case_variants(city)
            padded_all_loc = (
                literal(", ") + func.coalesce(JobRecord.all_locations, "") + literal(", ")
            )
            city_conditions = []
            for v in variants:
                city_conditions.append(padded_all_loc.contains(f", {v}, "))
                city_conditions.append(func.coalesce(JobRecord.location, "").contains(v))
            if include_nationwide:
                city_conditions.append(JobRecord.location == "Tüm Türkiye")
            stmt = stmt.where(or_(*city_conditions))

        if work_model:
            # 'Hibrit / Ofiste / Uzaktan' gibi birleşik yazımları da yakalamak için contains kullan
            variants = _turkish_case_variants(work_model)
            stmt = stmt.where(
                or_(*[func.coalesce(JobRecord.work_model, "").contains(v) for v in variants])
            )

        if job_type:
            variants = _turkish_case_variants(job_type)
            stmt = stmt.where(
                or_(*[func.coalesce(JobRecord.job_type, "").contains(v) for v in variants])
            )

        if search:
            variants = _turkish_case_variants(search)
            search_conditions = []
            for v in variants:
                search_conditions.append(JobRecord.title.contains(v))
                search_conditions.append(JobRecord.company_name.contains(v))
                search_conditions.append(func.coalesce(JobRecord.short_summary, "").contains(v))
            stmt = stmt.where(or_(*search_conditions))

        if source_platform:
            stmt = stmt.where(JobRecord.source_platform == source_platform)

        return stmt

    def get_job_by_id(self, job_id: int) -> Optional[JobRecord]:
        """Tek bir ilanı ID numarasına göre getirir."""
        with self.session_factory() as session:
            return session.get(JobRecord, job_id)

    def search_jobs(
        self,
        department_category: Optional[str] = None,
        city: Optional[str] = None,
        include_nationwide: bool = True,
        work_model: Optional[str] = None,
        job_type: Optional[str] = None,
        search: Optional[str] = None,
        source_platform: Optional[str] = None,
        active_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[JobRecord], int]:
        """
        Zengin filtreler + sayfalama (limit/offset) ile ilanları ve
        o filtreye uyan TOPLAM ilan sayısını birlikte döndürür.
        Dönüş: (sayfadaki_ilanlar, toplam_eslesen_sayi)
        """
        with self.session_factory() as session:
            base_stmt = select(JobRecord)
            if active_only:
                base_stmt = base_stmt.where(JobRecord.is_active.is_(True))

            filtered_stmt = self._apply_common_filters(
                base_stmt,
                department_category=department_category,
                city=city,
                include_nationwide=include_nationwide,
                work_model=work_model,
                job_type=job_type,
                search=search,
                source_platform=source_platform,
            )

            count_stmt = select(func.count()).select_from(filtered_stmt.subquery())
            total = int(session.scalar(count_stmt) or 0)

            paged_stmt = (
                filtered_stmt.order_by(
                    JobRecord.is_active.desc(), JobRecord.updated_at.desc(), JobRecord.id.desc()
                )
                .offset(offset)
                .limit(limit)
            )
            items = list(session.scalars(paged_stmt).all())
            return items, total

    def get_jobs(
        self,
        department_category: Optional[str] = None,
        city: Optional[str] = None,
        include_nationwide: bool = True,
        work_model: Optional[str] = None,
        job_type: Optional[str] = None,
        search: Optional[str] = None,
        source_platform: Optional[str] = None,
        active_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> List[JobRecord]:
        """Kayıtlı ilanları filtrelerle listeler (sadece liste döndüren kısa yol)."""
        items, _ = self.search_jobs(
            department_category=department_category,
            city=city,
            include_nationwide=include_nationwide,
            work_model=work_model,
            job_type=job_type,
            search=search,
            source_platform=source_platform,
            active_only=active_only,
            limit=limit,
            offset=offset,
        )
        return items

    def search_recently_expired_jobs(
        self,
        days: int = 30,
        department_category: Optional[str] = None,
        city: Optional[str] = None,
        include_nationwide: bool = True,
        work_model: Optional[str] = None,
        job_type: Optional[str] = None,
        search: Optional[str] = None,
        source_platform: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        reference_time: Optional[datetime] = None,
    ) -> Tuple[List[JobRecord], int]:
        """
        Son X gün (varsayılan: 30 gün) içinde kapanmış ilanları filtre + sayfalama
        ve toplam eşleşen sayı ile birlikte döndürür.
        """
        now = reference_time or datetime.now()
        cutoff = now - timedelta(days=days)

        with self.session_factory() as session:
            base_stmt = select(JobRecord).where(
                JobRecord.is_active.is_(False),
                or_(JobRecord.expired_at.is_(None), JobRecord.expired_at >= cutoff),
            )
            filtered_stmt = self._apply_common_filters(
                base_stmt,
                department_category=department_category,
                city=city,
                include_nationwide=include_nationwide,
                work_model=work_model,
                job_type=job_type,
                search=search,
                source_platform=source_platform,
            )

            count_stmt = select(func.count()).select_from(filtered_stmt.subquery())
            total = int(session.scalar(count_stmt) or 0)

            paged_stmt = (
                filtered_stmt.order_by(JobRecord.expired_at.desc(), JobRecord.id.desc())
                .offset(offset)
                .limit(limit)
            )
            items = list(session.scalars(paged_stmt).all())
            return items, total

    def get_recently_expired_jobs(
        self,
        days: int = 30,
        department_category: Optional[str] = None,
        city: Optional[str] = None,
        include_nationwide: bool = True,
        work_model: Optional[str] = None,
        job_type: Optional[str] = None,
        search: Optional[str] = None,
        source_platform: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        reference_time: Optional[datetime] = None,
    ) -> List[JobRecord]:
        """Son 30 günde kapanmış ilanları listeler."""
        items, _ = self.search_recently_expired_jobs(
            days=days,
            department_category=department_category,
            city=city,
            include_nationwide=include_nationwide,
            work_model=work_model,
            job_type=job_type,
            search=search,
            source_platform=source_platform,
            limit=limit,
            offset=offset,
            reference_time=reference_time,
        )
        return items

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
        """
        Her bölüm kategorisinde kaç ilan bulunduğunu search_jobs/get_jobs ile BİREBİR
        AYNI mantıkla (hem ana kategori hem arka plandaki eligible_departments) sayar.
        Böylece sekmede yazan sayı ile tıklandığında gelen ilan sayısı her zaman eşleşir.
        """
        with self.session_factory() as session:
            stmt = select(JobRecord.department_category, JobRecord.eligible_departments)
            if active_only:
                stmt = stmt.where(JobRecord.is_active.is_(True))
            rows = session.execute(stmt).all()

        counts: Counter[str] = Counter()
        for primary_cat, eligible_str in rows:
            matched_for_job: Set[str] = set()
            if primary_cat:
                matched_for_job.add(primary_cat.strip())
            if eligible_str:
                for part in eligible_str.split(","):
                    cleaned = part.strip()
                    if cleaned:
                        matched_for_job.add(cleaned)
            if not matched_for_job:
                matched_for_job.add("Bilinmiyor")
            for cat in matched_for_job:
                counts[cat] += 1

        return counts.most_common()
