from datetime import date, datetime, timedelta
import unittest
from unittest.mock import MagicMock, patch

from sqlalchemy.orm import sessionmaker

from src.db import JobRepository, create_db_engine, init_db, parse_deadline_date
from src.models.job import RawJobListing
from src.pipeline import JobPipeline
from src.scheduler import FULL_SYNC_STATE_KEY, YouthallWatcher
from src.scrapers.youthall_scraper import YouthallScraper


class TestDeadlineParsing(unittest.TestCase):
    def test_supported_deadline_formats(self) -> None:
        cases = {
            "31.12.2026": date(2026, 12, 31),
            "31/12/2026": date(2026, 12, 31),
            "31-12-2026": date(2026, 12, 31),
            "2026-12-31": date(2026, 12, 31),
            "2026-12-31T23:59:59+03:00": date(2026, 12, 31),
            "Son başvuru: 31.12.2026": date(2026, 12, 31),
            "31 Aralık 2026": date(2026, 12, 31),
            "7 Ara 2026": date(2026, 12, 7),
            "15 Şubat 2027": date(2027, 2, 15),
            "5 Ağustos 2026": date(2026, 8, 5),
            "December 31, 2026": date(2026, 12, 31),
            "31 Dec 2026": date(2026, 12, 31),
            "Bilinmiyor": None,
            "Belirtilmemiş": None,
            "": None,
            None: None,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(parse_deadline_date(raw), expected)


class TestRepositoryAndSafetyGuards(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_db_engine("sqlite:///:memory:")
        init_db(self.engine)
        self.repo = JobRepository(sessionmaker(bind=self.engine, autoflush=False, autocommit=False))

    def tearDown(self) -> None:
        self.engine.dispose()

    def _sample_job(self, idx: int, **overrides) -> RawJobListing:
        data = {
            "title": f"Python Stajyeri {idx}",
            "company_name": f"Şirket {idx}",
            "job_url": f"https://example.com/jobs/{idx}",
            "location": "İstanbul",
            "all_locations": ["İstanbul"],
            "work_model": "Hibrit",
            "job_type": "Stajyer",
            "short_summary": "Python ve FastAPI geliştirme",
            "full_description": "Detaylı ilan açıklaması metni...",
            "published_at": "01.12.2026",
            "application_deadline": "31.12.2026",
            "source_department": "Bilgi Teknolojileri",
            "source_platform": "Youthall",
        }
        data.update(overrides)
        return RawJobListing(**data)

    def test_mass_deactivation_safety_guard(self) -> None:
        """10+ aktif ilanın %50'sinden fazlası tek turda pasif yapılmak istenirse engellenmeli."""
        jobs = JobPipeline().process([self._sample_job(i) for i in range(1, 13)])
        self.repo.save_jobs(jobs)
        self.assertEqual(self.repo.count_jobs(active_only=True), 12)

        # HTML kırılıp sadece 2 ilan geldiğini simüle et -> 10/12 (%83) pasiflenecekti -> ENGELLENMELİ (None)
        deactivated = self.repo.mark_missing_as_inactive(
            "Youthall", ["https://example.com/jobs/1", "https://example.com/jobs/2"]
        )
        self.assertIsNone(deactivated)
        self.assertEqual(self.repo.count_jobs(active_only=True), 12)

        # Normal kapanma: 12 ilandan 2'si kalktı (%16 < %50) -> izin verilmeli
        remaining_10 = [f"https://example.com/jobs/{i}" for i in range(1, 11)]
        deactivated_normal = self.repo.mark_missing_as_inactive("Youthall", remaining_10)
        self.assertEqual(deactivated_normal, 2)
        self.assertEqual(self.repo.count_jobs(active_only=True), 10)

    def test_watcher_full_sync_guard_does_not_update_sync_timestamp(self) -> None:
        """
        12 aktif ilandan sadece 2'si ayrıştırıldığında güvenlik koruması tetiklenmeli,
        son tam tarama zamanı güncellenmemeli ve 24 saat yerine 1 saat sonra yeniden denenmelidir.
        """
        jobs = JobPipeline().process([self._sample_job(i) for i in range(1, 13)])
        self.repo.save_jobs(jobs)

        watcher = YouthallWatcher(repository=self.repo, full_sync_retry_minutes=60)
        only_two = [self._sample_job(1), self._sample_job(2)]

        def fake_scrape(scraper_self):
            scraper_self.last_scrape_completed = True
            return only_two

        with patch.object(YouthallScraper, "scrape", fake_scrape):
            watcher.run_full_sync()

        # Koruma 12 ilanı korudu ve senkronizasyon zamanı YAZILMADI
        self.assertEqual(self.repo.count_jobs(active_only=True), 12)
        self.assertIsNone(self.repo.get_sync_timestamp(FULL_SYNC_STATE_KEY))

        # 5 dk sonra hemen tekrar saldırmamalı, 61 dk sonra tekrar tam tarama istemeli (24 saat beklememeli)
        now = datetime.now()
        self.assertFalse(watcher.needs_full_sync(now + timedelta(minutes=5)))
        self.assertTrue(watcher.needs_full_sync(now + timedelta(minutes=61)))

    def test_silent_zero_parse_marks_scrape_incomplete(self) -> None:
        """HTTP 200 dönse bile 0 ilan ayrıştırılırsa tarama tamamlanmamış sayılmalı."""
        scraper = YouthallScraper(max_pages=None, fetch_details=False)
        with patch.object(YouthallScraper, "fetch_page", return_value="<html><body>Degismis HTML</body></html>"):
            jobs = scraper.scrape()
        self.assertEqual(jobs, [])
        self.assertFalse(scraper.last_scrape_completed)

    def test_connection_pooling_reuses_single_client(self) -> None:
        """BaseScraper birden fazla fetch_page çağrısında tek httpx.Client paylaşmalı."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "<html>ok</html>"
        mock_response.raise_for_status.return_value = None

        mock_client = MagicMock()
        mock_client.is_closed = False
        mock_client.get.return_value = mock_response

        with patch("src.scrapers.base_scraper.httpx.Client", return_value=mock_client) as client_cls:
            with YouthallScraper() as scraper:
                self.assertEqual(scraper.fetch_page("https://example.com/1"), "<html>ok</html>")
                self.assertEqual(scraper.fetch_page("https://example.com/2"), "<html>ok</html>")
            self.assertEqual(client_cls.call_count, 1)
            self.assertEqual(mock_client.get.call_count, 2)
            mock_client.close.assert_called_once()

    def test_filters_pagination_and_category_counts_match(self) -> None:
        """all_locations, work_model contains, sayfalama ve category_summary == search_jobs kontrolü."""
        jobs = JobPipeline().process(
            [
                self._sample_job(
                    1,
                    location="İstanbul, Ankara (+3 şehir)",
                    all_locations=["İstanbul", "Ankara", "İzmir", "Bursa", "Mersin"],
                    work_model="Hibrit / Uzaktan",
                ),
                self._sample_job(
                    2,
                    title="Genel Yetenek",
                    location="Tüm Türkiye",
                    all_locations=["Adana", "Trabzon"],
                    work_model="Hibrit / Ofiste / Uzaktan",
                    source_department="Satış, Bilgi Teknolojileri, Finans",
                ),
            ]
        )
        self.repo.save_jobs(jobs)

        # Gizli 5. şehir (Mersin) + Türkçe küçük harf (izmir)
        _, mersin_only = self.repo.search_jobs(city="mersin", include_nationwide=False)
        self.assertEqual(mersin_only, 1)
        _, izmir_only = self.repo.search_jobs(city="izmir", include_nationwide=False)
        self.assertEqual(izmir_only, 1)

        # Birleşik çalışma şekli contains
        _, remote_total = self.repo.search_jobs(work_model="uzaktan")
        self.assertEqual(remote_total, 2)

        # Her kategori için summary == search_jobs
        for cat, cnt in self.repo.category_summary(active_only=True):
            _, actual = self.repo.search_jobs(department_category=cat, active_only=True)
            self.assertEqual(actual, cnt, f"Sayı uyumsuzluğu: {cat}")

    def test_shallow_scrape_does_not_overwrite_rich_data(self) -> None:
        """Detay çekilemezse veya --hizli çalıştırılırsa mevcut dolu alanlar korunmalı."""
        rich = JobPipeline().process([self._sample_job(1)])[0]
        self.repo.save_jobs([rich])

        shallow = JobPipeline().process(
            [
                self._sample_job(
                    1,
                    full_description=None,
                    published_at=None,
                    source_department=None,
                    work_model=None,
                )
            ]
        )[0]
        self.repo.save_jobs([shallow])

        saved = self.repo.get_jobs(limit=1)[0]
        self.assertEqual(saved.full_description, "Detaylı ilan açıklaması metni...")
        self.assertEqual(saved.published_at, "01.12.2026")
        self.assertEqual(saved.source_department, "Bilgi Teknolojileri")
        self.assertEqual(saved.work_model, "Hibrit")

    def test_watcher_persistent_sync_state_and_30_day_purge(self) -> None:
        """Son tam tarama zamanı DB'de saklanmalı ve 30 günü geçen pasif ilanlar silinmeli."""
        now = datetime(2026, 12, 4, 12, 0, 0)
        old_job = self._sample_job(1, application_deadline="15 Ekim 2026")
        recent_expired = self._sample_job(2, application_deadline="25 Kasım 2026")
        self.repo.save_jobs(JobPipeline().process([old_job, recent_expired]))

        purged = self.repo.purge_old_expired_jobs(days=30, reference_time=now)
        self.assertEqual(purged, 1)
        remaining = self.repo.get_recently_expired_jobs(days=30, reference_time=now)
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].job_url, "https://example.com/jobs/2")

        self.repo.set_sync_timestamp(FULL_SYNC_STATE_KEY, now)
        watcher = YouthallWatcher(repository=self.repo)
        self.assertFalse(watcher.needs_full_sync(now + timedelta(hours=1)))
        self.assertTrue(watcher.needs_full_sync(now + timedelta(hours=25)))


if __name__ == "__main__":
    unittest.main()
