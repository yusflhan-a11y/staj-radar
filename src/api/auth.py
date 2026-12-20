from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from src.auth import (
    generate_session_token,
    hash_password,
    hash_session_token,
    is_valid_email,
    normalize_email,
    validate_password,
    verify_password,
)
from src.db.models import UserRecord
from src.db.repository import JobRepository

_INVALID_SESSION_DETAIL = "Oturum geçersiz veya süresi dolmuş."


class RegisterRequest(BaseModel):
    """Yeni kullanıcı kayıt isteği."""

    email: str
    password: str
    display_name: Optional[str] = Field(None, max_length=120)


class LoginRequest(BaseModel):
    """E-posta ve şifre ile giriş isteği."""

    email: str
    password: str


class AuthUserResponse(BaseModel):
    """İstemciye döndürülen güvenli kullanıcı bilgisi."""

    id: int
    email: str
    display_name: Optional[str] = None
    created_at: str


class AuthResponse(BaseModel):
    """Kayıt ve giriş yanıtı."""

    token: str
    user: AuthUserResponse


class LogoutResponse(BaseModel):
    """Çıkış yanıtı."""

    ok: bool = True


class UserSyncPayload(BaseModel):
    """Cihazlar arası senkronize edilen kullanıcı veri paketi."""

    saved: Dict[str, Any] = Field(default_factory=dict)
    applied: Dict[str, Any] = Field(default_factory=dict)
    notes: Dict[str, str] = Field(default_factory=dict)
    hidden: Dict[str, bool] = Field(default_factory=dict)
    filters: Dict[str, Any] = Field(default_factory=dict)


class UserSyncResponse(UserSyncPayload):
    """Sunucudan dönen senkronizasyon durumu yanıtı."""

    updated_at: Optional[str] = None


def _to_user_response(user: UserRecord) -> AuthUserResponse:
    return AuthUserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        created_at=user.created_at.isoformat(),
    )


def _extract_bearer_token(authorization: Optional[str]) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=_INVALID_SESSION_DETAIL,
        )
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=_INVALID_SESSION_DETAIL,
        )
    return parts[1].strip()


def create_auth_router(repo: JobRepository) -> APIRouter:
    """Hesap yönetimi ve cihazlar arası senkronizasyon için FastAPI yönlendiricisi."""
    router = APIRouter(tags=["Hesap"])

    def require_session(
        authorization: Optional[str] = Header(None, alias="Authorization"),
    ) -> Tuple[UserRecord, str]:
        raw_token = _extract_bearer_token(authorization)
        token_hash = hash_session_token(raw_token)
        user = repo.get_user_by_session_token_hash(token_hash)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=_INVALID_SESSION_DETAIL,
            )
        return user, token_hash

    @router.post(
        "/auth/register",
        response_model=AuthResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def register(payload: RegisterRequest) -> AuthResponse:
        """Yeni bir e-posta + şifre hesabı oluşturur ve oturum token'ı döndürür."""
        email = normalize_email(payload.email)
        if not is_valid_email(email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Geçerli bir e-posta adresi girin.",
            )

        pw_error = validate_password(payload.password)
        if pw_error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=pw_error,
            )

        user = repo.create_user(
            email=email,
            password_hash=hash_password(payload.password),
            display_name=payload.display_name,
        )
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Bu e-posta adresiyle zaten bir hesap var.",
            )

        raw_token, token_hash = generate_session_token()
        repo.create_session(user_id=user.id, token_hash=token_hash)
        return AuthResponse(token=raw_token, user=_to_user_response(user))

    @router.post("/auth/login", response_model=AuthResponse)
    def login(payload: LoginRequest) -> AuthResponse:
        """E-posta ve şifreyi doğrulayarak yeni bir oturum token'ı oluşturur."""
        email = normalize_email(payload.email)
        user = repo.get_user_by_email(email)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="E-posta veya şifre hatalı.",
            )

        raw_token, token_hash = generate_session_token()
        repo.create_session(user_id=user.id, token_hash=token_hash)
        return AuthResponse(token=raw_token, user=_to_user_response(user))

    @router.get("/auth/me", response_model=AuthUserResponse)
    def get_me(
        session_info: Tuple[UserRecord, str] = Depends(require_session),
    ) -> AuthUserResponse:
        """Aktif oturumun sahibi olan kullanıcı bilgisini döndürür."""
        user, _token_hash = session_info
        return _to_user_response(user)

    @router.post("/auth/logout", response_model=LogoutResponse)
    def logout(
        session_info: Tuple[UserRecord, str] = Depends(require_session),
    ) -> LogoutResponse:
        """Aktif oturum token'ını sunucudan kaldırır."""
        _user, token_hash = session_info
        repo.delete_session(token_hash)
        return LogoutResponse(ok=True)

    @router.get("/auth/sync", response_model=UserSyncResponse)
    def get_sync_state(
        session_info: Tuple[UserRecord, str] = Depends(require_session),
    ) -> UserSyncResponse:
        """Kullanıcının bulutta saklanan senkronizasyon verisini döndürür."""
        user, _token_hash = session_info
        return UserSyncResponse(**repo.get_user_state(user.id))

    @router.put("/auth/sync", response_model=UserSyncResponse)
    def put_sync_state(
        payload: UserSyncPayload,
        session_info: Tuple[UserRecord, str] = Depends(require_session),
    ) -> UserSyncResponse:
        """Kullanıcının bulut senkronizasyon verisini gönderilen veriyle değiştirir."""
        user, _token_hash = session_info
        saved_state = repo.save_user_state(user.id, payload.model_dump())
        return UserSyncResponse(**saved_state)

    @router.post("/auth/sync/merge", response_model=UserSyncResponse)
    def merge_sync_state(
        payload: UserSyncPayload,
        session_info: Tuple[UserRecord, str] = Depends(require_session),
    ) -> UserSyncResponse:
        """Cihaz verisini bulut verisiyle kayıpsız birleştirip kaydeder."""
        user, _token_hash = session_info
        merged_state = repo.merge_user_state(user.id, payload.model_dump())
        return UserSyncResponse(**merged_state)

    return router
