from abc import ABC, abstractmethod
from typing import List, Optional

import httpx
from loguru import logger

from src.config import settings
from src.models.job import RawJobListing


class BaseScraper(ABC):
    """
    Tüm site botlarının (Youthall, Microfon, Toptalent, Kariyer.net vb.)
    miras alacağı temel soyut sınıf.

    Tek bir httpx.Client örneğini (bağlantı havuzlaması / keep-alive) yeniden
    kullanarak her sayfa isteğinde baştan TCP/TLS bağlantısı açma maliyetini ortadan kaldırır.
    """

    def __init__(self, platform_name: str, base_url: str):
        self.platform_name = platform_name
        self.base_url = base_url
        self.headers = {
            "User-Agent": settings.USER_AGENT,
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        self._client: Optional[httpx.Client] = None

    def _get_client(self) -> httpx.Client:
        """Paylaşılan HTTP istemcisini döndürür; kapalıysa veya yoksa yenisini açar."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.Client(
                headers=self.headers,
                timeout=settings.REQUEST_TIMEOUT,
                follow_redirects=True,
            )
        return self._client

    def close(self) -> None:
        """Açık olan HTTP bağlantı havuzunu güvenle kapatır."""
        if self._client is not None and not self._client.is_closed:
            self._client.close()

    def __enter__(self) -> "BaseScraper":
        self._get_client()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def fetch_page(self, url: str) -> Optional[str]:
        """
        Verilen internet adresine (URL) bağlanır ve sayfanın HTML kaynak kodunu indirir.
        Hata olursa programı çökertmez, log kaydı düşer ve None döner.
        """
        logger.info(f"[{self.platform_name}] Sayfaya bağlanılıyor: {url}")
        try:
            client = self._get_client()
            response = client.get(url)
            response.raise_for_status()
            logger.success(
                f"[{self.platform_name}] Sayfa başarıyla indirildi ({response.status_code})"
            )
            return response.text
        except httpx.HTTPStatusError as e:
            logger.error(f"[{self.platform_name}] HTTP Hatası ({e.response.status_code}): {url}")
        except httpx.RequestError as e:
            logger.error(f"[{self.platform_name}] Bağlantı Hatası: {url} -> {e}")
        except Exception as e:
            logger.error(f"[{self.platform_name}] Beklenmeyen Hata: {e}")

        return None

    @abstractmethod
    def scrape(self) -> List[RawJobListing]:
        """
        ZORUNLU METOD: Her site botu (Youthall, Microfon vb.) kendi sayfasını
        nasıl ayıklayacağını bu metodun içinde yazmak ZORUNDADIR.
        """
        pass
