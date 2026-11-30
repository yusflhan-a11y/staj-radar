from collections import Counter
from typing import List, Set, Tuple
from urllib.parse import urlparse

from loguru import logger

from src.models.job import RawJobListing
from src.pipeline.categorizer import categorize_job_details, turkish_lower
from src.pipeline.cleaner import clean_listing


class JobPipeline:
    """
    Ham ilan listesini sırasıyla:
    1. Temizler (HTML ve gereksiz boşluklar)
    2. Tekilleştirir (aynı URL veya aynı şirket + başlık kombinasyonunu eler)
    3. Üniversite/kariyer bölümüne göre kategorize eder
    """

    @staticmethod
    def _normalize_url(url: str) -> str:
        parsed = urlparse(url.strip())
        path = parsed.path.rstrip("/")
        return f"{parsed.netloc.lower()}{path.lower()}"

    @staticmethod
    def _fingerprint(job: RawJobListing) -> Tuple[str, str]:
        return (turkish_lower(job.company_name), turkish_lower(job.title))

    def process(self, jobs: List[RawJobListing]) -> List[RawJobListing]:
        processed: List[RawJobListing] = []
        seen_urls: Set[str] = set()
        seen_fingerprints: Set[Tuple[str, str]] = set()
        duplicate_count = 0

        for raw_job in jobs:
            cleaned = clean_listing(raw_job)

            url_key = self._normalize_url(str(cleaned.job_url))
            fp_key = self._fingerprint(cleaned)

            if url_key in seen_urls or fp_key in seen_fingerprints:
                duplicate_count += 1
                continue

            seen_urls.add(url_key)
            seen_fingerprints.add(fp_key)

            detected_category, detected_departments = categorize_job_details(cleaned)
            category = cleaned.department_category or detected_category
            eligible = cleaned.eligible_departments or detected_departments
            categorized = cleaned.model_copy(
                update={
                    "department_category": category,
                    "eligible_departments": eligible,
                }
            )
            processed.append(categorized)

        category_counts = Counter(job.department_category for job in processed)
        logger.info(
            f"[Pipeline] {len(jobs)} ham ilan işlendi -> "
            f"{len(processed)} temiz ilan ({duplicate_count} mükerrer elendi)."
        )
        for cat, count in category_counts.most_common():
            logger.info(f"  - {cat}: {count} ilan")

        return processed
