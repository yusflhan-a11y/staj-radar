import argparse
from collections import Counter

from loguru import logger

from src.config import settings
from src.pipeline import JobPipeline
from src.scrapers.youthall_scraper import YouthallScraper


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
    args = parser.parse_args()

    logger.info(f"{settings.APP_NAME} başlatılıyor...")

    category_path = "/tr/is-ilanlari/stajyer/" if args.staj else "/tr/is-ilanlari/"
    max_pages = None if args.pages == 0 else args.pages

    scraper = YouthallScraper(category_path=category_path, max_pages=max_pages)
    raw_jobs = scraper.scrape()

    pipeline = JobPipeline()
    jobs = pipeline.process(raw_jobs)

    print(f"\nToplam {len(jobs)} temiz ilan bulundu.\n")

    print("Kategori Dağılımı:")
    for category, count in Counter(j.department_category for j in jobs).most_common():
        print(f"  • {category}: {count}")
    print()

    for idx, job in enumerate(jobs[:10], start=1):
        place = job.location or job.work_model or "Belirtilmemiş"
        deadline = job.application_deadline or "Belirtilmemiş"
        job_type = job.job_type or "Belirtilmemiş"
        category = job.department_category or "Belirtilmemiş"
        print(f"{idx:2d}. [{category}] {job.company_name} — {job.title}")
        print(f"    Tür: {job_type} | Konum/Model: {place} | Son Başvuru: {deadline}")
        print(f"    Link: {job.job_url}\n")

    if len(jobs) > 10:
        print(f"... ve {len(jobs) - 10} ilan daha.")


if __name__ == "__main__":
    main()
