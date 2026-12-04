from datetime import datetime
import argparse
from typing import Sequence, Union

from loguru import logger

from src.config import settings
from src.db import JobRecord, JobRepository, init_db
from src.models.job import RawJobListing
from src.pipeline import JobPipeline
from src.scheduler import FULL_SYNC_STATE_KEY, YouthallWatcher
from src.scrapers.youthall_scraper import YouthallScraper


def print_jobs(jobs: Sequence[Union[RawJobListing, JobRecord]], limit: int = 10) -> None:
    """İlan listesini terminalde okunaklı biçimde yazdırır."""
    for idx, job in enumerate(jobs[:limit], start=1):
        location = job.location or "Bilinmiyor"
        work_model = job.work_model or "Bilinmiyor"
        deadline = job.application_deadline or "Bilinmiyor"
        job_type = job.job_type or "Bilinmiyor"
        category = job.department_category or "Bilinmiyor"
        is_active = getattr(job, "is_active", True)
        status_badge = "" if is_active else " [SÜRESİ DOLDU]"

        print(f"{idx:2d}. [{category}]{status_badge} {job.company_name} — {job.title}")
        print(
            f"    Tür: {job_type} | Şehir: {location} | Çalışma: {work_model} | Son Başvuru: {deadline}"
        )
        if job.short_summary:
            print(f"    Özet: {job.short_summary}")
        print(f"    Link: {job.job_url}\n")

    if len(jobs) > limit:
        print(f"... ve {len(jobs) - limit} ilan daha.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Staj Radar - İlan Toplama Aracı")
    parser.add_argument(
        "--pages",
        type=int,
        default=2,
        help="Taranacak maksimum sayfa sayısı (varsayılan: 2, tümü için 0)",
    )
    parser.add_argument(
        "--staj",
        action="store_true",
        help="Sadece staj ilanlarını tara (/tr/is-ilanlari/stajyer/)",
    )
    parser.add_argument(
        "--hizli",
        action="store_true",
        help="Detay sayfalarına girmeden sadece liste kartlarını hızlıca tara",
    )
    parser.add_argument(
        "--liste",
        action="store_true",
        help="Siteyi taramadan doğrudan veritabanındaki aktif ilanları listele",
    )
    parser.add_argument(
        "--kapananlar",
        action="store_true",
        help="Son 30 gün içinde süresi dolmuş/kapanmış ilanları listele",
    )
    parser.add_argument(
        "--tumu",
        action="store_true",
        help="--liste ile birlikte kullanıldığında pasif ilanları da dahil et",
    )
    parser.add_argument(
        "--nobetci",
        action="store_true",
        help="Akıllı tempo nöbetçiyi başlat (gündüz 5 dk, gece 30 dk aralıkla sürekli yeni ilan yakalar)",
    )
    parser.add_argument(
        "--api",
        action="store_true",
        help="FastAPI sunucusunu başlat (tarayıcıda http://127.0.0.1:8000/docs)",
    )
    parser.add_argument(
        "--host",
        type=str,
        default=settings.API_HOST,
        help="API sunucusunun dinleyeceği adres (yerel: 127.0.0.1, telefon/ağ için: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=settings.API_PORT,
        help="API sunucusunun çalışacağı port numarası (varsayılan: 8000)",
    )
    parser.add_argument(
        "--gunduz-dk",
        type=int,
        default=5,
        help="Nöbetçi gündüz kontrol aralığı (dakika, varsayılan: 5)",
    )
    parser.add_argument(
        "--gece-dk",
        type=int,
        default=30,
        help="Nöbetçi gece kontrol aralığı (dakika, varsayılan: 30)",
    )
    parser.add_argument(
        "--kategori",
        type=str,
        default=None,
        help="Belirli bir bölüm kategorisindeki ilanları filtrele",
    )
    parser.add_argument(
        "--sehir",
        type=str,
        default=None,
        help="Şehre göre filtrele (ör. İstanbul, İzmir)",
    )
    parser.add_argument(
        "--calisma",
        type=str,
        default=None,
        help="Çalışma şekline göre filtrele (Hibrit, Uzaktan, Ofiste)",
    )
    parser.add_argument(
        "--tur",
        type=str,
        default=None,
        help="İlan türüne göre filtrele (Stajyer, Tam Zamanlı vb.)",
    )
    parser.add_argument(
        "--ara",
        type=str,
        default=None,
        help="Başlık, şirket veya özette kelime ara",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=15,
        help="Ekranda gösterilecek maksimum ilan sayısı (varsayılan: 15)",
    )
    args = parser.parse_args()

    logger.info(f"{settings.APP_NAME} başlatılıyor...")
    init_db()
    repo = JobRepository()
    repo.refresh_expired_jobs()
    repo.purge_old_expired_jobs(days=30)

    if args.api:
        import uvicorn

        display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
        logger.info(
            f"[API] Sunucu başlatılıyor: http://{args.host}:{args.port} "
            f"(Test ekranı: http://{display_host}:{args.port}/docs)"
        )
        uvicorn.run("src.api.app:app", host=args.host, port=args.port, reload=False)
        return

    if args.nobetci:
        watcher = YouthallWatcher(
            day_interval_minutes=args.gunduz_dk,
            night_interval_minutes=args.gece_dk,
            repository=repo,
        )
        watcher.run_forever()
        return

    if args.kapananlar:
        expired_jobs, total_expired = repo.search_recently_expired_jobs(
            days=30,
            department_category=args.kategori,
            city=args.sehir,
            work_model=args.calisma,
            job_type=args.tur,
            search=args.ara,
            limit=args.limit,
        )
        print(f"\nSon 30 günde kapanan eşleşen ilan sayısı: {total_expired}\n")
        print_jobs(expired_jobs, limit=args.limit)
        return

    if args.liste:
        active_only = not args.tumu
        saved_jobs, total_matched = repo.search_jobs(
            department_category=args.kategori,
            city=args.sehir,
            work_model=args.calisma,
            job_type=args.tur,
            search=args.ara,
            active_only=active_only,
            limit=args.limit,
        )
        active_count = repo.count_jobs(active_only=True)
        passive_count = repo.count_jobs(active_only=False)
        print(
            f"\nVeritabanı durumu: {active_count} aktif ilan, "
            f"{passive_count} son 30 günde kapanan ilan."
        )
        has_filter = any([args.kategori, args.sehir, args.calisma, args.tur, args.ara])
        if has_filter:
            print(f"Filtre sonucu: toplam {total_matched} eşleşen ilan bulundu.\n")
        else:
            print("\nBölümlere Göre Aktif İlan Sayıları (çoklu bölüm dahil):")
            for cat, count in repo.category_summary(active_only=active_only):
                print(f"  • {cat}: {count}")
            print()
        print_jobs(saved_jobs, limit=args.limit)
        return

    category_path = "/tr/is-ilanlari/stajyer/" if args.staj else "/tr/is-ilanlari/"
    max_pages = None if args.pages == 0 else args.pages
    is_full_scan = max_pages is None and not args.staj

    scraper = YouthallScraper(
        category_path=category_path,
        max_pages=max_pages,
        fetch_details=not args.hizli,
    )
    raw_jobs = scraper.scrape()

    pipeline = JobPipeline()
    jobs = pipeline.process(raw_jobs)

    inserted, updated = repo.save_jobs(jobs)
    if is_full_scan and scraper.last_scrape_completed and jobs:
        deactivated_result = repo.mark_missing_as_inactive(
            "Youthall", [str(j.job_url) for j in jobs]
        )
        if deactivated_result is not None:
            repo.set_sync_timestamp(FULL_SYNC_STATE_KEY, datetime.now())
        else:
            logger.warning(
                "[Main] Güvenlik koruması tetiklendiği için son tam tarama zamanı güncellenmedi."
            )
    elif is_full_scan and not scraper.last_scrape_completed:
        logger.warning(
            "[Main] Tam tarama yarım kaldığı için 'siteden kalktı' pasiflemesi güvenlik nedeniyle atlandı."
        )
    repo.refresh_expired_jobs()
    repo.purge_old_expired_jobs(days=30)

    active_count = repo.count_jobs(active_only=True)
    passive_count = repo.count_jobs(active_only=False)

    print(
        f"\nTarama özeti: {len(jobs)} temiz ilan işlendi "
        f"({inserted} yeni eklendi, {updated} güncellendi | "
        f"DB: {active_count} aktif, {passive_count} kapanan).\n"
    )

    print("Aktif İlanların Kategori Dağılımı:")
    for category, count in repo.category_summary(active_only=True):
        print(f"  • {category}: {count}")
    print()

    if args.kategori:
        jobs = [
            j
            for j in jobs
            if j.department_category == args.kategori or args.kategori in j.eligible_departments
        ]
    print_jobs(jobs, limit=args.limit)


if __name__ == "__main__":
    main()
