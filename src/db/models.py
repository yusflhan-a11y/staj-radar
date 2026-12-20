from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Tüm veritabanı tablolarının miras alacağı temel SQLAlchemy sınıfı."""


class JobRecord(Base):
    """
    Veritabanındaki 'jobs' (ilanlar) tablosunun karşılığı.
    Her satır benzersiz bir iş veya staj ilanını temsil eder.
    """

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # 1. Temel Bilgiler
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_logo_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    job_url: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True, index=True)

    # 2. Lokasyon ve Çalışma Şekli
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    all_locations: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    work_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    job_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    candidate_level: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)

    # 3. Özet, Tam Açıklama ve Tarihler
    short_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    full_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    published_at: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    application_deadline: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    deadline_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)

    # 4. Uygulama Sekme Kategorisi ve Kaynak Departman
    source_department: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    department_category: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    eligible_departments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    dedup_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True, index=True)
    alternate_urls: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # 5. Sistem Takip ve Durum Bilgileri
    source_platform: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    expired_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.now,
        onupdate=datetime.now,
    )


class SyncState(Base):
    """
    Nöbetçi ve tarayıcıların son tam tarama zamanı gibi sistem durumlarını
    program yeniden başlasa bile hatırlaması için tutulan küçük durum tablosu.
    """

    __tablename__ = "sync_state"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.now,
        onupdate=datetime.now,
    )


class UserRecord(Base):
    """E-posta ve şifre ile oluşturulan kullanıcı hesapları tablosu."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    display_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    university: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    department: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    grade_level: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.now,
        onupdate=datetime.now,
    )


class UserSessionRecord(Base):
    """Kullanıcıların aktif oturum token özetlerini tutan tablo."""

    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    last_used_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)


class UserStateRecord(Base):
    """Kullanıcının cihazlar arası senkronize edilen kayıt, başvuru, not ve filtre durumu."""

    __tablename__ = "user_state"

    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), primary_key=True)
    saved_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    applied_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    notes_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    hidden_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    filters_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.now,
        onupdate=datetime.now,
    )


class PushSubscriptionRecord(Base):
    """
    Mobil cihazların anlık yeni ilan bildirimleri için kaydettiği
    Expo Push token ve seçili filtre tercihleri tablosu.
    """

    __tablename__ = "push_subscriptions"

    expo_push_token: Mapped[str] = mapped_column(String(255), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    department: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    include_nationwide: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    work_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    job_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    platform: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.now,
        onupdate=datetime.now,
    )
