from typing import Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, field_validator

from src.db.repository import JobRepository


class PushSubscribeRequest(BaseModel):
    """Mobil uygulamanın push bildirim aboneliği oluşturma/güncelleme isteği."""

    token: str = Field(..., min_length=8, max_length=255, description="Expo push token")
    enabled: bool = True
    department: Optional[str] = Field(None, max_length=150)
    city: Optional[str] = Field(None, max_length=150)
    include_nationwide: bool = True
    work_model: Optional[str] = Field(None, max_length=100)
    job_type: Optional[str] = Field(None, max_length=100)
    platform: Optional[str] = Field(None, max_length=100)

    @field_validator("token")
    @classmethod
    def _validate_token(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 8:
            raise ValueError("Token en az 8 karakter olmalıdır.")
        return cleaned


class PushSubscriptionResponse(BaseModel):
    """Push aboneliği kayıt/güncelleme yanıtı."""

    ok: bool = True
    token: str
    enabled: bool
    department: Optional[str] = None
    city: Optional[str] = None
    include_nationwide: bool = True
    work_model: Optional[str] = None
    job_type: Optional[str] = None
    platform: Optional[str] = None


class PushStatusResponse(BaseModel):
    """Token için mevcut push bildirim abonelik durumu yanıtı."""

    subscribed: bool
    token: str
    enabled: bool = False
    department: Optional[str] = None
    city: Optional[str] = None
    include_nationwide: bool = True
    work_model: Optional[str] = None
    job_type: Optional[str] = None
    platform: Optional[str] = None


class PushDeleteResponse(BaseModel):
    """Push aboneliği silme yanıtı."""

    ok: bool = True
    deleted: bool


def create_notifications_router(repo: JobRepository) -> APIRouter:
    """Push bildirim abonelik yönetimi için FastAPI yönlendiricisini oluşturur."""
    router = APIRouter(tags=["Bildirimler"])

    @router.post("/notifications/subscribe", response_model=PushSubscriptionResponse)
    def subscribe_notifications(payload: PushSubscribeRequest) -> PushSubscriptionResponse:
        """Cihazın push token'ını ve aktif filtre tercihlerini kaydeder veya günceller."""
        rec = repo.upsert_push_subscription(
            token=payload.token,
            enabled=payload.enabled,
            department=payload.department,
            city=payload.city,
            include_nationwide=payload.include_nationwide,
            work_model=payload.work_model,
            job_type=payload.job_type,
            platform=payload.platform,
        )
        return PushSubscriptionResponse(
            ok=True,
            token=rec.expo_push_token,
            enabled=rec.enabled,
            department=rec.department,
            city=rec.city,
            include_nationwide=rec.include_nationwide,
            work_model=rec.work_model,
            job_type=rec.job_type,
            platform=rec.platform,
        )

    @router.get("/notifications/status", response_model=PushStatusResponse)
    def get_notification_status(
        token: str = Query(..., min_length=8, description="Sorgulanacak Expo push token"),
    ) -> PushStatusResponse:
        """Verilen push token için kayıtlı abonelik durumunu ve filtreleri döndürür."""
        clean_token = token.strip()
        rec = repo.get_push_subscription(clean_token)
        if rec is None:
            return PushStatusResponse(
                subscribed=False,
                token=clean_token,
                enabled=False,
            )
        return PushStatusResponse(
            subscribed=True,
            token=rec.expo_push_token,
            enabled=rec.enabled,
            department=rec.department,
            city=rec.city,
            include_nationwide=rec.include_nationwide,
            work_model=rec.work_model,
            job_type=rec.job_type,
            platform=rec.platform,
        )

    @router.delete("/notifications/subscribe", response_model=PushDeleteResponse)
    def unsubscribe_notifications(
        token: str = Query(..., min_length=8, description="Silinecek Expo push token"),
    ) -> PushDeleteResponse:
        """Verilen push token aboneliğini veritabanından kaldırır."""
        deleted = repo.delete_push_subscription(token.strip())
        return PushDeleteResponse(ok=True, deleted=deleted)

    return router
