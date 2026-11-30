import argparse
from typing import Sequence, Union

from loguru import logger

from src.config import settings
from src.db import JobRecord, JobRepository, init_db
from src.models.job import RawJobListing
from src.pipeline import JobPipeline
from src.scrapers.youthall_scraper import YouthallScraper


def print_jobs(jobs: Sequence[Union[RawJobListing, JobRecord]], limit: int = 10) -> None:
    """İlan listesini terminalde okunaklı biçimde yazdırır."""
    for idx, job in enumerate(jobs[:limit], start=1):
        location = job.location or "Belirtilmemiş"
        work_model = job.work_model or "Belirtilmemiş"
        deadline = job.application_deadline or "Belirtilmemiş"
        job_type = job.job_type or "Belirtilmemiş"
        category = job.department_category or "Belirtilmemiş"
        print(f"{idx:2d}. [{category}] {job.company_name} — {job.title}")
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
        help="Siteyi taramadan doğrudan veritabanındaki kayıtlı ilanları listele",
    )
    parser.add_argument(
        "--kategori",
        type=str,
        default=None,
        help="Belirli bir bölüm kategorisindeki kayıtlı ilanları filtrele",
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

    if args.liste:
        saved_jobs = repo.get_jobs(department_category=args.kategori, limit=max(args.limit, 100))
        total_in_db = repo.count_jobs()
        print(f"\nVeritabanında toplam {total_in_db} kayıtlı ilan var.")
        if args.kategori:
            print(f"Filtre: '{args.kategori}' -> {len(saved_jobs)} ilan bulundu.\n")
        else:
            print("\nKayıtlı Kategori Dağılımı:")
            for cat, count in repo.category_summary():
                print(f"  • {cat}: {count}")
            print()
        print_jobs(saved_jobs, limit=args.limit)
        return

    category_path = "/tr/is-ilanlari/stajyer/" if args.staj else "/tr/is-ilanlari/"
    max_pages = None if args.pages == 0 else args.pages

    scraper = YouthallScraper(
        category_path=category_path,
        max_pages=max_pages,
        fetch_details=not args.hizli,
    )
    raw_jobs = scraper.scrape()

    pipeline = JobPipeline()
    jobs = pipeline.process(raw_jobs)

    inserted, updated = repo.save_jobs(jobs)
    total_in_db = repo.count_jobs()

    print(
        f"\nTarama özeti: {len(jobs)} temiz ilan işlendi "
        f"({inserted} yeni eklendi, {updated} güncellendi | DB toplam: {total_in_db}).\n"
    )

    print("Veritabanındaki Kategori Dağılımı:")
    for category, count in repo.category_summary():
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
