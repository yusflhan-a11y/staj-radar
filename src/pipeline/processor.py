from collections import Counter, defaultdict
from typing import Dict, List, Set
from urllib.parse import urlparse

from loguru import logger

from src.models.job import RawJobListing
from src.pipeline.categorizer import categorize_job_details
from src.pipeline.cleaner import clean_listing
from src.pipeline.deduplicator import (
    are_fuzzy_duplicate,
    build_dedup_key,
    normalize_company_name,
)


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

    def process(self, jobs: List[RawJobListing]) -> List[RawJobListing]:
        processed: List[RawJobListing] = []
        seen_urls: Set[str] = set()
        seen_dedup_keys: Set[str] = set()
        seen_by_company: Dict[str, List[RawJobListing]] = defaultdict(list)
        duplicate_count = 0

        for raw_job in jobs:
            cleaned = clean_listing(raw_job)

            url_key = self._normalize_url(str(cleaned.job_url))
            dedup_key = build_dedup_key(cleaned.company_name, cleaned.title)
            norm_company = normalize_company_name(cleaned.company_name)

            if url_key in seen_urls or dedup_key in seen_dedup_keys:
                duplicate_count += 1
                continue

            if any(
                are_fuzzy_duplicate(
                    cleaned.company_name,
                    cleaned.title,
                    kept.company_name,
                    kept.title,
                )
                for kept in seen_by_company.get(norm_company, [])
            ):
                duplicate_count += 1
                continue

            seen_urls.add(url_key)
            seen_dedup_keys.add(dedup_key)
            seen_by_company[norm_company].append(cleaned)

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
