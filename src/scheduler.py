import random
import time
from datetime import datetime, timedelta
from typing import Optional, Set, Tuple

from loguru import logger

from src.db import JobRepository, init_db
from src.pipeline import JobPipeline
from src.scrapers.youthall_scraper import YouthallScraper

FULL_SYNC_STATE_KEY = "youthall_last_full_sync"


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
        retention_days: int = 30,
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
        inserted, updated = self.repo.save_jobs(clean_jobs)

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
        purged = self.repo.purge_old_expired_jobs(days=self.retention_days)

        logger.success(
            f"[Nöbetçi] Tam tarama turu bitti: {inserted} yeni, {updated} güncel, "
            f"{deactivated_missing + deactivated_expired} pasif, {purged} eski ilan silindi."
        )
        return inserted, updated, deactivated_missing + deactivated_expired, purged

    def run_forever(self) -> None:
        """Nöbetçiyi sürekli çalıştırır. Durdurmak için Ctrl+C yeterlidir."""
        init_db()
        self._last_full_sync = self.repo.get_sync_timestamp(FULL_SYNC_STATE_KEY)

        logger.info(
            f"[Nöbetçi] Başlatıldı! Gündüz ({self.day_start_hour:02d}:00-{self.day_end_hour:02d}:00): "
            f"{self.day_interval_minutes} dk | Gece: {self.night_interval_minutes} dk | "
            f"Eski ilan saklama: {self.retention_days} gün. (Durdurmak için Ctrl+C)"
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
