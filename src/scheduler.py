import random
import time
from datetime import datetime, timedelta
from typing import Dict, Optional, Sequence, Set, Tuple

from loguru import logger

from src.db import JobRepository, init_db
from src.notifications import notify_subscribers_for_new_jobs
from src.pipeline import JobPipeline
from src.scrapers.baykar_scraper import BaykarScraper
from src.scrapers.coderspace_scraper import CoderspaceScraper
from src.scrapers.eleman_scraper import ElemanScraper
from src.scrapers.isinolsun_scraper import IsinOlsunScraper
from src.scrapers.kariyer_scraper import KariyerScraper
from src.scrapers.koc_scraper import KocKariyerimScraper
from src.scrapers.linkedin_scraper import LinkedInScraper
from src.scrapers.microfon_scraper import MicrofonScraper
from src.scrapers.techcareer_scraper import TechcareerScraper
from src.scrapers.thy_scraper import ThyScraper
from src.scrapers.toptalent_scraper import ToptalentScraper
from src.scrapers.youthall_scraper import YouthallScraper

FULL_SYNC_STATE_KEY = "youthall_last_full_sync"
SUPPORTED_PLATFORMS: Tuple[str, ...] = (
    "Youthall",
    "Toptalent",
    "Kariyer.net",
    "Eleman.net",
    "LinkedIn",
    "Microfon",
    "Techcareer.net",
    "İşin Olsun",
    "Coderspace",
    "Baykar Kariyer",
    "THY Kariyer",
    "Koç Kariyerim",
)


def sync_state_key_for_platform(platform: str) -> str:
    """Platform adına karşılık gelen veritabanı sync_state anahtarını döndürür."""
    slug = platform.strip().lower().replace(".", "_").replace(" ", "_")
    return f"{slug}_last_full_sync"


class YouthallWatcher:
    """
    Akıllı Tempo Nöbetçi:
    - Gündüz (08:00–20:00) varsayılan 5 dakikada bir sadece 1. sayfaya hızlıca bakar;
      kayıtlı aktif ilanların detayına tekrar girmez, yalnızca yepyeni ilanları çeker.
    - Gece (20:00–08:00) varsayılan 30 dakikada bir kontrol eder.
    - Her bekleme süresine 10–30 saniye rastgele oynama (jitter) ekler.
    - Son tam tarama zamanını veritabanında saklar; 24 saati geçtiyse (veya hiç
      yapılmadıysa) tam tarama yapar. Hata olursa 1 saat bekleyip tekrar dener.
    - Pipeline tarafından mükerrer diye elenen linkleri hafızada tutup her 5 dakikada
      tekrar detay sayfasını indirmez.
    """

    def __init__(
        self,
        day_interval_minutes: int = 5,
        night_interval_minutes: int = 30,
        day_start_hour: int = 8,
        day_end_hour: int = 20,
        jitter_min_seconds: int = 10,
        jitter_max_seconds: int = 30,
        full_sync_interval_hours: int = 24,
        full_sync_retry_minutes: int = 60,
        retention_days: Optional[int] = None,
        repository: Optional[JobRepository] = None,
    ):
        self.day_interval_minutes = day_interval_minutes
        self.night_interval_minutes = night_interval_minutes
        self.day_start_hour = day_start_hour
        self.day_end_hour = day_end_hour
        self.jitter_min_seconds = jitter_min_seconds
        self.jitter_max_seconds = jitter_max_seconds
        self.full_sync_interval_hours = full_sync_interval_hours
        self.full_sync_retry_minutes = full_sync_retry_minutes
        self.retention_days = retention_days
        self.repo = repository or JobRepository()
        self.pipeline = JobPipeline()
        self._last_full_sync: Optional[datetime] = None
        self._full_sync_retry_after: Optional[datetime] = None
        self._skipped_pipeline_urls: Set[str] = set()

    def is_daytime(self, now: Optional[datetime] = None) -> bool:
        """Gündüz/mesai saatleri içinde miyiz kontrol eder."""
        current = now or datetime.now()
        return self.day_start_hour <= current.hour < self.day_end_hour

    def next_sleep_seconds(self, now: Optional[datetime] = None) -> Tuple[float, str]:
        """Bir sonraki kontrole kadar beklenecek süreyi (saniye) ve tempo etiketini döndürür."""
        if self.is_daytime(now):
            base_minutes = self.day_interval_minutes
            mode = "Gündüz temposu"
        else:
            base_minutes = self.night_interval_minutes
            mode = "Gece temposu"

        jitter = random.uniform(self.jitter_min_seconds, self.jitter_max_seconds)
        return (base_minutes * 60) + jitter, mode

    def needs_full_sync(self, now: Optional[datetime] = None) -> bool:
        """Günlük tam kontrol + temizlik zamanı geldi mi kontrol eder."""
        current = now or datetime.now()
        if self._full_sync_retry_after is not None and current < self._full_sync_retry_after:
            return False

        if self._last_full_sync is None:
            self._last_full_sync = self.repo.get_sync_timestamp(FULL_SYNC_STATE_KEY)

        if self._last_full_sync is None:
            return True

        return (current - self._last_full_sync) >= timedelta(hours=self.full_sync_interval_hours)

    def run_quick_check(self) -> int:
        """
        Sadece 1. sayfaya bakar; veritabanında aktif olmayan yepyeni ilanları bulup
        detaylarıyla birlikte anında veritabanına ekler.
        """
        known_active_urls = self.repo.get_known_urls(
            source_platform="Youthall", active_only=True
        )
        skip_urls = known_active_urls | self._skipped_pipeline_urls

        scraper = YouthallScraper(
            category_path="/tr/is-ilanlari/",
            max_pages=1,
            fetch_details=True,
            known_urls=skip_urls,
        )
        raw_new_jobs = scraper.scrape()

        inserted = 0
        if raw_new_jobs:
            raw_urls = {str(j.job_url) for j in raw_new_jobs}
            clean_jobs = self.pipeline.process(raw_new_jobs)
            kept_urls = {str(j.job_url) for j in clean_jobs}

            # Pipeline'ın mükerrer diye elediği URL'leri hatırla ki 5 dakikada bir tekrar çekilmesin
            dropped_urls = raw_urls - kept_urls
            if dropped_urls:
                self._skipped_pipeline_urls.update(dropped_urls)

            inserted, updated = self.repo.save_jobs(clean_jobs)
            if inserted or updated:
                logger.success(
                    f"[Nöbetçi] Hızlı kontrolde {inserted} YENİ ilan eklendi, {updated} ilan güncellendi!"
                )
        else:
            logger.info("[Nöbetçi] Yeni ilan yok, her şey güncel.")

        self.repo.refresh_expired_jobs()
        if self.retention_days is not None and self.retention_days > 0:
            self.repo.purge_old_expired_jobs(days=self.retention_days)
        return inserted

    def run_full_sync(self) -> Tuple[int, int, int, int]:
        """
        Tüm sayfaları tarar; yalnızca tarama HİÇBİR SAYFA HATASI OLMADAN bittiyse
        siteden kalkan ilanları pasif yapar. Hata olursa 1 saat sonra tekrar dener.
        """
        logger.info("[Nöbetçi] Günlük tam tarama ve temizlik başlatılıyor...")
        scraper = YouthallScraper(
            category_path="/tr/is-ilanlari/",
            max_pages=None,
            fetch_details=True,
        )
        raw_jobs = scraper.scrape()
        clean_jobs = self.pipeline.process(raw_jobs)
        inserted, updated, new_records = self.repo.save_jobs_with_inserted(clean_jobs)
        if new_records:
            notify_subscribers_for_new_jobs(self.repo, new_records)

        deactivated_missing = 0
        if scraper.last_scrape_completed and clean_jobs:
            deactivated_result = self.repo.mark_missing_as_inactive(
                "Youthall", [str(j.job_url) for j in clean_jobs]
            )
            if deactivated_result is None:
                # Güvenlik koruması tetiklendi -> tarama şüpheli/kısmi sayılır,
                # 24 saat beklenmez ve 1 saat sonra yeniden denenir.
                retry_at = datetime.now() + timedelta(minutes=self.full_sync_retry_minutes)
                self._full_sync_retry_after = retry_at
                logger.warning(
                    "[Nöbetçi] Toplu pasifleme güvenlik koruması tetiklendiği için tam tarama "
                    f"başarılı sayılmadı. {retry_at.strftime('%H:%M')} sonrası tekrar denenecek."
                )
            else:
                deactivated_missing = deactivated_result
                now = datetime.now()
                self._last_full_sync = now
                self._full_sync_retry_after = None
                self._skipped_pipeline_urls.clear()
                self.repo.set_sync_timestamp(FULL_SYNC_STATE_KEY, now)
        else:
            retry_at = datetime.now() + timedelta(minutes=self.full_sync_retry_minutes)
            self._full_sync_retry_after = retry_at
            logger.warning(
                "[Nöbetçi] Tam tarama yarım kaldığı için 'siteden kalktı' pasiflemesi atlandı. "
                f"Tam tarama {retry_at.strftime('%H:%M')} sonrası tekrar denenecek."
            )

        deactivated_expired = self.repo.refresh_expired_jobs()
        purged = (
            self.repo.purge_old_expired_jobs(days=self.retention_days)
            if self.retention_days is not None and self.retention_days > 0
            else 0
        )

        logger.success(
            f"[Nöbetçi] Tam tarama turu bitti: {inserted} yeni, {updated} güncel, "
            f"{deactivated_missing + deactivated_expired} pasif, {purged} eski ilan silindi."
        )
        return inserted, updated, deactivated_missing + deactivated_expired, purged

    def run_forever(self) -> None:
        """Nöbetçiyi sürekli çalıştırır. Durdurmak için Ctrl+C yeterlidir."""
        init_db()
        self._last_full_sync = self.repo.get_sync_timestamp(FULL_SYNC_STATE_KEY)

        retention_label = (
            f"{self.retention_days} gün"
            if self.retention_days is not None and self.retention_days > 0
            else "kalıcı"
        )
        logger.info(
            f"[Nöbetçi] Başlatıldı! Gündüz ({self.day_start_hour:02d}:00-{self.day_end_hour:02d}:00): "
            f"{self.day_interval_minutes} dk | Gece: {self.night_interval_minutes} dk | "
            f"Arşiv: {retention_label}. (Durdurmak için Ctrl+C)"
        )

        try:
            while True:
                try:
                    if self.needs_full_sync():
                        self.run_full_sync()
                    else:
                        self.run_quick_check()
                except Exception as e:
                    self._full_sync_retry_after = datetime.now() + timedelta(
                        minutes=self.full_sync_retry_minutes
                    )
                    logger.error(
                        f"[Nöbetçi] Tarama sırasında geçici hata (sonraki turda tekrar denenecek): {e}"
                    )

                sleep_seconds, mode = self.next_sleep_seconds()
                next_run = datetime.now() + timedelta(seconds=sleep_seconds)
                logger.info(
                    f"[Nöbetçi] {mode} — Sonraki kontrol: {next_run.strftime('%H:%M:%S')} "
                    f"(~{sleep_seconds / 60:.1f} dk sonra)"
                )
                time.sleep(sleep_seconds)
        except KeyboardInterrupt:
            logger.info("[Nöbetçi] Kullanıcı tarafından güvenle durduruldu.")


class StajRadarWatcher:
    """
    Çoklu Platform Akıllı Tempo Nöbetçi (Youthall + Toptalent + Kariyer.net):
    - Her platformun tam tarama zamanını (youthall_last_full_sync, toptalent_last_full_sync,
      kariyer_net_last_full_sync) veritabanında ayrı ayrı tutar ve sitelerin birbirinin
      ilanlarını pasif etmesini engeller.
    - Gündüz (08:00–20:00) 5 dk, gece 30 dk aralıkla 1. sayfaya hızlı kontrol yapar;
      24 saatte bir (veya ilk açılışta) tam senkronizasyon çalıştırır.
    """

    def __init__(
        self,
        day_interval_minutes: int = 5,
        night_interval_minutes: int = 30,
        day_start_hour: int = 8,
        day_end_hour: int = 20,
        jitter_min_seconds: int = 10,
        jitter_max_seconds: int = 30,
        full_sync_interval_hours: int = 24,
        full_sync_retry_minutes: int = 60,
        retention_days: Optional[int] = None,
        repository: Optional[JobRepository] = None,
        platforms: Optional[Sequence[str]] = None,
    ):
        self.day_interval_minutes = day_interval_minutes
        self.night_interval_minutes = night_interval_minutes
        self.day_start_hour = day_start_hour
        self.day_end_hour = day_end_hour
        self.jitter_min_seconds = jitter_min_seconds
        self.jitter_max_seconds = jitter_max_seconds
        self.full_sync_interval_hours = full_sync_interval_hours
        self.full_sync_retry_minutes = full_sync_retry_minutes
        self.retention_days = retention_days
        self.repo = repository or JobRepository()
        self.pipeline = JobPipeline()
        self.platforms: Tuple[str, ...] = tuple(platforms) if platforms else SUPPORTED_PLATFORMS

        self._last_full_sync: Dict[str, Optional[datetime]] = {p: None for p in self.platforms}
        self._full_sync_retry_after: Dict[str, Optional[datetime]] = {p: None for p in self.platforms}
        self._skipped_pipeline_urls: Dict[str, Set[str]] = {p: set() for p in self.platforms}

    def is_daytime(self, now: Optional[datetime] = None) -> bool:
        """Gündüz/mesai saatleri içinde miyiz kontrol eder."""
        current = now or datetime.now()
        return self.day_start_hour <= current.hour < self.day_end_hour

    def next_sleep_seconds(self, now: Optional[datetime] = None) -> Tuple[float, str]:
        """Bir sonraki kontrole kadar beklenecek süreyi (saniye) ve tempo etiketini döndürür."""
        if self.is_daytime(now):
            base_minutes = self.day_interval_minutes
            mode = "Gündüz temposu"
        else:
            base_minutes = self.night_interval_minutes
            mode = "Gece temposu"

        jitter = random.uniform(self.jitter_min_seconds, self.jitter_max_seconds)
        return (base_minutes * 60) + jitter, mode

    def _build_scraper(
        self,
        platform: str,
        max_pages: Optional[int],
        known_urls: Optional[Set[str]] = None,
    ):
        """Platform adına göre uygun scraper örneğini üretir."""
        key = platform.strip().lower()
        if key == "youthall":
            return YouthallScraper(
                category_path="/tr/is-ilanlari/",
                max_pages=max_pages,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key == "toptalent":
            return ToptalentScraper(
                only_internships=False,
                max_pages=max_pages,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key in ("kariyer.net", "kariyer"):
            return KariyerScraper(
                category_path="/is-ilanlari/stajyer",
                max_pages=max_pages if max_pages is not None else 5,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key in ("eleman.net", "eleman"):
            return ElemanScraper(
                max_pages=max_pages if max_pages is not None else 5,
                only_internships=False,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key == "linkedin":
            return LinkedInScraper(
                max_pages=max_pages if max_pages is not None else 2,
                only_internships=False,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key == "microfon":
            return MicrofonScraper(
                max_pages=max_pages if max_pages is not None else 2,
                only_internships=False,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key in ("techcareer.net", "techcareer"):
            return TechcareerScraper(
                max_pages=max_pages if max_pages is not None else 7,
                only_internships=False,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key in ("işin olsun", "isin olsun", "isinolsun"):
            return IsinOlsunScraper(
                max_pages=max_pages if max_pages is not None else 3,
                only_internships=False,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key == "coderspace":
            return CoderspaceScraper(
                max_pages=max_pages if max_pages is not None else 2,
                only_internships=False,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key in ("baykar kariyer", "baykar"):
            return BaykarScraper(
                max_pages=max_pages if max_pages is not None else 2,
                only_internships=False,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key in ("thy kariyer", "thy"):
            return ThyScraper(
                max_pages=max_pages if max_pages is not None else 1,
                only_internships=False,
                fetch_details=True,
                known_urls=known_urls,
            )
        if key in ("koç kariyerim", "koc kariyerim", "koc"):
            return KocKariyerimScraper(
                max_pages=max_pages if max_pages is not None else 2,
                only_internships=False,
                fetch_details=True,
                known_urls=known_urls,
            )
        raise ValueError(f"Desteklenmeyen platform: {platform}")

    def needs_full_sync(self, platform: str, now: Optional[datetime] = None) -> bool:
        """İlgili platform için günlük tam kontrol + temizlik zamanı geldi mi kontrol eder."""
        current = now or datetime.now()
        retry_after = self._full_sync_retry_after.get(platform)
        if retry_after is not None and current < retry_after:
            return False

        last_sync = self._last_full_sync.get(platform)
        if last_sync is None:
            last_sync = self.repo.get_sync_timestamp(sync_state_key_for_platform(platform))
            self._last_full_sync[platform] = last_sync

        if last_sync is None:
            return True

        return (current - last_sync) >= timedelta(hours=self.full_sync_interval_hours)

    def run_quick_check(self, platform: str) -> int:
        """İlgili platformun 1. sayfasına bakarak sadece yeni ilanları çeker."""
        known_active_urls = self.repo.get_known_urls(
            source_platform=platform, active_only=True
        )
        skipped_set = self._skipped_pipeline_urls.setdefault(platform, set())
        skip_urls = known_active_urls | skipped_set

        scraper = self._build_scraper(platform, max_pages=1, known_urls=skip_urls)
        raw_new_jobs = scraper.scrape()

        inserted = 0
        if raw_new_jobs:
            raw_urls = {str(j.job_url) for j in raw_new_jobs}
            clean_jobs = self.pipeline.process(raw_new_jobs)
            kept_urls = {str(j.job_url) for j in clean_jobs}

            dropped_urls = raw_urls - kept_urls
            if dropped_urls:
                skipped_set.update(dropped_urls)

            inserted, updated, new_records = self.repo.save_jobs_with_inserted(clean_jobs)
            if new_records:
                notify_subscribers_for_new_jobs(self.repo, new_records)
            if inserted or updated:
                logger.success(
                    f"[Nöbetçi:{platform}] Hızlı kontrolde {inserted} YENİ ilan eklendi, "
                    f"{updated} ilan güncellendi!"
                )
        else:
            logger.info(f"[Nöbetçi:{platform}] Yeni ilan yok, her şey güncel.")

        return inserted

    def run_full_sync(self, platform: str) -> Tuple[int, int, int]:
        """
        İlgili platformun tüm sayfalarını tarar; tarama eksiksiz bittiyse yalnızca o
        platformdan kalkmış ilanları pasife alır.
        Dönüş: (inserted, updated, deactivated_missing)
        """
        logger.info(f"[Nöbetçi:{platform}] Günlük tam tarama başlatılıyor...")
        scraper = self._build_scraper(platform, max_pages=None, known_urls=None)
        raw_jobs = scraper.scrape()
        clean_jobs = self.pipeline.process(raw_jobs)
        inserted, updated, new_records = self.repo.save_jobs_with_inserted(clean_jobs)
        if new_records:
            notify_subscribers_for_new_jobs(self.repo, new_records)

        deactivated_missing = 0
        if scraper.last_scrape_completed and clean_jobs:
            deactivated_result = self.repo.mark_missing_as_inactive(
                platform, [str(j.job_url) for j in clean_jobs]
            )
            if deactivated_result is None:
                retry_at = datetime.now() + timedelta(minutes=self.full_sync_retry_minutes)
                self._full_sync_retry_after[platform] = retry_at
                logger.warning(
                    f"[Nöbetçi:{platform}] Toplu pasifleme güvenlik koruması tetiklendi; "
                    f"{retry_at.strftime('%H:%M')} sonrası tekrar denenecek."
                )
            else:
                deactivated_missing = deactivated_result
                now = datetime.now()
                self._last_full_sync[platform] = now
                self._full_sync_retry_after[platform] = None
                self._skipped_pipeline_urls[platform] = set()
                self.repo.set_sync_timestamp(sync_state_key_for_platform(platform), now)
        else:
            retry_at = datetime.now() + timedelta(minutes=self.full_sync_retry_minutes)
            self._full_sync_retry_after[platform] = retry_at
            logger.warning(
                f"[Nöbetçi:{platform}] Tam tarama yarım kaldığı için 'siteden kalktı' "
                f"pasiflemesi atlandı. {retry_at.strftime('%H:%M')} sonrası tekrar denenecek."
            )

        logger.success(
            f"[Nöbetçi:{platform}] Tam tarama bitti: {inserted} yeni, "
            f"{updated} güncel, {deactivated_missing} siteden kalkan."
        )
        return inserted, updated, deactivated_missing

    def run_cycle(self) -> None:
        """Tüm tanımlı platformlar için bir kontrol turu yürütür ve kapanan ilanları temizler."""
        for platform in self.platforms:
            try:
                if self.needs_full_sync(platform):
                    self.run_full_sync(platform)
                else:
                    self.run_quick_check(platform)
            except Exception as e:
                self._full_sync_retry_after[platform] = datetime.now() + timedelta(
                    minutes=self.full_sync_retry_minutes
                )
                logger.error(
                    f"[Nöbetçi:{platform}] Tarama sırasında geçici hata (sonraki turda denenecek): {e}"
                )

        self.repo.refresh_expired_jobs()
        if self.retention_days is not None and self.retention_days > 0:
            self.repo.purge_old_expired_jobs(days=self.retention_days)

    def run_forever(self) -> None:
        """Çoklu platform nöbetçiyi sürekli çalıştırır. Durdurmak için Ctrl+C yeterlidir."""
        init_db()
        for platform in self.platforms:
            self._last_full_sync[platform] = self.repo.get_sync_timestamp(
                sync_state_key_for_platform(platform)
            )

        platform_list = ", ".join(self.platforms)
        retention_label = (
            f"{self.retention_days} gün"
            if self.retention_days is not None and self.retention_days > 0
            else "kalıcı"
        )
        logger.info(
            f"[Nöbetçi] Başlatıldı ({platform_list})! "
            f"Gündüz ({self.day_start_hour:02d}:00-{self.day_end_hour:02d}:00): "
            f"{self.day_interval_minutes} dk | Gece: {self.night_interval_minutes} dk | "
            f"Arşiv: {retention_label}. (Durdurmak için Ctrl+C)"
        )

        try:
            while True:
                self.run_cycle()
                sleep_seconds, mode = self.next_sleep_seconds()
                next_run = datetime.now() + timedelta(seconds=sleep_seconds)
                logger.info(
                    f"[Nöbetçi] {mode} — Sonraki kontrol: {next_run.strftime('%H:%M:%S')} "
                    f"(~{sleep_seconds / 60:.1f} dk sonra)"
                )
                time.sleep(sleep_seconds)
        except KeyboardInterrupt:
            logger.info("[Nöbetçi] Kullanıcı tarafından güvenle durduruldu.")
