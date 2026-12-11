import contextlib
from datetime import date, datetime, timedelta
import io
import json
import sys
import unittest
from unittest.mock import MagicMock, patch

from sqlalchemy.orm import sessionmaker

import main as cli_main
from src.db import JobRecord, JobRepository, create_db_engine, init_db
from src.models.job import RawJobListing
from src.pipeline import JobPipeline
from src.scheduler import StajRadarWatcher, sync_state_key_for_platform


class TestMainCli(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_db_engine("sqlite:///:memory:")
        init_db(self.engine)
        self.sf = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.repo = JobRepository(self.sf)

        past_date = date.today() - timedelta(days=5)
        future_date = date.today() + timedelta(days=20)
        now = datetime.now()

        with self.sf() as session:
            session.add_all(
                [
                    JobRecord(
                        title="Backend Stajyeri",
                        company_name="Alpha Tech",
                        job_url="https://www.youthall.com/tr/job/alpha-1",
                        alternate_urls=json.dumps(
                            [{"platform": "Toptalent", "url": "https://toptalent.co/alpha-1"}]
                        ),
                        location="İstanbul",
                        all_locations="İstanbul",
                        work_model="Hibrit",
                        job_type="Stajyer",
                        short_summary="Python FastAPI stajı",
                        application_deadline=future_date.strftime("%d.%m.%Y"),
                        deadline_date=future_date,
                        department_category="Bilgisayar & Yazılım",
                        eligible_departments="Bilgisayar & Yazılım",
                        source_platform="Youthall",
                        is_active=True,
                        scraped_at=now,
                    ),
                    JobRecord(
                        title="Finans Stajyeri",
                        company_name="Beta Finans",
                        job_url="https://toptalent.co/beta-finans-1",
                        location="Ankara",
                        all_locations="Ankara",
                        work_model="Ofiste",
                        job_type="Stajyer",
                        short_summary="Kurumsal finans stajı",
                        application_deadline=future_date.strftime("%d.%m.%Y"),
                        deadline_date=future_date,
                        department_category="Ekonomi, İşletme & Finans",
                        eligible_departments="Ekonomi, İşletme & Finans",
                        source_platform="Toptalent",
                        is_active=True,
                        scraped_at=now,
                    ),
                    JobRecord(
                        title="Kapanmış Pazarlama İlanı",
                        company_name="Gamma Medya",
                        job_url="https://www.youthall.com/tr/job/gamma-old",
                        location="İzmir",
                        all_locations="İzmir",
                        work_model="Uzaktan",
                        job_type="Stajyer",
                        short_summary="Dijital pazarlama stajı",
                        application_deadline=past_date.strftime("%d.%m.%Y"),
                        deadline_date=past_date,
                        department_category="Pazarlama & Reklam",
                        eligible_departments="Pazarlama & Reklam",
                        source_platform="Youthall",
                        is_active=False,
                        expired_at=now - timedelta(days=5),
                        scraped_at=now - timedelta(days=10),
                    ),
                ]
            )
            session.commit()

    def tearDown(self) -> None:
        self.engine.dispose()

    def _run_cli(self, argv: list[str]) -> str:
        buf = io.StringIO()
        with (
            patch.object(sys, "argv", ["main.py", *argv]),
            patch("main.init_db"),
            patch("main.JobRepository", return_value=self.repo),
            contextlib.redirect_stdout(buf),
        ):
            cli_main.main()
        return buf.getvalue()

    def test_print_jobs_formats_alternate_urls_expired_badge_and_limit(self) -> None:
        jobs, _ = self.repo.search_jobs(active_only=False, sort="company_asc")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli_main.print_jobs(jobs, limit=2)
        out = buf.getvalue()

        self.assertIn("[Youthall + Toptalent]", out)
        self.assertIn("Alpha Tech — Backend Stajyeri", out)
        self.assertIn("Beta Finans — Finans Stajyeri", out)
        self.assertIn("... ve 1 ilan daha.", out)

        # Süresi dolmuş rozeti kontrolü
        buf_all = io.StringIO()
        with contextlib.redirect_stdout(buf_all):
            cli_main.print_jobs(jobs, limit=10)
        self.assertIn("[SÜRESİ DOLDU]", buf_all.getvalue())

    def test_cli_liste_tumu_kaynak_sirala_limit_and_kapananlar(self) -> None:
        # 1. --liste (yalnızca aktifler: 2 ilan)
        out_active = self._run_cli(["--liste"])
        self.assertIn("2 aktif ilan", out_active)
        self.assertIn("Alpha Tech", out_active)
        self.assertNotIn("Gamma Medya", out_active)

        # 2. --liste --tumu (pasif dahil) + --sirala company_asc + --limit 10 / --limit 2
        out_all_full = self._run_cli(["--liste", "--tumu", "--sirala", "company_asc", "--limit", "10"])
        self.assertIn("Alpha Tech", out_all_full)
        self.assertIn("Beta Finans", out_all_full)
        self.assertIn("Gamma Medya", out_all_full)
        self.assertIn("[SÜRESİ DOLDU]", out_all_full)

        out_all_limited = self._run_cli(["--liste", "--tumu", "--sirala", "company_asc", "--limit", "2"])
        self.assertIn("Alpha Tech", out_all_limited)
        self.assertIn("Beta Finans", out_all_limited)
        self.assertNotIn("Gamma Medya", out_all_limited)

        # 3. --liste --kaynak toptalent (çapraz platform alternate_urls dahil)
        out_toptalent = self._run_cli(["--liste", "--kaynak", "toptalent"])
        self.assertIn("toplam 2 eşleşen ilan", out_toptalent)
        self.assertIn("[Youthall + Toptalent]", out_toptalent)

        # 4. --kapananlar --kaynak youthall
        out_expired = self._run_cli(["--kapananlar", "--kaynak", "youthall", "--limit", "5"])
        self.assertIn("Son 30 günde kapanan eşleşen ilan sayısı: 1", out_expired)
        self.assertIn("Gamma Medya", out_expired)
        self.assertIn("[SÜRESİ DOLDU]", out_expired)

    def test_cli_scrape_staj_hizli_and_full_scan_flags(self) -> None:
        future_str = (date.today() + timedelta(days=30)).strftime("%d.%m.%Y")
        scraped_youthall = RawJobListing(
            title="Yeni Staj İlanı",
            company_name="Delta Yazılım",
            job_url="https://www.youthall.com/tr/job/delta-staj",
            location="İstanbul",
            all_locations=["İstanbul"],
            application_deadline=future_str,
            source_platform="Youthall",
        )
        scraped_toptalent = RawJobListing(
            title="Tam Tarama İlanı",
            company_name="Epsilon Tech",
            job_url="https://toptalent.co/epsilon-1",
            location="Ankara",
            all_locations=["Ankara"],
            application_deadline=future_str,
            source_platform="Toptalent",
        )

        mock_y_scraper = MagicMock()
        mock_y_scraper.last_scrape_completed = True
        mock_y_scraper.scrape.return_value = [scraped_youthall]

        with patch("main.YouthallScraper", return_value=mock_y_scraper) as y_cls:
            out = self._run_cli(["--staj", "--hizli", "--kaynak", "youthall", "--pages", "1"])

        y_cls.assert_called_once_with(
            category_path="/tr/is-ilanlari/stajyer/",
            max_pages=1,
            fetch_details=False,
        )
        self.assertIn("1 temiz ilan işlendi (1 yeni eklendi", out)
        self.assertIn("Delta Yazılım", out)
        # --staj ile is_full_scan=False olduğundan sync_state yazılmamalı
        self.assertIsNone(self.repo.get_sync_timestamp(sync_state_key_for_platform("Youthall")))

        # --pages 0 --kaynak toptalent -> tam tarama sync_state güncellemesi ve missing pasifleme
        mock_t_scraper = MagicMock()
        mock_t_scraper.last_scrape_completed = True
        mock_t_scraper.scrape.return_value = [scraped_toptalent]

        with patch("main.ToptalentScraper", return_value=mock_t_scraper) as t_cls:
            out_full = self._run_cli(["--pages", "0", "--kaynak", "toptalent", "--limit", "5"])

        t_cls.assert_called_once_with(
            only_internships=False,
            max_pages=None,
            fetch_details=True,
        )
        self.assertIn("Epsilon Tech", out_full)
        self.assertIsNotNone(
            self.repo.get_sync_timestamp(sync_state_key_for_platform("Toptalent"))
        )

    def test_cli_api_and_nobetci_modes(self) -> None:
        with patch("uvicorn.run") as mock_uvicorn:
            self._run_cli(["--api", "--host", "0.0.0.0", "--port", "9001"])
        mock_uvicorn.assert_called_once_with(
            "src.api.app:app", host="0.0.0.0", port=9001, reload=False
        )

        mock_watcher = MagicMock()
        with patch("main.StajRadarWatcher", return_value=mock_watcher) as watcher_cls:
            self._run_cli(
                ["--nobetci", "--gunduz-dk", "3", "--gece-dk", "15", "--kaynak", "youthall"]
            )
        watcher_cls.assert_called_once_with(
            day_interval_minutes=3,
            night_interval_minutes=15,
            repository=self.repo,
            platforms=("Youthall",),
        )
        mock_watcher.run_forever.assert_called_once()


class TestStajRadarWatcher(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_db_engine("sqlite:///:memory:")
        init_db(self.engine)
        self.repo = JobRepository(sessionmaker(bind=self.engine, autoflush=False, autocommit=False))

    def tearDown(self) -> None:
        self.engine.dispose()

    def _make_job(self, idx: int, platform: str = "Youthall", **overrides) -> RawJobListing:
        future_str = (date.today() + timedelta(days=30)).strftime("%d.%m.%Y")
        base_url = (
            f"https://www.youthall.com/tr/job/w-{idx}"
            if platform == "Youthall"
            else f"https://toptalent.co/w-{idx}"
        )
        data = {
            "title": f"Yazılım Stajyeri {idx}",
            "company_name": f"WatcherCo {idx}",
            "job_url": base_url,
            "location": "İstanbul",
            "all_locations": ["İstanbul"],
            "application_deadline": future_str,
            "source_platform": platform,
        }
        data.update(overrides)
        return RawJobListing(**data)

    def test_run_quick_check_uses_known_urls_and_tracks_skipped_pipeline_urls(self) -> None:
        existing = JobPipeline().process([self._make_job(1, platform="Youthall")])
        self.repo.save_jobs(existing)

        watcher = StajRadarWatcher(repository=self.repo, platforms=("Youthall",))

        # İki kopya ilan dönsün -> pipeline ikincisini (dup_url) eleyip _skipped_pipeline_urls'e eklemeli
        kept_job = self._make_job(2, platform="Youthall", company_name="DupCo A.Ş.", title="Data Intern")
        dropped_dup = self._make_job(
            3, platform="Youthall", company_name="DupCo", title="Data Intern"
        )
        seen_known_args = []

        class _FakeQuickScraper:
            def scrape(self):
                return [kept_job, dropped_dup]

        def fake_build_scraper(platform, max_pages, known_urls=None):
            seen_known_args.append((platform, max_pages, set(known_urls or set())))
            return _FakeQuickScraper()

        with patch.object(watcher, "_build_scraper", side_effect=fake_build_scraper):
            inserted = watcher.run_quick_check("Youthall")

        self.assertEqual(inserted, 1)
        self.assertEqual(seen_known_args[0][0], "Youthall")
        self.assertEqual(seen_known_args[0][1], 1)
        self.assertIn(str(existing[0].job_url), seen_known_args[0][2])
        self.assertIn(str(dropped_dup.job_url), watcher._skipped_pipeline_urls["Youthall"])

        # İkinci hızlı kontrolde hem veritabanındaki aktif URL hem _skipped_pipeline_urls atlanmalı
        class _FakeEmptyScraper:
            def scrape(self):
                return []

        def fake_build_second(platform, max_pages, known_urls=None):
            seen_known_args.append((platform, max_pages, set(known_urls or set())))
            return _FakeEmptyScraper()

        with patch.object(watcher, "_build_scraper", side_effect=fake_build_second):
            inserted_second = watcher.run_quick_check("Youthall")

        self.assertEqual(inserted_second, 0)
        self.assertIn(str(kept_job.job_url), seen_known_args[1][2])
        self.assertIn(str(dropped_dup.job_url), seen_known_args[1][2])

    def test_run_full_sync_completion_guard_and_incomplete_retry(self) -> None:
        # 12 aktif ilan ekle
        self.repo.save_jobs(JobPipeline().process([self._make_job(i) for i in range(1, 13)]))
        watcher = StajRadarWatcher(
            repository=self.repo,
            platforms=("Youthall",),
            full_sync_retry_minutes=60,
        )
        watcher._skipped_pipeline_urls["Youthall"].add("https://www.youthall.com/tr/job/stale-skip")

        # 1. Yarım kalan tarama -> last_scrape_completed=False -> retry ayarlanır, sync_state yazılmaz
        class _IncompleteScraper:
            last_scrape_completed = False

            def scrape(self):
                return [self._outer._make_job(1)]

        _IncompleteScraper._outer = self
        with patch.object(watcher, "_build_scraper", return_value=_IncompleteScraper()):
            ins, upd, deact = watcher.run_full_sync("Youthall")

        self.assertEqual((ins, upd, deact), (0, 1, 0))
        self.assertIsNone(self.repo.get_sync_timestamp("youthall_last_full_sync"))
        self.assertIsNotNone(watcher._full_sync_retry_after["Youthall"])

        # 2. Güvenlik koruması tetiklenen tarama (12 ilandan 2'si döndü) -> koruma devrede
        watcher._full_sync_retry_after["Youthall"] = None

        class _GuardTriggeredScraper:
            last_scrape_completed = True

            def scrape(self):
                return [self._outer._make_job(1), self._outer._make_job(2)]

        _GuardTriggeredScraper._outer = self
        with patch.object(watcher, "_build_scraper", return_value=_GuardTriggeredScraper()):
            ins_g, upd_g, deact_g = watcher.run_full_sync("Youthall")

        self.assertEqual((ins_g, upd_g, deact_g), (0, 2, 0))
        self.assertEqual(self.repo.count_jobs(active_only=True), 12)
        self.assertIsNone(self.repo.get_sync_timestamp("youthall_last_full_sync"))
        now = datetime.now()
        self.assertFalse(watcher.needs_full_sync("Youthall", now + timedelta(minutes=10)))
        self.assertTrue(watcher.needs_full_sync("Youthall", now + timedelta(minutes=65)))

        # 3. Başarılı tam tarama (12 ilandan 10'u aktif, 2'si normal kapandı) ->
        #    2 ilan pasiflenir, sync_state yazılır ve _skipped_pipeline_urls temizlenir
        watcher._full_sync_retry_after["Youthall"] = None

        class _SuccessScraper:
            last_scrape_completed = True

            def scrape(self):
                return [self._outer._make_job(i) for i in range(1, 11)]

        _SuccessScraper._outer = self
        with patch.object(watcher, "_build_scraper", return_value=_SuccessScraper()):
            ins_s, upd_s, deact_s = watcher.run_full_sync("Youthall")

        self.assertEqual((ins_s, upd_s, deact_s), (0, 10, 2))
        self.assertEqual(self.repo.count_jobs(active_only=True), 10)
        self.assertIsNotNone(self.repo.get_sync_timestamp("youthall_last_full_sync"))
        self.assertEqual(watcher._skipped_pipeline_urls["Youthall"], set())

    def test_run_forever_loop_exception_recovery_and_keyboard_interrupt_exit(self) -> None:
        watcher = StajRadarWatcher(
            day_interval_minutes=5,
            night_interval_minutes=30,
            jitter_min_seconds=0,
            jitter_max_seconds=0,
            repository=self.repo,
            platforms=("Youthall",),
        )
        # Son tam tarama yeni yapılmış gibi ayarla -> run_cycle hızlı kontrole gider
        recent_sync = datetime.now() - timedelta(minutes=30)
        self.repo.set_sync_timestamp("youthall_last_full_sync", recent_sync)

        cycle_calls = {"count": 0}

        def fake_quick_check(platform):
            cycle_calls["count"] += 1
            if cycle_calls["count"] == 1:
                raise RuntimeError("Geçici ağ hatası")
            return 0

        sleep_calls = {"count": 0}

        def fake_sleep(seconds):
            sleep_calls["count"] += 1
            if sleep_calls["count"] >= 2:
                raise KeyboardInterrupt()

        with (
            patch("src.scheduler.init_db") as mock_init_db,
            patch.object(watcher, "run_quick_check", side_effect=fake_quick_check),
            patch("src.scheduler.time.sleep", side_effect=fake_sleep),
        ):
            watcher.run_forever()

        mock_init_db.assert_called_once()
        self.assertEqual(cycle_calls["count"], 2)
        self.assertEqual(sleep_calls["count"], 2)
        # İlk turdaki exception _full_sync_retry_after'ı doldurmuş olmalı
        self.assertIsNotNone(watcher._full_sync_retry_after["Youthall"])


if __name__ == "__main__":
    unittest.main()
