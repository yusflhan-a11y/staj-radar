from datetime import date, datetime, timedelta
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

        # Tekrar çağrıldığında hiç mükerrer olmadığı için 0 döndürmeli
        self.assertEqual(repo.deduplicate_existing_jobs(), 0)

        engine.dispose()

    def test_dedup_no_self_url_in_alternate_urls(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        repo = JobRepository(sf)

        dedup_key = "mirrorco::cross self check"
        with sf() as session:
            session.add(
                JobRecord(
                    title="Cross Self Check",
                    company_name="MirrorCo",
                    job_url="https://y/mirror",
                    source_platform="Youthall",
                    is_active=True,
                    dedup_key=dedup_key,
                    scraped_at=datetime.now(),
                )
            )
            session.add(
                JobRecord(
                    title="Cross Self Check",
                    company_name="MirrorCo",
                    job_url="https://t/mirror",
                    alternate_urls=json.dumps([{"platform": "Youthall", "url": "https://y/mirror"}]),
                    source_platform="Toptalent",
                    is_active=False,
                    dedup_key=dedup_key,
                    scraped_at=datetime.now(),
                )
            )
            session.commit()

        merged = repo.deduplicate_existing_jobs()
        self.assertEqual(merged, 1)

        all_rows, total = repo.search_jobs(active_only=False)
        self.assertEqual(total, 1)
        canonical = all_rows[0]
        self.assertEqual(canonical.job_url, "https://y/mirror")

        alts = json.loads(canonical.alternate_urls or "[]")
        self.assertEqual(alts, [{"platform": "Toptalent", "url": "https://t/mirror"}])
        self.assertNotIn(canonical.job_url, [alt["url"] for alt in alts])

        engine.dispose()

    def test_save_jobs_intra_batch_deduplication(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        repo = JobRepository(sessionmaker(bind=engine, autoflush=False, autocommit=False))

        batch = JobPipeline().process(
            [
                RawJobListing(
                    title="Veri Bilimi Stajyeri",
                    company_name="Delta Teknoloji A.Ş.",
                    job_url="https://www.youthall.com/tr/job/delta-1",
                    location="İstanbul",
                    all_locations=["İstanbul"],
                    application_deadline="15.12.2026",
                    source_platform="Youthall",
                ),
                RawJobListing(
                    title="Veri Bilimi Stajyeri",
                    company_name="Delta Teknoloji",
                    job_url="https://toptalent.co/delta-veri-bilimi-stajyeri",
                    work_model="Hibrit",
                    application_deadline="31.12.2026",
                    source_platform="Toptalent",
                ),
            ]
        )
        # Pipeline ikiliyi zaten tekilleştirse bile doğrudan save_jobs() içi batch korumasını doğrula
        raw_pair = [
            RawJobListing(
                title="Veri Bilimi Stajyeri",
                company_name="Delta Teknoloji A.Ş.",
                job_url="https://www.youthall.com/tr/job/delta-1",
                location="İstanbul",
                all_locations=["İstanbul"],
                application_deadline="15.12.2026",
                source_platform="Youthall",
            ),
            RawJobListing(
                title="Veri Bilimi Stajyeri",
                company_name="Delta Teknoloji",
                job_url="https://toptalent.co/delta-veri-bilimi-stajyeri",
                work_model="Hibrit",
                application_deadline="31.12.2026",
                source_platform="Toptalent",
            ),
        ]
        self.assertEqual(len(batch), 1)
        ins, upd = repo.save_jobs(raw_pair)
        self.assertEqual((ins, upd), (1, 1))
        self.assertEqual(repo.count_jobs(active_only=True), 1)

        rec = repo.get_jobs()[0]
        self.assertEqual(rec.source_platform, "Youthall")
        self.assertEqual(rec.work_model, "Hibrit")
        self.assertEqual(rec.deadline_date, date(2026, 12, 31))
        self.assertEqual(
            json.loads(rec.alternate_urls),
            [{"platform": "Toptalent", "url": "https://toptalent.co/delta-veri-bilimi-stajyeri"}],
        )
        engine.dispose()

    def test_cross_platform_deadline_merge_keeps_later_date_both_directions(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        repo = JobRepository(sessionmaker(bind=engine, autoflush=False, autocommit=False))

        # Yön 1: Mevcut 31.12.2026, yeni gelen 15.12.2026 -> 31.12.2026 korunmalı
        repo.save_jobs(
            [
                RawJobListing(
                    title="Yazılım Stajyeri",
                    company_name="Epsilon A.Ş.",
                    job_url="https://www.youthall.com/tr/job/eps-1",
                    application_deadline="31.12.2026",
                    source_platform="Youthall",
                )
            ]
        )
        repo.save_jobs(
            [
                RawJobListing(
                    title="Yazılım Stajyeri",
                    company_name="Epsilon",
                    job_url="https://toptalent.co/eps-yazilim",
                    application_deadline="15.12.2026",
                    source_platform="Toptalent",
                )
            ]
        )
        rec1 = repo.get_jobs()[0]
        self.assertEqual(rec1.application_deadline, "31.12.2026")
        self.assertEqual(rec1.deadline_date, date(2026, 12, 31))

        # Yön 2: Mevcut 15.12.2026, yeni gelen 31.12.2026 -> 31.12.2026'ya yükseltilmeli
        repo.save_jobs(
            [
                RawJobListing(
                    title="Ürün Yönetimi Stajyeri",
                    company_name="Sigma A.Ş.",
                    job_url="https://www.youthall.com/tr/job/sig-1",
                    application_deadline="15.12.2026",
                    source_platform="Youthall",
                )
            ]
        )
        repo.save_jobs(
            [
                RawJobListing(
                    title="Ürün Yönetimi Stajyeri",
                    company_name="Sigma",
                    job_url="https://toptalent.co/sig-urun",
                    application_deadline="31.12.2026",
                    source_platform="Toptalent",
                )
            ]
        )
        recs, _ = repo.search_jobs(search="Sigma")
        self.assertEqual(recs[0].application_deadline, "31.12.2026")
        self.assertEqual(recs[0].deadline_date, date(2026, 12, 31))

        engine.dispose()

    def test_unparseable_deadline_does_not_overwrite_or_desync_valid_deadline(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        repo = JobRepository(sessionmaker(bind=engine, autoflush=False, autocommit=False))

        url_y = "https://www.youthall.com/tr/job/theta-1"
        repo.save_jobs(
            [
                RawJobListing(
                    title="Finans Stajyeri",
                    company_name="Theta Finans",
                    job_url=url_y,
                    application_deadline="20.12.2026",
                    source_platform="Youthall",
                )
            ]
        )

        # Aynı URL yeniden tarandığında çözümlenemeyen tarih gelirse mevcut geçerli tarih bozulmamalı
        repo.save_jobs(
            [
                RawJobListing(
                    title="Finans Stajyeri",
                    company_name="Theta Finans",
                    job_url=url_y,
                    application_deadline="Sürekli Açık",
                    source_platform="Youthall",
                )
            ]
        )
        rec = repo.get_jobs()[0]
        self.assertEqual(rec.application_deadline, "20.12.2026")
        self.assertEqual(rec.deadline_date, date(2026, 12, 20))

        # Çapraz platform birleştirmede de çözümlenemeyen tarih geçerli tarihi ezmemeli
        repo.save_jobs(
            [
                RawJobListing(
                    title="Finans Stajyeri",
                    company_name="Theta Finans A.Ş.",
                    job_url="https://toptalent.co/theta-finans",
                    application_deadline="Yakında Kapanır",
                    source_platform="Toptalent",
                )
            ]
        )
        rec = repo.get_jobs()[0]
        self.assertEqual(rec.application_deadline, "20.12.2026")
        self.assertEqual(rec.deadline_date, date(2026, 12, 20))

        engine.dispose()

    def test_mark_missing_as_inactive_cross_platform_symmetry(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        repo = JobRepository(sf)

        y_url = "https://www.youthall.com/tr/job/cross-1"
        t_url = "https://toptalent.co/cross-1"

        # 1. Birincil (Youthall) + alternatif (Toptalent) kaydı oluştur
        repo.save_jobs(
            [
                RawJobListing(
                    title="Bulut Stajyeri",
                    company_name="CloudTech",
                    job_url=y_url,
                    application_deadline="31.12.2026",
                    source_platform="Youthall",
                ),
                RawJobListing(
                    title="Bulut Stajyeri",
                    company_name="CloudTech A.Ş.",
                    job_url=t_url,
                    application_deadline="31.12.2026",
                    source_platform="Toptalent",
                ),
            ]
        )
        # Ek aktif Youthall ilanı ekle ki active_urls boş olmasın
        other_y = "https://www.youthall.com/tr/job/other-y"
        repo.save_jobs(
            [
                RawJobListing(
                    title="Diğer İlan",
                    company_name="OtherCo",
                    job_url=other_y,
                    application_deadline="31.12.2026",
                    source_platform="Youthall",
                )
            ]
        )

        # A) Alternatif kaynak (Toptalent) yayından kalktı, birincil (Youthall) aktif ->
        #    alternate_urls temizlenmeli, birincil aktif kalmalı, deactivated=0
        deact_alt = repo.mark_missing_as_inactive(
            "Toptalent", ["https://toptalent.co/unrelated-active"]
        )
        self.assertEqual(deact_alt, 0)
        rec = repo.search_jobs(search="CloudTech")[0][0]
        self.assertTrue(rec.is_active)
        self.assertEqual(rec.source_platform, "Youthall")
        self.assertIsNone(rec.alternate_urls)

        # Tekrar Toptalent + 3. bir kaynak alternatifi ekle ve birincil Youthall'u kaldır ->
        # ilk alternatif birincile terfi etmeli, is_active=True, deactivated=0
        repo.save_jobs(
            [
                RawJobListing(
                    title="Bulut Stajyeri",
                    company_name="CloudTech A.Ş.",
                    job_url=t_url,
                    application_deadline="31.12.2026",
                    source_platform="Toptalent",
                )
            ]
        )
        deact_primary = repo.mark_missing_as_inactive("Youthall", [other_y])
        self.assertEqual(deact_primary, 0)
        promoted = repo.search_jobs(search="CloudTech")[0][0]
        self.assertTrue(promoted.is_active)
        self.assertEqual(promoted.source_platform, "Toptalent")
        self.assertEqual(promoted.job_url, t_url)
        self.assertIsNone(promoted.alternate_urls)

        engine.dispose()

    def test_mark_missing_as_inactive_promotion_collision_safety(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        repo = JobRepository(sf)

        existing_t_url = "https://toptalent.co/collision-owned"
        safe_alt_url = "https://toptalent.co/safe-fallback"

        with sf() as session:
            # Ayrı bir satır Toptalent URL'sine birincil job_url olarak sahip
            session.add(
                JobRecord(
                    title="Mevcut Toptalent İlanı",
                    company_name="Owner Co",
                    job_url=existing_t_url,
                    source_platform="Toptalent",
                    is_active=True,
                    scraped_at=datetime.now(),
                )
            )
            # Çakışan alternatife sahip Youthall satırı (başka geçerli alternatifi yok)
            session.add(
                JobRecord(
                    title="Çakışan İlan",
                    company_name="Collide Co",
                    job_url="https://www.youthall.com/tr/job/collide-1",
                    alternate_urls=json.dumps([{"platform": "Toptalent", "url": existing_t_url}]),
                    source_platform="Youthall",
                    is_active=True,
                    scraped_at=datetime.now(),
                )
            )
            # İlk alternatifi çakışan, ikinci alternatifi güvenli Youthall satırı
            session.add(
                JobRecord(
                    title="İkinci Alternatifli İlan",
                    company_name="MultiAlt Co",
                    job_url="https://www.youthall.com/tr/job/collide-2",
                    alternate_urls=json.dumps(
                        [
                            {"platform": "Toptalent", "url": existing_t_url},
                            {"platform": "Toptalent", "url": safe_alt_url},
                        ]
                    ),
                    source_platform="Youthall",
                    is_active=True,
                    scraped_at=datetime.now(),
                )
            )
            # Aktif kalan Youthall referans ilanı
            session.add(
                JobRecord(
                    title="Aktif Kalan",
                    company_name="Keep Co",
                    job_url="https://www.youthall.com/tr/job/keep-1",
                    source_platform="Youthall",
                    is_active=True,
                    scraped_at=datetime.now(),
                )
            )
            session.commit()

        # IntegrityError fırlatmadan: collide-1 pasiflenmeli, collide-2 safe_alt_url'e terfi etmeli
        deactivated = repo.mark_missing_as_inactive(
            "Youthall", ["https://www.youthall.com/tr/job/keep-1"]
        )
        self.assertEqual(deactivated, 1)

        collide_rec = repo.search_jobs(search="Collide Co", active_only=False)[0][0]
        self.assertFalse(collide_rec.is_active)

        multi_rec = repo.search_jobs(search="MultiAlt Co", active_only=True)[0][0]
        self.assertTrue(multi_rec.is_active)
        self.assertEqual(multi_rec.source_platform, "Toptalent")
        self.assertEqual(multi_rec.job_url, safe_alt_url)

        engine.dispose()

    def test_mark_missing_as_inactive_safety_guard_counts_alternate_urls(self) -> None:
        engine = create_db_engine("sqlite:///:memory:")
        init_db(engine)
        repo = JobRepository(sessionmaker(bind=engine, autoflush=False, autocommit=False))

        # 5 birincil Toptalent ilanı + 6 Youthall birincil / Toptalent alternatifli ilan = 11 Toptalent görünümü
        batch = []
        for i in range(1, 6):
            batch.append(
                RawJobListing(
                    title=f"Toptalent İlanı {i}",
                    company_name=f"TCompany {i}",
                    job_url=f"https://toptalent.co/t-{i}",
                    application_deadline="31.12.2026",
                    source_platform="Toptalent",
                )
            )
        for i in range(1, 7):
            batch.append(
                RawJobListing(
                    title=f"Ortak İlan {i}",
                    company_name=f"SharedCo {i}",
                    job_url=f"https://www.youthall.com/tr/job/shared-{i}",
                    application_deadline="31.12.2026",
                    source_platform="Youthall",
                )
            )
            batch.append(
                RawJobListing(
                    title=f"Ortak İlan {i}",
                    company_name=f"SharedCo {i} A.Ş.",
                    job_url=f"https://toptalent.co/shared-{i}",
                    application_deadline="31.12.2026",
                    source_platform="Toptalent",
                )
            )
        repo.save_jobs(batch)

        # Toptalent sadece 3 URL döndürdüyse (8/11 = %73 kayıp > %50) güvenlik koruması tetiklenmeli (None)
        res = repo.mark_missing_as_inactive(
            "Toptalent",
            ["https://toptalent.co/t-1", "https://toptalent.co/t-2", "https://toptalent.co/shared-1"],
        )
        self.assertIsNone(res)
        # Ne birincil satırlar pasiflenmeli ne de alternate_urls temizlenmeli
        self.assertEqual(repo.count_jobs(active_only=True), 11)
        shared_records, _ = repo.search_jobs(source_platform="Toptalent")
        self.assertEqual(len(shared_records), 11)

        engine.dispose()


class TestSortingAndFilterOptions(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_db_engine("sqlite:///:memory:")
        init_db(self.engine)
        self.repo = JobRepository(sessionmaker(bind=self.engine, autoflush=False, autocommit=False))

        future_near = (date.today() + timedelta(days=5)).strftime("%d.%m.%Y")
        future_far = (date.today() + timedelta(days=20)).strftime("%d.%m.%Y")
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
                    application_deadline=future_far,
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
                    application_deadline=future_near,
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
