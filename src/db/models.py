from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String, Text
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
    work_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    job_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # 3. Özet, Tam Açıklama ve Tarihler
    short_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    full_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    published_at: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    application_deadline: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # 4. Uygulama Sekme Kategorisi ve Kaynak Departman
    source_department: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    department_category: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, index=True)
    eligible_departments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # 5. Sistem Takip Bilgileri
    source_platform: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.now,
        onupdate=datetime.now,
    )
