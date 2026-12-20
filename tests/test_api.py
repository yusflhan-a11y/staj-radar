from datetime import date, datetime, timedelta
import unittest

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from src.api import create_app
from src.db import JobRecord, JobRepository, create_db_engine, init_db
from src.models.job import RawJobListing
from src.pipeline import JobPipeline


class TestApiEndpoints(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_db_engine("sqlite:///:memory:")
        init_db(self.engine)
        self.repo = JobRepository(sessionmaker(bind=self.engine, autoflush=False, autocommit=False))

        sample_jobs = JobPipeline().process(
            [
                RawJobListing(
                    title="Python Backend Stajyeri",
                    company_name="Alpha Tech",
                    job_url="https://example.com/jobs/1",
                    location="İstanbul, Ankara (+3 şehir)",
                    all_locations=["İstanbul", "Ankara", "İzmir", "Bursa", "Mersin"],
                    work_model="Hibrit / Uzaktan",
                    job_type="Stajyer",
                    short_summary="Python ve FastAPI geliştirme",
                    full_description="Uzun ve detaylı Python backend staj açıklaması.",
                    published_at="01.12.2026",
                    application_deadline="31.12.2026",
                    source_department="Bilgi Teknolojileri",
                    source_platform="Youthall",
                ),
                RawJobListing(
                    title="Genel Yetenek Programı",
                    company_name="Beta Corp",
                    job_url="https://example.com/jobs/2",
                    location="Tüm Türkiye",
                    all_locations=["Adana", "İstanbul", "Trabzon"],
                    work_model="Hibrit / Ofiste / Uzaktan",
                    job_type="Management Trainee",
                    short_summary="Çok disiplinli genç yetenek programı",
                    full_description="Elektrik, Bilgisayar ve Finans öğrencileri başvurabilir.",
                    published_at="02.12.2026",
                    application_deadline="31.12.2026",
                    source_department="Satış, Bilgi Teknolojileri, Finans",
                    source_platform="Youthall",
                ),
                RawJobListing(
                    title="Hukuk Stajyeri",
                    company_name="Gamma Law",
                    job_url="https://example.com/jobs/3",
                    location="Ankara",
                    all_locations=["Ankara"],
                    work_model="Ofiste",
                    job_type="Stajyer",
                    short_summary="KVKK ve sözleşme hukuku",
                    full_description="Hukuk fakültesi öğrencileri için staj programı.",
                    published_at="10.11.2026",
                    application_deadline="28.11.2026",  # Son 30 gün içinde kapanmış
                    source_department="Hukuk",
                    source_platform="Youthall",
                ),
            ]
        )
        self.repo.save_jobs(sample_jobs)

        self.app = create_app(repository=self.repo)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self.engine.dispose()

    def test_health_endpoint(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["active_jobs"], 2)
        self.assertEqual(body["expired_jobs"], 1)
        self.assertEqual(body["total_jobs"], 3)

    def test_categories_match_jobs_totals(self) -> None:
        cat_resp = self.client.get("/categories")
        self.assertEqual(cat_resp.status_code, 200)
        cat_data = cat_resp.json()
        self.assertEqual(cat_data["total_active_jobs"], 2)

        for item in cat_data["categories"]:
            jobs_resp = self.client.get("/jobs", params={"department": item["name"]})
            self.assertEqual(jobs_resp.status_code, 200)
            self.assertEqual(
                jobs_resp.json()["total"],
                item["count"],
                f"Kategori sayısı uyuşmadı: {item['name']}",
            )

    def test_jobs_filters_and_pagination(self) -> None:
        # Gizli 5. şehir (Mersin) + include_nationwide=False
        r_mersin = self.client.get("/jobs", params={"city": "mersin", "include_nationwide": False})
        self.assertEqual(r_mersin.status_code, 200)
        self.assertEqual(r_mersin.json()["total"], 1)
        self.assertEqual(r_mersin.json()["items"][0]["company_name"], "Alpha Tech")
        # Liste cevabında ağır full_description dönmemeli
        self.assertNotIn("full_description", r_mersin.json()["items"][0])

        # Birleşik çalışma şekli (Uzaktan) + sayfalama
        r_p1 = self.client.get("/jobs", params={"work_model": "uzaktan", "page": 1, "limit": 1})
        self.assertEqual(r_p1.status_code, 200)
        p1 = r_p1.json()
        self.assertEqual(p1["total"], 2)
        self.assertEqual(p1["total_pages"], 2)
        self.assertTrue(p1["has_next"])
        self.assertEqual(len(p1["items"]), 1)

        r_p2 = self.client.get("/jobs", params={"work_model": "uzaktan", "page": 2, "limit": 1})
        p2 = r_p2.json()
        self.assertFalse(p2["has_next"])
        self.assertNotEqual(p1["items"][0]["id"], p2["items"][0]["id"])

        # Kelime arama
        r_q = self.client.get("/jobs", params={"q": "FastAPI"})
        self.assertEqual(r_q.json()["total"], 1)

    def test_expired_jobs_endpoint(self) -> None:
        resp = self.client.get("/jobs/expired")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["items"][0]["company_name"], "Gamma Law")
        self.assertFalse(data["items"][0]["is_active"])

    def test_single_job_detail_and_404(self) -> None:
        first_id = self.client.get("/jobs").json()["items"][0]["id"]
        detail_resp = self.client.get(f"/jobs/{first_id}")
        self.assertEqual(detail_resp.status_code, 200)
        detail = detail_resp.json()
        self.assertIn("full_description", detail)
        self.assertTrue(len(detail["full_description"]) > 10)

        missing_resp = self.client.get("/jobs/999999")
        self.assertEqual(missing_resp.status_code, 404)

    def test_filters_endpoint_and_sorting_params(self) -> None:
        flt_resp = self.client.get("/filters")
        self.assertEqual(flt_resp.status_code, 200)
        flt = flt_resp.json()
        self.assertEqual(flt["platforms"], [{"name": "Youthall", "count": 2}])
        self.assertIn("İstanbul", flt["cities"])
        self.assertIn("Hibrit", flt["work_models"])
        self.assertIn("Stajyer", flt["job_types"])
        self.assertIn("deadline_asc", flt["sort_options"])

        comp_resp = self.client.get("/jobs", params={"sort": "company_asc"})
        self.assertEqual(comp_resp.status_code, 200)
        companies = [item["company_name"] for item in comp_resp.json()["items"]]
        self.assertEqual(companies, ["Alpha Tech", "Beta Corp"])

        exp_resp = self.client.get("/jobs/expired", params={"sort": "deadline_asc"})
        self.assertEqual(exp_resp.status_code, 200)
        self.assertEqual(exp_resp.json()["total"], 1)

        bad_sort = self.client.get("/jobs", params={"sort": "invalid_mode"})
        self.assertEqual(bad_sort.status_code, 422)

    def test_alternate_sources_exposed_in_api(self) -> None:
        dup_job = JobPipeline().process(
            [
                RawJobListing(
                    title="Python Backend Stajyeri",
                    company_name="Alpha Tech A.Ş.",
                    job_url="https://toptalent.co/alpha-tech-python-backend-stajyeri",
                    work_model="Uzaktan",
                    application_deadline="31.12.2026",
                    source_platform="Toptalent",
                )
            ]
        )
        self.repo.save_jobs(dup_job)

        list_resp = self.client.get("/jobs", params={"platform": "Toptalent"})
        self.assertEqual(list_resp.status_code, 200)
        body = list_resp.json()
        self.assertEqual(body["total"], 1)
        item = body["items"][0]
        self.assertEqual(item["source_platform"], "Youthall")
        self.assertEqual(
            item["alternate_sources"],
            [
                {
                    "platform": "Toptalent",
                    "url": "https://toptalent.co/alpha-tech-python-backend-stajyeri",
                }
            ],
        )

        detail_resp = self.client.get(f"/jobs/{item['id']}")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()["alternate_sources"], item["alternate_sources"])

    def test_api_city_filter_boundary_matching(self) -> None:
        now = datetime.now()
        with self.repo.session_factory() as session:
            session.add_all(
                [
                    JobRecord(
                        title="Safranbolu Pozisyonu",
                        company_name="SafCo",
                        job_url="https://example.com/api-city/1",
                        location="Safranbolu",
                        all_locations=None,
                        source_platform="Youthall",
                        is_active=True,
                        scraped_at=now,
                    ),
                    JobRecord(
                        title="Gümüşhane Pozisyonu",
                        company_name="GumCo",
                        job_url="https://example.com/api-city/2",
                        location="Gümüşhane",
                        all_locations=None,
                        source_platform="Youthall",
                        is_active=True,
                        scraped_at=now,
                    ),
                    JobRecord(
                        title="Okumuş Pozisyonu",
                        company_name="OkuCo",
                        job_url="https://example.com/api-city/3",
                        location="Okumuş",
                        all_locations=None,
                        source_platform="Youthall",
                        is_active=True,
                        scraped_at=now,
                    ),
                    JobRecord(
                        title="Akarsu Pozisyonu",
                        company_name="AkarCo",
                        job_url="https://example.com/api-city/4",
                        location="Akarsu",
                        all_locations=None,
                        source_platform="Youthall",
                        is_active=True,
                        scraped_at=now,
                    ),
                    JobRecord(
                        title="İstanbul Avrupa Pozisyonu",
                        company_name="AvrupaCo",
                        job_url="https://example.com/api-city/5",
                        location="İstanbul Avrupa",
                        all_locations=None,
                        source_platform="Toptalent",
                        is_active=True,
                        scraped_at=now,
                    ),
                ]
            )
            session.commit()

        for false_city in ("Bolu", "Muş", "Kars"):
            with self.subTest(city=false_city):
                resp = self.client.get(
                    "/jobs", params={"city": false_city, "include_nationwide": False}
                )
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.json()["total"], 0)

        ist_resp = self.client.get(
            "/jobs", params={"city": "İstanbul", "include_nationwide": False}
        )
        self.assertEqual(ist_resp.status_code, 200)
        ist_companies = {item["company_name"] for item in ist_resp.json()["items"]}
        self.assertIn("Alpha Tech", ist_companies)
        self.assertIn("AvrupaCo", ist_companies)

        ank_resp = self.client.get(
            "/jobs", params={"city": "Ankara", "include_nationwide": False}
        )
        self.assertEqual(ank_resp.status_code, 200)
        ank_companies = {item["company_name"] for item in ank_resp.json()["items"]}
        self.assertIn("Alpha Tech", ank_companies)

    def test_get_job_detail_refreshes_expired_and_preserves_archive(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        repo = JobRepository(sf)

        recent_past = date.today() - timedelta(days=5)
        old_past = date.today() - timedelta(days=45)
        now = datetime.now()

        with sf() as session:
            recent_rec = JobRecord(
                title="Yeni Kapanmış İlan",
                company_name="RecentExp Co",
                job_url="https://example.com/exp/recent",
                application_deadline=recent_past.strftime("%d.%m.%Y"),
                deadline_date=recent_past,
                source_platform="Youthall",
                is_active=True,  # DB'de başlangıçta aktif işaretli
                scraped_at=now,
            )
            old_rec = JobRecord(
                title="Çok Eski Kapanmış İlan",
                company_name="OldExp Co",
                job_url="https://example.com/exp/old",
                application_deadline=old_past.strftime("%d.%m.%Y"),
                deadline_date=old_past,
                source_platform="Youthall",
                is_active=True,  # DB'de başlangıçta aktif işaretli (>30 gün geçmiş)
                scraped_at=now,
            )
            session.add_all([recent_rec, old_rec])
            session.commit()
            recent_id = recent_rec.id
            old_id = old_rec.id

        app = create_app(repository=repo, refresh_interval_seconds=0)
        with TestClient(app) as client:
            # Önce başka endpoint çağırmadan doğrudan GET /jobs/{id} ile tazelemeyi doğrula
            recent_resp = client.get(f"/jobs/{recent_id}")
            self.assertEqual(recent_resp.status_code, 200)
            self.assertFalse(recent_resp.json()["is_active"])

            # 30 günü geçen ilanlar artık DB'den silinmez; doğrudan detaydan erişilebilir kalır
            old_resp = client.get(f"/jobs/{old_id}")
            self.assertEqual(old_resp.status_code, 200)
            self.assertFalse(old_resp.json()["is_active"])

            # Geçmiş sekmesi (days=30) ise yalnızca son 30 günü gösterir
            expired_resp = client.get("/jobs/expired", params={"days": 30})
            self.assertEqual(expired_resp.status_code, 200)
            expired_ids = [item["id"] for item in expired_resp.json()["items"]]
            self.assertEqual(expired_ids, [recent_id])

        engine.dispose()


if __name__ == "__main__":
    unittest.main()
