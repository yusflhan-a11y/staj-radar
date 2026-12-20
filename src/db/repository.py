from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import json
import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from loguru import logger
from sqlalchemy import case, delete, func, literal, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from src.auth import merge_user_sync_state, normalize_email
from src.db.models import (
    JobRecord,
    PushSubscriptionRecord,
    SyncState,
    UserRecord,
    UserSessionRecord,
    UserStateRecord,
)
from src.db.session import SessionLocal
from src.models.job import RawJobListing
from src.pipeline.deduplicator import (
    are_fuzzy_duplicate,
    build_dedup_key,
    normalize_company_name,
)
from src.pipeline.university_filter import (
    CANDIDATE_LEVEL_ORDER,
    classify_candidate_level,
    is_university_level_job,
)

_PLACEHOLDER_VALUES = {"bilinmiyor", "belirtilmemiş"}

ACTIVE_SORT_OPTIONS: Tuple[str, ...] = ("newest", "deadline_asc", "deadline_desc", "company_asc")
EXPIRED_SORT_OPTIONS: Tuple[str, ...] = (
    "expired_desc",
    "deadline_desc",
    "deadline_asc",
    "company_asc",
)


def parse_alternate_urls(raw: Optional[str]) -> List[Dict[str, str]]:
    """Veritabanındaki JSON alternate_urls metnini güvenli şekilde listeye çevirir."""
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []
    items: List[Dict[str, str]] = []
    seen_urls: Set[str] = set()
    for entry in parsed:
        if not isinstance(entry, dict):
            continue
        url = str(entry.get("url") or "").strip()
        platform = str(entry.get("platform") or "").strip()
        if url and platform and url not in seen_urls:
            seen_urls.add(url)
            items.append({"platform": platform, "url": url})
    return items


def _serialize_alternate_urls(items: List[Dict[str, str]]) -> Optional[str]:
    if not items:
        return None
    return json.dumps(items, ensure_ascii=False)


def _merge_alternate_source(
    raw: Optional[str],
    platform: str,
    url: str,
    primary_url: Optional[str] = None,
) -> Optional[str]:
    items = parse_alternate_urls(raw)
    clean_primary = (primary_url or "").strip()
    if clean_primary:
        items = [it for it in items if it["url"] != clean_primary]
    clean_url = (url or "").strip()
    clean_platform = (platform or "").strip()
    if (
        clean_url
        and clean_platform
        and clean_url != clean_primary
        and all(it["url"] != clean_url for it in items)
    ):
        items.append({"platform": clean_platform, "url": clean_url})
    return _serialize_alternate_urls(items)


def _merge_csv_tokens(primary: Optional[str], secondary: Optional[str]) -> Optional[str]:
    """Virgülle ayrılmış iki değer listesini sıra koruyarak tekilleştirip birleştirir."""
    tokens: List[str] = []
    seen_lower: Set[str] = set()
    for src in (primary, secondary):
        if not src or not _has_real_value(src):
            continue
        for part in src.split(","):
            cleaned = part.strip()
            if not cleaned:
                continue
            low = _turkish_lower(cleaned)
            if low not in seen_lower:
                seen_lower.add(low)
                tokens.append(cleaned)
    return ", ".join(tokens) if tokens else _prefer_richer(primary, secondary)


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
        Veritabanında kayıtlı olan ilan linklerini (çapraz platformla birleştirilmiş
        alternatif linkler dahil) döndürür.
        active_only=True verildiğinde sadece aktif ilanların linkleri döner.
        """
        with self.session_factory() as session:
            stmt = select(
                JobRecord.source_platform,
                JobRecord.job_url,
                JobRecord.alternate_urls,
            )
            if active_only:
                stmt = stmt.where(JobRecord.is_active.is_(True))
            rows = session.execute(stmt).all()

        urls: Set[str] = set()
        for primary_platform, primary_url, alt_raw in rows:
            if source_platform is None or primary_platform == source_platform:
                urls.add(primary_url)
            for alt in parse_alternate_urls(alt_raw):
                if source_platform is None or alt.get("platform") == source_platform:
                    urls.add(alt["url"])
        return urls

    @staticmethod
    def _merge_payload_into_record(
        record: JobRecord,
        *,
        title: str,
        company_name: str,
        logo_str: Optional[str],
        url_str: str,
        location: Optional[str],
        all_locations_str: Optional[str],
        work_model: Optional[str],
        job_type: Optional[str],
        candidate_level: Optional[str] = None,
        short_summary: Optional[str],
        full_description: Optional[str],
        published_at: Optional[str],
        application_deadline: Optional[str],
        parsed_deadline: Optional[date],
        source_department: Optional[str],
        department_category: Optional[str],
        eligible_str: Optional[str],
        source_platform: str,
        scraped_at: datetime,
        dedup_key: str,
        now: datetime,
        today: date,
    ) -> bool:
        """
        Gelen bir ilanı mevcut JobRecord satırıyla veri kaybı olmadan birleştirir.
        Çapraz platform eşleşmesinde birincil platform/URL korunur, yeni kaynak alternate_urls'e eklenir.
        Dönüş: True ise çapraz platform birleştirmesi yapılmıştır.
        """
        is_cross_platform = record.job_url != url_str
        had_full_desc = _has_real_value(record.full_description)
        has_new_full_desc = _has_real_value(full_description)

        if not is_cross_platform or (has_new_full_desc and not had_full_desc):
            record.title = title
            record.company_name = company_name

        record.company_logo_url = record.company_logo_url or logo_str if is_cross_platform else (logo_str or record.company_logo_url)
        record.work_model = _prefer_richer(work_model, record.work_model)
        record.job_type = _prefer_richer(job_type, record.job_type)
        record.candidate_level = _prefer_richer(candidate_level, record.candidate_level)
        record.full_description = _prefer_richer(full_description, record.full_description)
        record.published_at = _prefer_richer(published_at, record.published_at)
        record.source_department = _prefer_richer(source_department, record.source_department)

        if is_cross_platform:
            record.all_locations = _merge_csv_tokens(record.all_locations, all_locations_str)
            record.eligible_departments = _merge_csv_tokens(
                record.eligible_departments, eligible_str
            )
            if has_new_full_desc and not had_full_desc:
                record.location = _prefer_richer(location, record.location)
                record.short_summary = _prefer_richer(short_summary, record.short_summary)
                record.department_category = department_category or record.department_category
            else:
                record.location = _prefer_richer(record.location, location)
                record.short_summary = _prefer_richer(record.short_summary, short_summary)
                if (
                    record.department_category in (None, "", "Genel / Çok Disiplinli")
                    and department_category
                ):
                    record.department_category = department_category
        elif has_new_full_desc or not had_full_desc:
            record.location = _prefer_richer(location, record.location)
            record.all_locations = _prefer_richer(all_locations_str, record.all_locations)
            record.short_summary = _prefer_richer(short_summary, record.short_summary)
            record.department_category = department_category or record.department_category
            record.eligible_departments = eligible_str or record.eligible_departments
        else:
            record.location = _prefer_richer(record.location, location)
            record.all_locations = _prefer_richer(record.all_locations, all_locations_str)

        if parsed_deadline is not None and record.deadline_date is not None:
            if is_cross_platform:
                if parsed_deadline > record.deadline_date:
                    effective_deadline_str = application_deadline
                    effective_deadline_date = parsed_deadline
                elif record.deadline_date > parsed_deadline:
                    effective_deadline_str = record.application_deadline
                    effective_deadline_date = record.deadline_date
                else:
                    effective_deadline_str = _prefer_richer(
                        record.application_deadline, application_deadline
                    )
                    effective_deadline_date = record.deadline_date
            else:
                effective_deadline_str = application_deadline
                effective_deadline_date = parsed_deadline
        elif parsed_deadline is not None:
            effective_deadline_str = application_deadline
            effective_deadline_date = parsed_deadline
        elif record.deadline_date is not None:
            effective_deadline_str = record.application_deadline
            effective_deadline_date = record.deadline_date
        else:
            effective_deadline_str = _prefer_richer(
                application_deadline, record.application_deadline
            )
            effective_deadline_date = None

        effective_is_active = (
            effective_deadline_date is None or effective_deadline_date >= today
        )
        record.application_deadline = effective_deadline_str
        record.deadline_date = effective_deadline_date
        record.dedup_key = record.dedup_key or dedup_key

        if is_cross_platform:
            record.alternate_urls = _merge_alternate_source(
                record.alternate_urls,
                source_platform,
                url_str,
                primary_url=record.job_url,
            )
        else:
            record.source_platform = source_platform

        record.is_active = effective_is_active
        if effective_is_active:
            record.expired_at = None
        elif record.expired_at is None:
            record.expired_at = (
                datetime.combine(effective_deadline_date, datetime.min.time())
                if effective_deadline_date
                else now
            )
        record.scraped_at = max(record.scraped_at, scraped_at) if record.scraped_at else scraped_at
        record.updated_at = now
        return is_cross_platform

    @staticmethod
    def _find_matching_record(
        *,
        url_str: str,
        company_name: str,
        title: str,
        job_dedup_key: str,
        norm_company: str,
        by_url: Dict[str, JobRecord],
        by_alt_url: Dict[str, JobRecord],
        by_dedup_key: Dict[str, JobRecord],
        by_norm_company: Dict[str, List[JobRecord]],
    ) -> Optional[JobRecord]:
        if url_str in by_url:
            return by_url[url_str]
        if url_str in by_alt_url:
            return by_alt_url[url_str]
        if job_dedup_key in by_dedup_key:
            return by_dedup_key[job_dedup_key]
        for candidate in by_norm_company.get(norm_company, []):
            if are_fuzzy_duplicate(
                company_name, title, candidate.company_name, candidate.title
            ):
                return candidate
        return None

    def save_jobs(self, jobs: List[RawJobListing]) -> Tuple[int, int]:
        """
        İlan listesini veritabanına kaydeder:
        - Aynı URL varsa günceller (UPDATE); sığ taramalarda mevcut dolu alanları ezmez.
        - Farklı siteden aynı şirketin aynı ilanı gelirse (çapraz platform mükerrer),
          yeni satır açmaz; tek bir ana ilanda birleştirip diğer kaynağı alternate_urls'e ekler.
        - Yeni ilanları INSERT eder ve son başvuru tarihine göre aktif/pasif belirler.

        Dönüş: (yeni_eklenen_sayisi, guncellenen_sayisi)
        """
        inserted, updated, _ = self.save_jobs_with_inserted(jobs)
        return inserted, updated

    def save_jobs_with_inserted(
        self, jobs: List[RawJobListing]
    ) -> Tuple[int, int, List[JobRecord]]:
        """
        save_jobs ile aynı UPSERT işlemini yürütür; ek olarak yeni eklenen
        JobRecord nesnelerini (veritabanı ID'leri atanmış halde) döndürür.
        """
        if not jobs:
            return 0, 0, []

        inserted = 0
        updated = 0
        new_records: List[JobRecord] = []
        today = date.today()

        with self.session_factory() as session:
            key_rows = session.execute(
                select(
                    JobRecord.id,
                    JobRecord.company_name,
                    JobRecord.title,
                    JobRecord.dedup_key,
                    JobRecord.job_url,
                    JobRecord.alternate_urls,
                ).order_by(JobRecord.id.asc())
            ).all()

            id_by_url: Dict[str, int] = {}
            id_by_alt_url: Dict[str, int] = {}
            id_by_dedup_key: Dict[str, int] = {}
            candidates_by_norm_company: Dict[str, List[Tuple[int, str, str]]] = defaultdict(list)

            for row_id, c_name, r_title, raw_dkey, j_url, alt_raw in key_rows:
                dkey = raw_dkey or build_dedup_key(c_name, r_title)
                if not raw_dkey:
                    session.execute(
                        update(JobRecord).where(JobRecord.id == row_id).values(dedup_key=dkey)
                    )
                id_by_url[j_url] = row_id
                id_by_dedup_key.setdefault(dkey, row_id)
                candidates_by_norm_company[normalize_company_name(c_name)].append(
                    (row_id, c_name, r_title)
                )
                for alt in parse_alternate_urls(alt_raw):
                    id_by_alt_url[alt["url"]] = row_id

            matched_ids: Set[int] = set()
            for job in jobs:
                url_str = str(job.job_url)
                if url_str in id_by_url:
                    matched_ids.add(id_by_url[url_str])
                    continue
                if url_str in id_by_alt_url:
                    matched_ids.add(id_by_alt_url[url_str])
                    continue
                job_dedup_key = build_dedup_key(job.company_name, job.title)
                if job_dedup_key in id_by_dedup_key:
                    matched_ids.add(id_by_dedup_key[job_dedup_key])
                    continue
                norm_company = normalize_company_name(job.company_name)
                for cand_id, cand_company, cand_title in candidates_by_norm_company.get(
                    norm_company, []
                ):
                    if are_fuzzy_duplicate(
                        job.company_name, job.title, cand_company, cand_title
                    ):
                        matched_ids.add(cand_id)
                        break

            by_url: Dict[str, JobRecord] = {}
            by_alt_url: Dict[str, JobRecord] = {}
            by_dedup_key: Dict[str, JobRecord] = {}
            by_norm_company: Dict[str, List[JobRecord]] = defaultdict(list)

            if matched_ids:
                sorted_matched_ids = sorted(matched_ids)
                existing_records: List[JobRecord] = []
                for i in range(0, len(sorted_matched_ids), 500):
                    chunk = sorted_matched_ids[i : i + 500]
                    existing_records.extend(
                        session.scalars(
                            select(JobRecord)
                            .where(JobRecord.id.in_(chunk))
                            .order_by(JobRecord.id.asc())
                        ).all()
                    )
                for rec in existing_records:
                    if not rec.dedup_key:
                        rec.dedup_key = build_dedup_key(rec.company_name, rec.title)
                    by_url[rec.job_url] = rec
                    by_dedup_key.setdefault(rec.dedup_key, rec)
                    by_norm_company[normalize_company_name(rec.company_name)].append(rec)
                    for alt in parse_alternate_urls(rec.alternate_urls):
                        by_alt_url[alt["url"]] = rec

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
                job_dedup_key = build_dedup_key(job.company_name, job.title)
                norm_company = normalize_company_name(job.company_name)

                matched = self._find_matching_record(
                    url_str=url_str,
                    company_name=job.company_name,
                    title=job.title,
                    job_dedup_key=job_dedup_key,
                    norm_company=norm_company,
                    by_url=by_url,
                    by_alt_url=by_alt_url,
                    by_dedup_key=by_dedup_key,
                    by_norm_company=by_norm_company,
                )

                if matched is not None:
                    merged_cross = self._merge_payload_into_record(
                        matched,
                        title=job.title,
                        company_name=job.company_name,
                        logo_str=logo_str,
                        url_str=url_str,
                        location=job.location,
                        all_locations_str=all_locations_str,
                        work_model=job.work_model,
                        job_type=job.job_type,
                        candidate_level=job.candidate_level or classify_candidate_level(job),
                        short_summary=job.short_summary,
                        full_description=job.full_description,
                        published_at=job.published_at,
                        application_deadline=job.application_deadline,
                        parsed_deadline=parsed_deadline,
                        source_department=job.source_department,
                        department_category=job.department_category,
                        eligible_str=eligible_str,
                        source_platform=job.source_platform,
                        scraped_at=job.scraped_at,
                        dedup_key=job_dedup_key,
                        now=now,
                        today=today,
                    )
                    if merged_cross:
                        by_alt_url[url_str] = matched
                        logger.info(
                            f"[DB] Çapraz platform mükerrer birleştirildi: "
                            f"{job.company_name} — {job.title} "
                            f"({job.source_platform} -> {matched.source_platform})"
                        )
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
                        candidate_level=job.candidate_level or classify_candidate_level(job),
                        short_summary=job.short_summary,
                        full_description=job.full_description,
                        published_at=job.published_at,
                        application_deadline=job.application_deadline,
                        deadline_date=parsed_deadline,
                        source_department=job.source_department,
                        department_category=job.department_category,
                        eligible_departments=eligible_str,
                        dedup_key=job_dedup_key,
                        alternate_urls=None,
                        source_platform=job.source_platform,
                        is_active=is_active,
                        expired_at=expired_at,
                        scraped_at=job.scraped_at,
                        created_at=now,
                        updated_at=now,
                    )
                    session.add(record)
                    new_records.append(record)
                    by_url[url_str] = record
                    by_dedup_key.setdefault(job_dedup_key, record)
                    by_norm_company[norm_company].append(record)
                    inserted += 1

            session.commit()
            for rec in new_records:
                session.refresh(rec)

        logger.success(
            f"[DB] Kayıt tamamlandı: {inserted} yeni ilan eklendi, {updated} mevcut ilan güncellendi."
        )
        return inserted, updated, new_records

    def deduplicate_existing_jobs(self) -> int:
        """
        Mevcut veritabanındaki tüm satırlara dedup_key doldurur ve önceden farklı
        sitelerden ayrı satır olarak kaydedilmiş mükerrer ilanları tek satırda birleştirir.
        Dönüş: birleştirilip temizlenen fazla satır sayısı.
        """
        merged_count = 0
        now = datetime.now()
        today = date.today()

        with self.session_factory() as session:
            rows = session.execute(
                select(
                    JobRecord.id,
                    JobRecord.company_name,
                    JobRecord.title,
                    JobRecord.dedup_key,
                ).order_by(JobRecord.is_active.desc(), JobRecord.id.asc())
            ).all()
            by_dedup_key: Dict[str, int] = {}
            by_norm_company: Dict[str, List[Tuple[int, str, str]]] = defaultdict(list)
            duplicate_pairs: List[Tuple[int, int]] = []
            null_dedup_updates: List[Tuple[int, str]] = []

            for row_id, company_name, title, existing_dedup_key in rows:
                rec_key = existing_dedup_key or build_dedup_key(company_name, title)
                if not existing_dedup_key:
                    null_dedup_updates.append((row_id, rec_key))
                norm_company = normalize_company_name(company_name)

                canonical_id: Optional[int] = by_dedup_key.get(rec_key)
                if canonical_id is None:
                    for cand_id, cand_company, cand_title in by_norm_company.get(
                        norm_company, []
                    ):
                        if are_fuzzy_duplicate(
                            company_name, title, cand_company, cand_title
                        ):
                            canonical_id = cand_id
                            break

                if canonical_id is not None and canonical_id != row_id:
                    duplicate_pairs.append((canonical_id, row_id))
                else:
                    by_dedup_key.setdefault(rec_key, row_id)
                    by_norm_company[norm_company].append((row_id, company_name, title))

            if not duplicate_pairs and not null_dedup_updates:
                return 0

            dup_id_set = {dup_id for _, dup_id in duplicate_pairs}
            for row_id, rec_key in null_dedup_updates:
                if row_id not in dup_id_set:
                    session.execute(
                        update(JobRecord)
                        .where(JobRecord.id == row_id)
                        .values(dedup_key=rec_key)
                    )

            if duplicate_pairs:
                ids_to_load = sorted({cid for cid, _ in duplicate_pairs} | dup_id_set)
                records_by_id: Dict[int, JobRecord] = {}
                for i in range(0, len(ids_to_load), 500):
                    chunk = ids_to_load[i : i + 500]
                    for rec in session.scalars(
                        select(JobRecord).where(JobRecord.id.in_(chunk))
                    ).all():
                        records_by_id[rec.id] = rec

                for canonical_id, dup_id in duplicate_pairs:
                    canonical = records_by_id[canonical_id]
                    rec = records_by_id[dup_id]
                    rec_key = canonical.dedup_key or build_dedup_key(
                        canonical.company_name, canonical.title
                    )
                    canonical.dedup_key = rec_key
                    self._merge_payload_into_record(
                        canonical,
                        title=rec.title,
                        company_name=rec.company_name,
                        logo_str=rec.company_logo_url,
                        url_str=rec.job_url,
                        location=rec.location,
                        all_locations_str=rec.all_locations,
                        work_model=rec.work_model,
                        job_type=rec.job_type,
                        candidate_level=rec.candidate_level,
                        short_summary=rec.short_summary,
                        full_description=rec.full_description,
                        published_at=rec.published_at,
                        application_deadline=rec.application_deadline,
                        parsed_deadline=rec.deadline_date,
                        source_department=rec.source_department,
                        department_category=rec.department_category,
                        eligible_str=rec.eligible_departments,
                        source_platform=rec.source_platform,
                        scraped_at=rec.scraped_at,
                        dedup_key=rec_key,
                        now=now,
                        today=today,
                    )
                    canonical_url = (canonical.job_url or "").strip()
                    for alt in parse_alternate_urls(rec.alternate_urls):
                        alt_url = alt.get("url", "").strip()
                        if not alt_url or alt_url == canonical_url:
                            continue
                        canonical.alternate_urls = _merge_alternate_source(
                            canonical.alternate_urls,
                            alt["platform"],
                            alt_url,
                            primary_url=canonical_url,
                        )
                    session.delete(rec)
                    merged_count += 1

            session.commit()

        if merged_count:
            logger.info(
                f"[DB] Veritabanı temizliği: {merged_count} çapraz platform mükerrer ilan birleştirildi."
            )
        return merged_count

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
            candidate_rows = session.execute(
                select(
                    JobRecord.id,
                    JobRecord.source_platform,
                    JobRecord.job_url,
                    JobRecord.alternate_urls,
                ).where(
                    JobRecord.is_active.is_(True),
                    or_(
                        JobRecord.source_platform == source_platform,
                        JobRecord.alternate_urls.is_not(None),
                    ),
                )
            ).all()

            total_on_platform = 0
            missing_on_platform = 0
            affected_ids: List[int] = []

            for row_id, primary_platform, primary_url, alt_raw in candidate_rows:
                alts = parse_alternate_urls(alt_raw)
                plat_urls: List[str] = []
                if primary_platform == source_platform:
                    plat_urls.append(primary_url)
                for alt in alts:
                    if alt["platform"] == source_platform:
                        plat_urls.append(alt["url"])

                if not plat_urls:
                    continue

                total_on_platform += 1
                if not any(u in active_url_set for u in plat_urls):
                    missing_on_platform += 1

                has_dead_primary = (
                    primary_platform == source_platform and primary_url not in active_url_set
                )
                has_dead_alt = any(
                    alt["platform"] == source_platform and alt["url"] not in active_url_set
                    for alt in alts
                )
                if has_dead_primary or has_dead_alt:
                    affected_ids.append(row_id)

            if (
                not force
                and total_on_platform >= min_active_for_guard
                and (missing_on_platform / total_on_platform) > max_deactivation_ratio
            ):
                logger.warning(
                    f"[DB] [{source_platform}] GÜVENLİK KORUMASI: Tek turda {total_on_platform} aktif ilanın "
                    f"{missing_on_platform} tanesi ({missing_on_platform / total_on_platform:.0%}) pasif yapılacaktı. "
                    "Site HTML yapısı değişmiş olabileceğinden toplu pasifleme iptal edildi!"
                )
                return None

            if not affected_ids:
                return 0

            existing_primary_urls: Set[str] = set(
                session.scalars(select(JobRecord.job_url)).all()
            )
            sorted_affected_ids = sorted(affected_ids)
            affected_records: List[JobRecord] = []
            for i in range(0, len(sorted_affected_ids), 500):
                chunk = sorted_affected_ids[i : i + 500]
                affected_records.extend(
                    session.scalars(
                        select(JobRecord)
                        .where(JobRecord.id.in_(chunk))
                        .order_by(JobRecord.id.asc())
                    ).all()
                )

            deactivated = 0
            for rec in affected_records:
                alts = parse_alternate_urls(rec.alternate_urls)
                remaining_alts = [
                    alt
                    for alt in alts
                    if not (
                        alt["platform"] == source_platform
                        and alt["url"] not in active_url_set
                    )
                ]
                alts_changed = len(remaining_alts) != len(alts)

                if rec.source_platform == source_platform and rec.job_url not in active_url_set:
                    promotable_idx: Optional[int] = None
                    for idx, alt in enumerate(remaining_alts):
                        if alt["url"] not in existing_primary_urls:
                            promotable_idx = idx
                            break

                    if promotable_idx is not None:
                        promoted = remaining_alts.pop(promotable_idx)
                        existing_primary_urls.add(promoted["url"])
                        rec.source_platform = promoted["platform"]
                        rec.job_url = promoted["url"]
                        rec.alternate_urls = _serialize_alternate_urls(remaining_alts)
                        rec.is_active = True
                        rec.updated_at = now
                    else:
                        if alts_changed:
                            rec.alternate_urls = _serialize_alternate_urls(remaining_alts)
                        rec.is_active = False
                        rec.expired_at = rec.expired_at or now
                        rec.updated_at = now
                        deactivated += 1
                elif alts_changed:
                    rec.alternate_urls = _serialize_alternate_urls(remaining_alts)
                    rec.updated_at = now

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
        candidate_level: Optional[str] = None,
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
            padded_loc = (
                literal(", ") + func.coalesce(JobRecord.location, "") + literal(", ")
            )
            city_conditions = []
            for v in variants:
                city_conditions.append(padded_all_loc.contains(f", {v}, "))
                city_conditions.append(padded_loc.contains(f", {v}, "))
                city_conditions.append(padded_loc.contains(f", {v} (+"))
                city_conditions.append(padded_loc.contains(f", {v} "))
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

        if candidate_level:
            clean_level = candidate_level.strip()
            if clean_level:
                stmt = stmt.where(JobRecord.candidate_level == clean_level)

        if search:
            variants = _turkish_case_variants(search)
            search_conditions = []
            for v in variants:
                search_conditions.append(JobRecord.title.contains(v))
                search_conditions.append(JobRecord.company_name.contains(v))
                search_conditions.append(func.coalesce(JobRecord.short_summary, "").contains(v))
            stmt = stmt.where(or_(*search_conditions))

        if source_platform:
            alt_col = func.coalesce(JobRecord.alternate_urls, "")
            stmt = stmt.where(
                or_(
                    JobRecord.source_platform == source_platform,
                    alt_col.contains(f'"platform": "{source_platform}"'),
                    alt_col.contains(f'"platform":"{source_platform}"'),
                )
            )

        return stmt

    @staticmethod
    def _order_clauses(sort: str, is_expired: bool = False):
        """Taşınabilir (SQLite + PostgreSQL) sıralama ifadelerini döndürür."""
        nulls_last_deadline = case((JobRecord.deadline_date.is_(None), 1), else_=0).asc()

        if sort == "newest":
            return [JobRecord.is_active.desc(), JobRecord.updated_at.desc(), JobRecord.id.desc()]
        if sort == "expired_desc":
            return [JobRecord.expired_at.desc(), JobRecord.id.desc()]
        if sort == "deadline_asc":
            return [nulls_last_deadline, JobRecord.deadline_date.asc(), JobRecord.id.desc()]
        if sort == "deadline_desc":
            return [nulls_last_deadline, JobRecord.deadline_date.desc(), JobRecord.id.desc()]
        if sort == "company_asc":
            return [func.lower(JobRecord.company_name).asc(), JobRecord.id.desc()]

        allowed = EXPIRED_SORT_OPTIONS if is_expired else ACTIVE_SORT_OPTIONS
        raise ValueError(f"Geçersiz sıralama ölçütü: {sort}. Geçerli seçenekler: {allowed}")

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
        candidate_level: Optional[str] = None,
        search: Optional[str] = None,
        source_platform: Optional[str] = None,
        active_only: bool = True,
        sort: str = "newest",
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[JobRecord], int]:
        """
        Zengin filtreler + sıralama + sayfalama (limit/offset) ile ilanları ve
        o filtreye uyan TOPLAM ilan sayısını birlikte döndürür.
        Dönüş: (sayfadaki_ilanlar, toplam_eslesen_sayi)
        """
        order_clauses = self._order_clauses(sort, is_expired=False)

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
                candidate_level=candidate_level,
                search=search,
                source_platform=source_platform,
            )

            count_stmt = select(func.count()).select_from(filtered_stmt.subquery())
            total = int(session.scalar(count_stmt) or 0)

            paged_stmt = filtered_stmt.order_by(*order_clauses).offset(offset).limit(limit)
            items = list(session.scalars(paged_stmt).all())
            return items, total

    def get_jobs(
        self,
        department_category: Optional[str] = None,
        city: Optional[str] = None,
        include_nationwide: bool = True,
        work_model: Optional[str] = None,
        job_type: Optional[str] = None,
        candidate_level: Optional[str] = None,
        search: Optional[str] = None,
        source_platform: Optional[str] = None,
        active_only: bool = True,
        sort: str = "newest",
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
            candidate_level=candidate_level,
            search=search,
            source_platform=source_platform,
            active_only=active_only,
            sort=sort,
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
        candidate_level: Optional[str] = None,
        search: Optional[str] = None,
        source_platform: Optional[str] = None,
        sort: str = "expired_desc",
        limit: int = 50,
        offset: int = 0,
        reference_time: Optional[datetime] = None,
    ) -> Tuple[List[JobRecord], int]:
        """
        Son X gün (varsayılan: 30 gün) içinde kapanmış ilanları filtre + sıralama +
        sayfalama ve toplam eşleşen sayı ile birlikte döndürür.
        """
        order_clauses = self._order_clauses(sort, is_expired=True)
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
                candidate_level=candidate_level,
                search=search,
                source_platform=source_platform,
            )

            count_stmt = select(func.count()).select_from(filtered_stmt.subquery())
            total = int(session.scalar(count_stmt) or 0)

            paged_stmt = filtered_stmt.order_by(*order_clauses).offset(offset).limit(limit)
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
        candidate_level: Optional[str] = None,
        search: Optional[str] = None,
        source_platform: Optional[str] = None,
        sort: str = "expired_desc",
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
            candidate_level=candidate_level,
            search=search,
            source_platform=source_platform,
            sort=sort,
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

    def get_filter_options(self, active_only: bool = True) -> Dict[str, object]:
        """
        Arayüzün sabit liste yazmadan filtre seçeneklerini dinamik doldurabilmesi
        için mevcut platform, şehir, çalışma şekli, ilan türü ve sıralama seçeneklerini döndürür.
        """
        with self.session_factory() as session:
            stmt = select(
                JobRecord.source_platform,
                JobRecord.alternate_urls,
                JobRecord.location,
                JobRecord.all_locations,
                JobRecord.work_model,
                JobRecord.job_type,
                JobRecord.candidate_level,
            )
            if active_only:
                stmt = stmt.where(JobRecord.is_active.is_(True))
            rows = session.execute(stmt).all()

        platform_counts: Counter[str] = Counter()
        cities_set: Set[str] = set()
        work_models_set: Set[str] = set()
        job_types_set: Set[str] = set()
        candidate_levels_set: Set[str] = set()

        for primary_platform, alt_raw, loc, all_loc, wm, jt, cl in rows:
            platforms_for_job: Set[str] = set()
            if primary_platform:
                platforms_for_job.add(primary_platform.strip())
            for alt in parse_alternate_urls(alt_raw):
                if alt.get("platform"):
                    platforms_for_job.add(alt["platform"].strip())
            for plat in platforms_for_job:
                platform_counts[plat] += 1

            loc_source = all_loc if _has_real_value(all_loc) else loc
            if _has_real_value(loc_source):
                for part in str(loc_source).split(","):
                    cleaned = part.strip()
                    if (
                        cleaned
                        and _turkish_lower(cleaned) not in _PLACEHOLDER_VALUES
                        and _turkish_lower(cleaned) != "tüm türkiye"
                        and "(+" not in cleaned
                    ):
                        cities_set.add(cleaned)

            if _has_real_value(wm):
                for part in str(wm).split("/"):
                    cleaned = part.strip()
                    if cleaned and _turkish_lower(cleaned) not in _PLACEHOLDER_VALUES:
                        work_models_set.add(cleaned)

            if _has_real_value(jt):
                cleaned = str(jt).strip()
                if cleaned and _turkish_lower(cleaned) not in _PLACEHOLDER_VALUES:
                    job_types_set.add(cleaned)

            if _has_real_value(cl):
                cleaned = str(cl).strip()
                if cleaned and _turkish_lower(cleaned) not in _PLACEHOLDER_VALUES:
                    candidate_levels_set.add(cleaned)

        ordered_levels = [lvl for lvl in CANDIDATE_LEVEL_ORDER if lvl in candidate_levels_set]
        extra_levels = sorted(
            (lvl for lvl in candidate_levels_set if lvl not in CANDIDATE_LEVEL_ORDER),
            key=_turkish_lower,
        )

        return {
            "platforms": platform_counts.most_common(),
            "cities": sorted(cities_set, key=_turkish_lower),
            "work_models": sorted(work_models_set, key=_turkish_lower),
            "job_types": sorted(job_types_set, key=_turkish_lower),
            "candidate_levels": ordered_levels + extra_levels,
            "sort_options": list(ACTIVE_SORT_OPTIONS),
        }

    def prune_non_university_and_backfill_levels(self) -> Tuple[int, int]:
        """
        Veritabanındaki tüm ilanları denetler:
        - is_university_level_job(rec) kontrolünden geçemeyen satırları siler.
        - Kalan tüm satırlarda candidate_level alanını classify_candidate_level(rec) ile günceller.
        Dönüş: (silinen_sayisi, guncellenen_sayisi)
        """
        removed_count = 0
        updated_count = 0

        with self.session_factory() as session:
            records = list(session.scalars(select(JobRecord)).all())
            for record in records:
                is_uni, _reason = is_university_level_job(record)
                if not is_uni:
                    session.delete(record)
                    removed_count += 1
                    continue

                level = classify_candidate_level(record)
                if record.candidate_level != level:
                    record.candidate_level = level
                    updated_count += 1

            if removed_count or updated_count:
                session.commit()

        logger.info(
            f"[DB] Üniversite seviyesi temizliği tamamlandı: "
            f"{removed_count} ilan silindi, {updated_count} ilanın candidate_level alanı güncellendi."
        )
        return removed_count, updated_count

    def recategorize_all_jobs(self) -> int:
        """
        Veritabanındaki tüm ilanları güncel categorizer kurallarına göre yeniden
        sınıflandırır; yalnızca kategorisi veya uygun bölümleri değişen kayıtları günceller.
        """
        from src.models.job import RawJobListing
        from src.pipeline.categorizer import categorize_job_details

        updated_count = 0
        with self.session_factory() as session:
            records = list(session.scalars(select(JobRecord)).all())
            for record in records:
                raw_job = RawJobListing(
                    title=record.title,
                    company_name=record.company_name,
                    job_url=record.job_url,
                    short_summary=record.short_summary,
                    full_description=record.full_description,
                    source_department=record.source_department,
                    source_platform=record.source_platform,
                )
                primary_cat, eligible_list = categorize_job_details(raw_job)
                eligible_str = ", ".join(eligible_list)
                if (
                    record.department_category != primary_cat
                    or (record.eligible_departments or "") != eligible_str
                ):
                    record.department_category = primary_cat
                    record.eligible_departments = eligible_str
                    updated_count += 1
            if updated_count:
                session.commit()
        return updated_count

    @staticmethod
    def _clean_optional_filter(value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None

    def upsert_push_subscription(
        self,
        token: str,
        enabled: bool = True,
        department: Optional[str] = None,
        city: Optional[str] = None,
        include_nationwide: bool = True,
        work_model: Optional[str] = None,
        job_type: Optional[str] = None,
        platform: Optional[str] = None,
    ) -> PushSubscriptionRecord:
        """Expo push token ve filtre tercihlerini veritabanına ekler veya günceller."""
        clean_token = token.strip()
        if not clean_token:
            raise ValueError("Expo push token boş olamaz.")

        clean_dept = self._clean_optional_filter(department)
        clean_city = self._clean_optional_filter(city)
        clean_wm = self._clean_optional_filter(work_model)
        clean_jt = self._clean_optional_filter(job_type)
        clean_platform = self._clean_optional_filter(platform)
        now = datetime.now()

        with self.session_factory() as session:
            existing = session.get(PushSubscriptionRecord, clean_token)
            if existing is not None:
                existing.enabled = enabled
                existing.department = clean_dept
                existing.city = clean_city
                existing.include_nationwide = include_nationwide
                existing.work_model = clean_wm
                existing.job_type = clean_jt
                existing.platform = clean_platform
                existing.updated_at = now
                record = existing
            else:
                record = PushSubscriptionRecord(
                    expo_push_token=clean_token,
                    enabled=enabled,
                    department=clean_dept,
                    city=clean_city,
                    include_nationwide=include_nationwide,
                    work_model=clean_wm,
                    job_type=clean_jt,
                    platform=clean_platform,
                    created_at=now,
                    updated_at=now,
                )
                session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def get_push_subscription(self, token: str) -> Optional[PushSubscriptionRecord]:
        """Verilen token'a ait push aboneliğini döndürür."""
        clean_token = token.strip()
        if not clean_token:
            return None
        with self.session_factory() as session:
            return session.get(PushSubscriptionRecord, clean_token)

    def list_active_push_subscriptions(self) -> List[PushSubscriptionRecord]:
        """Bildirimleri açık (enabled=True) tüm push aboneliklerini listeler."""
        with self.session_factory() as session:
            stmt = (
                select(PushSubscriptionRecord)
                .where(PushSubscriptionRecord.enabled.is_(True))
                .order_by(PushSubscriptionRecord.updated_at.desc())
            )
            return list(session.scalars(stmt).all())

    def delete_push_subscription(self, token: str) -> bool:
        """Verilen token'a ait push aboneliğini siler; kayıt silindiyse True döner."""
        clean_token = token.strip()
        if not clean_token:
            return False
        with self.session_factory() as session:
            result = session.execute(
                delete(PushSubscriptionRecord).where(
                    PushSubscriptionRecord.expo_push_token == clean_token
                )
            )
            session.commit()
            return bool(result.rowcount)

    # ------------------------------------------------------------------
    # Kullanıcı Hesapları, Oturumlar ve Cihazlar Arası Senkronizasyon
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_json_dict(raw: Optional[str]) -> Dict[str, Any]:
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    @staticmethod
    def _normalize_user_state_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
        raw_saved = payload.get("saved")
        raw_applied = payload.get("applied")
        raw_notes = payload.get("notes")
        raw_hidden = payload.get("hidden")
        raw_filters = payload.get("filters")

        saved = raw_saved if isinstance(raw_saved, dict) else {}
        applied = raw_applied if isinstance(raw_applied, dict) else {}
        notes = (
            {
                str(k): v
                for k, v in raw_notes.items()
                if isinstance(v, str) and v.strip() != ""
            }
            if isinstance(raw_notes, dict)
            else {}
        )
        hidden = (
            {str(k): True for k, v in raw_hidden.items() if bool(v)}
            if isinstance(raw_hidden, dict)
            else {}
        )
        filters = raw_filters if isinstance(raw_filters, dict) else {}

        return {
            "saved": saved,
            "applied": applied,
            "notes": notes,
            "hidden": hidden,
            "filters": filters,
        }

    def _serialize_user_state_record(self, record: Optional[UserStateRecord]) -> Dict[str, Any]:
        if record is None:
            return {
                "saved": {},
                "applied": {},
                "notes": {},
                "hidden": {},
                "filters": {},
                "updated_at": None,
            }
        return {
            "saved": self._parse_json_dict(record.saved_json),
            "applied": self._parse_json_dict(record.applied_json),
            "notes": self._parse_json_dict(record.notes_json),
            "hidden": self._parse_json_dict(record.hidden_json),
            "filters": self._parse_json_dict(record.filters_json),
            "updated_at": record.updated_at.isoformat() if record.updated_at else None,
        }

    def create_user(
        self,
        email: str,
        password_hash: str,
        display_name: Optional[str] = None,
        phone: Optional[str] = None,
        university: Optional[str] = None,
        department: Optional[str] = None,
        grade_level: Optional[str] = None,
        city: Optional[str] = None,
    ) -> Optional[UserRecord]:
        """Yeni kullanıcı hesabı oluşturur; e-posta zaten kayıtlıysa None döndürür."""

        def _clean(value: Optional[str]) -> Optional[str]:
            if not isinstance(value, str):
                return None
            stripped = value.strip()
            return stripped or None

        clean_email = normalize_email(email)
        now = datetime.now()

        with self.session_factory() as session:
            user = UserRecord(
                email=clean_email,
                display_name=_clean(display_name),
                phone=_clean(phone),
                university=_clean(university),
                department=_clean(department),
                grade_level=_clean(grade_level),
                city=_clean(city),
                password_hash=password_hash,
                created_at=now,
                updated_at=now,
            )
            session.add(user)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                return None
            session.refresh(user)
            return user

    def get_user_by_email(self, email: str) -> Optional[UserRecord]:
        """Normalize edilmiş e-posta adresine göre kullanıcıyı döndürür."""
        clean_email = normalize_email(email)
        if not clean_email:
            return None
        with self.session_factory() as session:
            stmt = select(UserRecord).where(UserRecord.email == clean_email)
            return session.scalars(stmt).first()

    def get_user_by_id(self, user_id: int) -> Optional[UserRecord]:
        """Kimlik numarasına göre kullanıcıyı döndürür."""
        with self.session_factory() as session:
            return session.get(UserRecord, user_id)

    def create_session(
        self,
        user_id: int,
        token_hash: str,
        ttl_days: int = 30,
    ) -> UserSessionRecord:
        """Kullanıcı için yeni bir oturum kaydı oluşturur."""
        now = datetime.now()
        expires_at = now + timedelta(days=ttl_days)
        with self.session_factory() as session:
            record = UserSessionRecord(
                token_hash=token_hash,
                user_id=user_id,
                created_at=now,
                expires_at=expires_at,
                last_used_at=now,
            )
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def get_user_by_session_token_hash(self, token_hash: str) -> Optional[UserRecord]:
        """
        Geçerli (süresi dolmamış) oturum token özetine ait kullanıcıyı döndürür
        ve last_used_at alanını günceller.
        """
        if not token_hash:
            return None
        now = datetime.now()
        with self.session_factory() as session:
            sess = session.get(UserSessionRecord, token_hash)
            if sess is None or sess.expires_at <= now:
                return None
            user = session.get(UserRecord, sess.user_id)
            if user is None:
                return None
            sess.last_used_at = now
            session.commit()
            session.refresh(user)
            return user

    def delete_session(self, token_hash: str) -> bool:
        """Oturum token özetini siler; kayıt silindiyse True döndürür."""
        if not token_hash:
            return False
        with self.session_factory() as session:
            result = session.execute(
                delete(UserSessionRecord).where(UserSessionRecord.token_hash == token_hash)
            )
            session.commit()
            return bool(result.rowcount)

    def get_user_state(self, user_id: int) -> Dict[str, Any]:
        """Kullanıcının senkronize edilmiş durumunu normalize sözlük olarak döndürür."""
        with self.session_factory() as session:
            record = session.get(UserStateRecord, user_id)
            return self._serialize_user_state_record(record)

    def save_user_state(self, user_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Kullanıcının senkronize edilmiş durumunu verilen veriyle tamamen günceller."""
        normalized = self._normalize_user_state_payload(payload)
        now = datetime.now()
        with self.session_factory() as session:
            record = session.get(UserStateRecord, user_id)
            if record is None:
                record = UserStateRecord(
                    user_id=user_id,
                    saved_json=json.dumps(normalized["saved"], ensure_ascii=False),
                    applied_json=json.dumps(normalized["applied"], ensure_ascii=False),
                    notes_json=json.dumps(normalized["notes"], ensure_ascii=False),
                    hidden_json=json.dumps(normalized["hidden"], ensure_ascii=False),
                    filters_json=json.dumps(normalized["filters"], ensure_ascii=False),
                    updated_at=now,
                )
                session.add(record)
            else:
                record.saved_json = json.dumps(normalized["saved"], ensure_ascii=False)
                record.applied_json = json.dumps(normalized["applied"], ensure_ascii=False)
                record.notes_json = json.dumps(normalized["notes"], ensure_ascii=False)
                record.hidden_json = json.dumps(normalized["hidden"], ensure_ascii=False)
                record.filters_json = json.dumps(normalized["filters"], ensure_ascii=False)
                record.updated_at = now
            session.commit()
            session.refresh(record)
            return self._serialize_user_state_record(record)

    def merge_user_state(self, user_id: int, incoming: Dict[str, Any]) -> Dict[str, Any]:
        """
        Gelen cihaz durumunu mevcut bulut durumuyla veri kaybı olmadan birleştirir
        ve tek işlemde kaydeder.
        """
        now = datetime.now()
        with self.session_factory() as session:
            record = session.get(UserStateRecord, user_id)
            cloud = self._serialize_user_state_record(record)
            merged = merge_user_sync_state(cloud, incoming)
            normalized = self._normalize_user_state_payload(merged)
            if record is None:
                record = UserStateRecord(
                    user_id=user_id,
                    saved_json=json.dumps(normalized["saved"], ensure_ascii=False),
                    applied_json=json.dumps(normalized["applied"], ensure_ascii=False),
                    notes_json=json.dumps(normalized["notes"], ensure_ascii=False),
                    hidden_json=json.dumps(normalized["hidden"], ensure_ascii=False),
                    filters_json=json.dumps(normalized["filters"], ensure_ascii=False),
                    updated_at=now,
                )
                session.add(record)
            else:
                record.saved_json = json.dumps(normalized["saved"], ensure_ascii=False)
                record.applied_json = json.dumps(normalized["applied"], ensure_ascii=False)
                record.notes_json = json.dumps(normalized["notes"], ensure_ascii=False)
                record.hidden_json = json.dumps(normalized["hidden"], ensure_ascii=False)
                record.filters_json = json.dumps(normalized["filters"], ensure_ascii=False)
                record.updated_at = now
            session.commit()
            session.refresh(record)
            return self._serialize_user_state_record(record)
