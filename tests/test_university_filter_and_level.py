import unittest

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from src.api import create_app
from src.db import JobRecord, JobRepository, create_db_engine, init_db
from src.models.job import RawJobListing
from src.pipeline import (
    CANDIDATE_LEVEL_GRADUATE,
    CANDIDATE_LEVEL_INTERN,
    CANDIDATE_LEVEL_PROGRAM,
    JobPipeline,
    classify_candidate_level,
    is_university_level_job,
)


def _make_job(
    idx: int,
    *,
    title: str,
    company_name: str = "Örnek A.Ş.",
    short_summary: str = "",
    full_description: str = "",
    job_type: str = "Stajyer",
    source_department: str = "",
    application_deadline: str = "31.12.2026",
    source_platform: str = "Youthall",
) -> RawJobListing:
    return RawJobListing(
        title=title,
        company_name=company_name,
        job_url=f"https://example.com/uni-test/{idx}",
        short_summary=short_summary or None,
        full_description=full_description or None,
        job_type=job_type,
        source_department=source_department or None,
        application_deadline=application_deadline,
        source_platform=source_platform,
    )


class TestUniversityFilter(unittest.TestCase):
    def test_rejects_non_university_roles(self) -> None:
        rejected_cases = [
            _make_job(1, title="Garson", company_name="Merkez Lokantası"),
            _make_job(2, title="Satış Görevlisi", company_name="Perakende Mağaza"),
            _make_job(3, title="Mağaza Satış Danışmanı", company_name="Moda AVM"),
            _make_job(
                4,
                title="Stajyer Aşçı",
                company_name="OKTO BURGER",
                short_summary="Mutfakta yardımcı olacak stajyer aranıyor.",
            ),
            _make_job(
                5,
                title="Stajyer",
                company_name="Bafra Pidecisi",
                short_summary="MESEM kapsamında çalışacak öğrenci.",
            ),
            _make_job(
                6,
                title="Stajyer",
                company_name="CLARA GÜZELLİK",
                short_summary="Danışma ve salon desteği.",
            ),
            _make_job(
                7,
                title="Stajyer",
                company_name="senin kuaför",
                short_summary="Salon yardımcısı.",
            ),
            _make_job(
                8,
                title="Stajyer",
                company_name="Aura Saç Ekim",
                short_summary="Klinik asistanlığı.",
            ),
            _make_job(9, title="Şube Müdürü", company_name="Ulusal Market"),
            _make_job(
                10,
                title="TECRÜBELİ MUHASEBE ELEMANI",
                company_name="ABC Ticaret",
            ),
            _make_job(
                11,
                title="RUSÇA BİLEN İHRACAT SATIŞ UZMANI",
                company_name="Global Dış Ticaret",
            ),
            _make_job(
                12,
                title="Stajyer Teknisyen",
                company_name="Yıldız Elektrik",
                short_summary="Elektrik tesisat ve tamir işlerinde destek olacak.",
                full_description="Temel elektrik bakım ve arıza giderme.",
            ),
            _make_job(
                13,
                title="Stajyer",
                company_name="La Vie Praline",
                short_summary="Üretim ve paketleme desteği.",
            ),
            _make_job(
                14,
                title="Bulaşıkçı",
                company_name="X Hizmet",
            ),
            _make_job(
                15,
                title="Forklift Operatörü",
                company_name="Lojistik Depo",
            ),
            _make_job(
                16,
                title="Lise Stajyeri",
                company_name="Kurumsal Teknoloji",
                full_description="Ticaret lisesi ve meslek lisesi öğrencileri başvurabilir.",
            ),
            _make_job(
                17,
                title="Kalfa",
                company_name="Usta Oto Tamir",
            ),
            _make_job(
                18,
                title="Senior Software Engineer",
                company_name="Tech Corp",
            ),
            _make_job(
                19,
                title="Sr. Data Analyst",
                company_name="Data Corp",
            ),
            _make_job(
                20,
                title="Marketing Director",
                company_name="Brand Co",
            ),
        ]

        for job in rejected_cases:
            with self.subTest(company=job.company_name, title=job.title):
                kept, reason = is_university_level_job(job)
                self.assertFalse(kept, f"Elenecek ilan geçildi: {job.company_name} — {job.title}")
                self.assertIsNotNone(reason)

    def test_keeps_university_level_roles(self) -> None:
        kept_cases = [
            _make_job(1, title="Stajyer Avukat", company_name="Hukuk Bürosu", job_type="Tam Zamanlı"),
            _make_job(2, title="IT Stajyeri", company_name="Teknoloji A.Ş."),
            _make_job(3, title="Uzun Dönem Stajyer", company_name="Holding A.Ş."),
            _make_job(
                4,
                title="Mutfak Stajyeri",
                company_name="Mövenpick Hotel İstanbul",
                short_summary="Otel gastronomi staj programı.",
            ),
            _make_job(
                5,
                title="Turizm Operasyon Stajyeri",
                company_name="Aktiv Turizm",
            ),
            _make_job(
                6,
                title="Marketing Wıntern",
                company_name="L'Oréal Türkiye",
                short_summary="Global güzellik ve kozmetik sektöründe pazarlama stajı.",
            ),
            _make_job(7, title="Stajyer Psikolog", company_name="Danışmanlık Merkezi"),
            _make_job(8, title="Stajyer Muhabir", company_name="Haber Ajansı"),
            _make_job(9, title="stajyer grafiker", company_name="Tasarım Stüdyosu"),
            _make_job(
                10,
                title="Satış Destek Uzman Yardımcısı",
                company_name="Kurumsal A.Ş.",
                job_type="Tam Zamanlı",
            ),
            _make_job(
                11,
                title="Aydın Doğan Vakfı Akademi",
                company_name="Aydın Doğan Vakfı",
                job_type="Genç Yetenek Programı",
            ),
            _make_job(
                12,
                title="Future Lions Internship Program",
                company_name="Global Holding",
                job_type="Genç Yetenek Programı",
            ),
            _make_job(
                13,
                title="Nevada Kampüs Elçiliği Programı",
                company_name="Nevada Coffee",
                short_summary="Üniversite kampüs elçisi olarak kafe etkinliklerinde yer al.",
                job_type="Gönüllü",
            ),
            _make_job(
                14,
                title="Yazılım Stajyeri",
                company_name="Startup Tech",
                full_description="Ofiste ücretsiz kafe alanı ve restoran kartı mevcuttur.",
            ),
            _make_job(
                15,
                title="Stajyer Teknisyen",
                company_name="Otomotiv Sanayi",
                full_description="Üniversite Elektrik-Elektronik Mühendisliği öğrencisi.",
            ),
            _make_job(
                16,
                title="Alix Avien — Pazarlama Stajyeri",
                company_name="Alix Avien",
            ),
            _make_job(
                17,
                title="Test İlanı",
                company_name="Örnek Şirket",
            ),
            _make_job(
                18,
                title="Mühendislik Stajyeri",
                company_name="Üniversite Hastanesi",
                full_description="Döner sermaye projeleri kapsamında destek.",
            ),
        ]

        for job in kept_cases:
            with self.subTest(company=job.company_name, title=job.title):
                kept, reason = is_university_level_job(job)
                self.assertTrue(
                    kept,
                    f"Korunması gereken ilan elendi ({reason}): {job.company_name} — {job.title}",
                )
                self.assertIsNone(reason)

    def test_university_mention_overrides_mesem_mention(self) -> None:
        job = _make_job(
            1,
            title="Üretim Stajyeri",
            company_name="Sanayi A.Ş.",
            full_description="Meslek lisesi veya üniversite lisans öğrencileri başvurabilir.",
        )
        kept, reason = is_university_level_job(job)
        self.assertTrue(kept)
        self.assertIsNone(reason)

    def test_driver_license_does_not_count_as_university(self) -> None:
        job = _make_job(
            1,
            title="Lise Stajyeri",
            company_name="Atölye",
            full_description="Meslek lisesi öğrencisi, sürücü lisansı tercih sebebidir.",
        )
        kept, reason = is_university_level_job(job)
        self.assertFalse(kept)
        self.assertEqual(reason, "lise_mesem")


class TestCandidateLevelClassification(unittest.TestCase):
    def test_classify_all_three_levels(self) -> None:
        intern_cases = [
            _make_job(1, title="Stajyer Avukat", job_type="Tam Zamanlı"),
            _make_job(2, title="Future Lions Internship Program", job_type="Genç Yetenek Programı"),
            _make_job(3, title="GENÇimko Bahar Dönemi Staj Programı", job_type="Genç Yetenek Programı"),
            _make_job(4, title="Yeni Mezun Staj Programı", job_type="Yeni Mezun"),
            _make_job(5, title="Yarı Zamanlı Ürün Geliştirme ve Test Asistanı", job_type="Stajyer"),
            _make_job(6, title="Marketing Wıntern", job_type="Tam Zamanlı"),
            _make_job(7, title="Aday Mühendis", job_type="Yarı Zamanlı"),
        ]
        for job in intern_cases:
            with self.subTest(title=job.title, job_type=job.job_type):
                self.assertEqual(classify_candidate_level(job), CANDIDATE_LEVEL_INTERN)

        program_cases = [
            _make_job(10, title="Aydın Doğan Vakfı Akademi", job_type="Tam Zamanlı"),
            _make_job(11, title="Nevada Kampüs Elçiliği Programı", job_type="Tam Zamanlı"),
            _make_job(12, title="AI Fellowship", job_type="Tam Zamanlı"),
            _make_job(13, title="Backend Bootcamp", job_type="Bootcamp"),
            _make_job(14, title="Kariyer Günleri 2026", job_type="Etkinlik"),
            _make_job(15, title="Genel Yetenek Programı", job_type="Management Trainee"),
        ]
        for job in program_cases:
            with self.subTest(title=job.title, job_type=job.job_type):
                self.assertEqual(classify_candidate_level(job), CANDIDATE_LEVEL_PROGRAM)

        graduate_cases = [
            _make_job(20, title="Satış Destek Uzman Yardımcısı", job_type="Tam Zamanlı"),
            _make_job(21, title="Müfettiş Yardımcısı", job_type="Tam Zamanlı"),
            _make_job(22, title="Junior Backend Developer", job_type="Tam Zamanlı"),
            _make_job(23, title="Internal Audit Analyst", job_type="Tam Zamanlı"),
            _make_job(24, title="Management Trainee", job_type="Tam Zamanlı"),
        ]
        for job in graduate_cases:
            with self.subTest(title=job.title, job_type=job.job_type):
                self.assertEqual(classify_candidate_level(job), CANDIDATE_LEVEL_GRADUATE)


class TestPipelineDbAndApiIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_db_engine("sqlite:///:memory:")
        init_db(self.engine)
        self.repo = JobRepository(sessionmaker(bind=self.engine, autoflush=False, autocommit=False))
        self.app = create_app(repository=self.repo)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self.engine.dispose()

    def test_pipeline_filters_assigns_level_and_api_serves_it(self) -> None:
        raw_jobs = [
            _make_job(1, title="Garson", company_name="Kafe X"),
            _make_job(2, title="Stajyer Avukat", company_name="Hukuk A.Ş.", job_type="Tam Zamanlı"),
            _make_job(
                3,
                title="Satış Destek Uzman Yardımcısı",
                company_name="Satış A.Ş.",
                job_type="Tam Zamanlı",
            ),
            _make_job(
                4,
                title="Aydın Doğan Vakfı Akademi",
                company_name="Aydın Doğan Vakfı",
                job_type="Genç Yetenek Programı",
            ),
            _make_job(
                5,
                title="Stajyer",
                company_name="CLARA GÜZELLİK",
            ),
        ]

        clean_jobs = JobPipeline().process(raw_jobs)
        self.assertEqual(len(clean_jobs), 3)
        levels_by_title = {j.title: j.candidate_level for j in clean_jobs}
        self.assertEqual(levels_by_title["Stajyer Avukat"], CANDIDATE_LEVEL_INTERN)
        self.assertEqual(levels_by_title["Satış Destek Uzman Yardımcısı"], CANDIDATE_LEVEL_GRADUATE)
        self.assertEqual(levels_by_title["Aydın Doğan Vakfı Akademi"], CANDIDATE_LEVEL_PROGRAM)

        self.repo.save_jobs(clean_jobs)

        filters_resp = self.client.get("/filters")
        self.assertEqual(filters_resp.status_code, 200)
        self.assertEqual(
            filters_resp.json()["candidate_levels"],
            [CANDIDATE_LEVEL_INTERN, CANDIDATE_LEVEL_GRADUATE, CANDIDATE_LEVEL_PROGRAM],
        )

        intern_resp = self.client.get("/jobs", params={"candidate_level": "Stajyer"})
        self.assertEqual(intern_resp.status_code, 200)
        self.assertEqual(intern_resp.json()["total"], 1)
        self.assertEqual(intern_resp.json()["items"][0]["title"], "Stajyer Avukat")
        self.assertEqual(intern_resp.json()["items"][0]["candidate_level"], CANDIDATE_LEVEL_INTERN)

        grad_resp = self.client.get("/jobs", params={"candidate_level": "Mezun / Çalışan"})
        self.assertEqual(grad_resp.status_code, 200)
        self.assertEqual(grad_resp.json()["total"], 1)
        self.assertEqual(
            grad_resp.json()["items"][0]["title"],
            "Satış Destek Uzman Yardımcısı",
        )

        prog_resp = self.client.get("/jobs", params={"candidate_level": "Genç Yetenek / Program"})
        self.assertEqual(prog_resp.status_code, 200)
        self.assertEqual(prog_resp.json()["total"], 1)
        self.assertEqual(prog_resp.json()["items"][0]["title"], "Aydın Doğan Vakfı Akademi")

        detail_id = intern_resp.json()["items"][0]["id"]
        detail_resp = self.client.get(f"/jobs/{detail_id}")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()["candidate_level"], CANDIDATE_LEVEL_INTERN)

    def test_expired_jobs_candidate_level_filter(self) -> None:
        jobs = JobPipeline().process(
            [
                _make_job(
                    10,
                    title="Hukuk Stajyeri",
                    company_name="Law Firm",
                    application_deadline="01.12.2026",
                ),
                _make_job(
                    11,
                    title="Junior Analist",
                    company_name="Finance Co",
                    job_type="Tam Zamanlı",
                    application_deadline="01.12.2026",
                ),
            ]
        )
        self.repo.save_jobs(jobs)

        resp = self.client.get("/jobs/expired", params={"candidate_level": CANDIDATE_LEVEL_INTERN})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["total"], 1)
        self.assertEqual(resp.json()["items"][0]["title"], "Hukuk Stajyeri")

    def test_prune_non_university_and_backfill_levels(self) -> None:
        from datetime import datetime

        now = datetime.now()
        with self.repo.session_factory() as session:
            session.add_all(
                [
                    JobRecord(
                        title="Mağaza Satış Danışmanı",
                        company_name="Perakende A.Ş.",
                        job_url="https://example.com/prune/1",
                        source_platform="Eleman.net",
                        is_active=True,
                        scraped_at=now,
                        candidate_level=None,
                    ),
                    JobRecord(
                        title="Stajyer Aşçı",
                        company_name="OKTO BURGER",
                        job_url="https://example.com/prune/2",
                        source_platform="Eleman.net",
                        is_active=True,
                        scraped_at=now,
                        candidate_level=None,
                    ),
                    JobRecord(
                        title="Stajyer Avukat",
                        company_name="Adalet Hukuk",
                        job_url="https://example.com/prune/3",
                        job_type="Tam Zamanlı",
                        source_platform="Youthall",
                        is_active=True,
                        scraped_at=now,
                        candidate_level=None,
                    ),
                    JobRecord(
                        title="Aydın Doğan Vakfı Akademi",
                        company_name="Aydın Doğan Vakfı",
                        job_url="https://example.com/prune/4",
                        job_type="Genç Yetenek Programı",
                        source_platform="Toptalent",
                        is_active=True,
                        scraped_at=now,
                        candidate_level=None,
                    ),
                    JobRecord(
                        title="Satış Destek Uzman Yardımcısı",
                        company_name="Kurumsal A.Ş.",
                        job_url="https://example.com/prune/5",
                        job_type="Tam Zamanlı",
                        source_platform="Youthall",
                        is_active=True,
                        scraped_at=now,
                        candidate_level=None,
                    ),
                ]
            )
            session.commit()

        removed, updated = self.repo.prune_non_university_and_backfill_levels()
        self.assertEqual(removed, 2)
        self.assertEqual(updated, 3)

        items, total = self.repo.search_jobs(active_only=True)
        self.assertEqual(total, 3)
        by_title = {rec.title: rec.candidate_level for rec in items}
        self.assertEqual(by_title["Stajyer Avukat"], CANDIDATE_LEVEL_INTERN)
        self.assertEqual(by_title["Aydın Doğan Vakfı Akademi"], CANDIDATE_LEVEL_PROGRAM)
        self.assertEqual(by_title["Satış Destek Uzman Yardımcısı"], CANDIDATE_LEVEL_GRADUATE)
