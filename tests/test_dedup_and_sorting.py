import json
import unittest

from sqlalchemy.orm import sessionmaker

from src.db import JobRecord, JobRepository, create_db_engine, init_db
from src.models.job import RawJobListing
from src.pipeline import (
    JobPipeline,
    are_fuzzy_duplicate,
    build_dedup_key,
    normalize_company_name,
    normalize_job_title,
)


class TestDeduplication(unittest.TestCase):
    def test_normalization_and_fuzzy_matching(self) -> None:
        self.assertEqual(normalize_company_name("Altınmarka Grubu"), "altinmarka")
        self.assertEqual(normalize_company_name("Altınmarka A.Ş."), "altinmarka")
        self.assertEqual(normalize_company_name("Grup"), "grup")

        self.assertEqual(
            normalize_job_title("Business Development (Intern)"),
            "business development intern",
        )
        self.assertEqual(
            normalize_job_title("Business Development (intern)"),
            "business development intern",
        )
        self.assertEqual(
            build_dedup_key("Altınmarka Grubu", "Yetenek Programı — 2026!"),
            build_dedup_key("Altınmarka A.Ş.", "Yetenek Programı 2026"),
        )

        self.assertTrue(
            are_fuzzy_duplicate(
                "Alpha Teknoloji A.Ş.",
                "Python Backend Stajyeri (Uzun Dönem)",
                "Alpha Teknoloji",
                "Python Backend Stajyeri Uzun Dönem",
            )
        )
        # Farklı roller veya yıllar birleştirilmemeli
        self.assertFalse(
            are_fuzzy_duplicate(
                "Alpha Teknoloji",
                "Backend Stajyeri",
                "Alpha Teknoloji",
                "Frontend Stajyeri",
            )
        )
        self.assertFalse(
            are_fuzzy_duplicate(
                "Alpha Teknoloji",
                "Genç Yetenek Programı 2025",
                "Alpha Teknoloji",
                "Genç Yetenek Programı 2026",
            )
        )

    def test_pipeline_eliminates_cross_platform_duplicates(self) -> None:
        jobs = [
            RawJobListing(
                title="Business Development (Intern)",
                company_name="Levance Digital",
                job_url="https://www.youthall.com/tr/job/levance-1",
                source_platform="Youthall",
            ),
            RawJobListing(
                title="Business Development Intern",
                company_name="Levance Digital A.Ş.",
                job_url="https://toptalent.co/levance-digital-business-development-intern-121812",
                source_platform="Toptalent",
            ),
        ]
        clean = JobPipeline().process(jobs)
        self.assertEqual(len(clean), 1)
        self.assertEqual(clean[0].source_platform, "Youthall")

    def test_repository_cross_platform_merge_and_watcher_safety(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        repo = JobRepository(sessionmaker(bind=engine, autoflush=False, autocommit=False))

        youthall_url = "https://www.youthall.com/tr/job/altinmarka-yetenek"
        toptalent_url = "https://toptalent.co/altinmarka-cekirdekten-gelecege"

        first = JobPipeline().process(
            [
                RawJobListing(
                    title="Çekirdekten Geleceğe Yetenek Programı",
                    company_name="Altınmarka A.Ş.",
                    job_url=youthall_url,
                    location="İstanbul",
                    all_locations=["İstanbul"],
                    application_deadline="31.12.2026",
                    source_platform="Youthall",
                    full_description="Detaylı Youthall açıklaması burada yer alıyor.",
                )
            ]
        )
        ins1, upd1 = repo.save_jobs(first)
        self.assertEqual((ins1, upd1), (1, 0))

        # Farklı siteden aynı şirketin (Altınmarka Grubu) aynı ilanı geliyor
        second = JobPipeline().process(
            [
                RawJobListing(
                    title="Çekirdekten Geleceğe Yetenek Programı",
                    company_name="Altınmarka Grubu",
                    job_url=toptalent_url,
                    location="Kocaeli",
                    all_locations=["Kocaeli"],
                    work_model="Hibrit",
                    application_deadline="31.12.2026",
                    source_platform="Toptalent",
                )
            ]
        )
        ins2, upd2 = repo.save_jobs(second)
        self.assertEqual((ins2, upd2), (0, 1))
        self.assertEqual(repo.count_jobs(active_only=True), 1)

        # Birincil platform Youthall korunur; Toptalent alternate_urls içinde saklanır
        records, _ = repo.search_jobs(source_platform="Toptalent")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].job_url, youthall_url)
        self.assertEqual(records[0].source_platform, "Youthall")
        self.assertEqual(records[0].work_model, "Hibrit")
        self.assertIn("Kocaeli", records[0].all_locations)

        alts = json.loads(records[0].alternate_urls)
        self.assertEqual(alts, [{"platform": "Toptalent", "url": toptalent_url}])

        # Hızlı kontrol URL seti her iki platform için de kayıtlı linkleri içerir
        self.assertIn(toptalent_url, repo.get_known_urls(source_platform="Toptalent", active_only=True))
        self.assertIn(youthall_url, repo.get_known_urls(source_platform="Youthall", active_only=True))

        # Youthall tam taramasında bu ilan hala varsa aktif kalır
        deactivated = repo.mark_missing_as_inactive("Youthall", [youthall_url])
        self.assertEqual(deactivated, 0)

        engine.dispose()

    def test_deduplicate_existing_jobs_merges_legacy_rows(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        repo = JobRepository(sf)

        from datetime import datetime

        with sf() as session:
            session.add(
                JobRecord(
                    title="Yazılım Stajyeri",
                    company_name="Beta Tech A.Ş.",
                    job_url="https://www.youthall.com/tr/job/beta-1",
                    source_platform="Youthall",
                    is_active=True,
                    scraped_at=datetime.now(),
                )
            )
            session.add(
                JobRecord(
                    title="Yazılım Stajyeri",
                    company_name="Beta Tech",
                    job_url="https://toptalent.co/beta-yazilim-stajyeri",
                    work_model="Uzaktan",
                    source_platform="Toptalent",
                    is_active=True,
                    scraped_at=datetime.now(),
                )
            )
            session.commit()

        merged = repo.deduplicate_existing_jobs()
        self.assertEqual(merged, 1)
        self.assertEqual(repo.count_jobs(active_only=True), 1)
        items = repo.get_jobs()
        self.assertEqual(items[0].work_model, "Uzaktan")
        self.assertIsNotNone(items[0].dedup_key)

        engine.dispose()


class TestSortingAndFilterOptions(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_db_engine("sqlite:///:memory:")
        init_db(self.engine)
        self.repo = JobRepository(sessionmaker(bind=self.engine, autoflush=False, autocommit=False))

        jobs = JobPipeline().process(
            [
                RawJobListing(
                    title="Geç Tarihli İlan",
                    company_name="Zeta Corp",
                    job_url="https://example.com/1",
                    location="Ankara",
                    all_locations=["Ankara"],
                    work_model="Ofiste",
                    job_type="Tam Zamanlı",
                    application_deadline="29.12.2026",
                    source_platform="Youthall",
                ),
                RawJobListing(
                    title="En Yakın Tarihli İlan",
                    company_name="Alpha Tech",
                    job_url="https://example.com/2",
                    location="İstanbul",
                    all_locations=["İstanbul"],
                    work_model="Hibrit / Uzaktan",
                    job_type="Stajyer",
                    application_deadline="12.12.2026",
                    source_platform="Toptalent",
                ),
                RawJobListing(
                    title="Tarihsiz İlan",
                    company_name="Beta Studio",
                    job_url="https://example.com/3",
                    location="Tüm Türkiye",
                    work_model="Uzaktan",
                    job_type="Stajyer",
                    application_deadline=None,
                    source_platform="Youthall",
                ),
            ]
        )
        self.repo.save_jobs(jobs)

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_deadline_and_company_sorting_with_nulls_last(self) -> None:
        asc_items, _ = self.repo.search_jobs(sort="deadline_asc")
        self.assertEqual(
            [j.company_name for j in asc_items],
            ["Alpha Tech", "Zeta Corp", "Beta Studio"],
        )

        desc_items, _ = self.repo.search_jobs(sort="deadline_desc")
        self.assertEqual(
            [j.company_name for j in desc_items],
            ["Zeta Corp", "Alpha Tech", "Beta Studio"],
        )

        company_items, _ = self.repo.search_jobs(sort="company_asc")
        self.assertEqual(
            [j.company_name for j in company_items],
            ["Alpha Tech", "Beta Studio", "Zeta Corp"],
        )

    def test_get_filter_options(self) -> None:
        opts = self.repo.get_filter_options(active_only=True)
        self.assertEqual(dict(opts["platforms"]), {"Youthall": 2, "Toptalent": 1})
        self.assertEqual(opts["cities"], ["Ankara", "İstanbul"])
        self.assertEqual(opts["work_models"], ["Hibrit", "Ofiste", "Uzaktan"])
        self.assertEqual(opts["job_types"], ["Stajyer", "Tam Zamanlı"])
        self.assertIn("deadline_asc", opts["sort_options"])


if __name__ == "__main__":
    unittest.main()
