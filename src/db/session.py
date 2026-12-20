from typing import Optional

from loguru import logger
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.config import settings
from src.db.models import Base

# Mevcut veritabanı tablolarına sonradan eklenen sütunları otomatik tamamlar
_MIGRATION_COLUMNS = {
    "jobs": {
        "all_locations": "TEXT",
        "full_description": "TEXT",
        "published_at": "VARCHAR(100)",
        "source_department": "VARCHAR(255)",
        "eligible_departments": "TEXT",
        "deadline_date": "DATE",
        "is_active": "BOOLEAN NOT NULL DEFAULT TRUE",
        "expired_at": "DATETIME",
        "dedup_key": "VARCHAR(512)",
        "alternate_urls": "TEXT",
        "candidate_level": "VARCHAR(100)",
    },
    "users": {
        "phone": "VARCHAR(32)",
        "university": "VARCHAR(150)",
        "department": "VARCHAR(150)",
        "grade_level": "VARCHAR(64)",
        "city": "VARCHAR(80)",
    },
}


def create_db_engine(database_url: Optional[str] = None) -> Engine:
    """
    Verilen adrese (SQLite veya PostgreSQL) uygun SQLAlchemy motorunu oluşturur.
    Adres verilmezse config.py içindeki DATABASE_URL ayarını kullanır.
    """
    url = database_url or settings.DATABASE_URL
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    kwargs = {"connect_args": connect_args, "future": True}
    if url.startswith("sqlite") and ":memory:" in url:
        kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _ensure_columns(target_engine: Engine) -> None:
    """Eski bir veritabanı dosyası varsa yeni eklenen sütunları veri kaybetmeden ekler."""
    inspector = inspect(target_engine)
    existing_tables = set(inspector.get_table_names())

    with target_engine.begin() as conn:
        for table_name, expected_cols in _MIGRATION_COLUMNS.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, col_type in expected_cols.items():
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))
                    logger.info(f"[DB] Yeni sütun eklendi: {table_name}.{col_name}")


def _ensure_indexes(target_engine: Engine) -> None:
    """Sonradan eklenen sütunlara ait eksik SQLAlchemy indekslerini oluşturur."""
    inspector = inspect(target_engine)
    existing_tables = set(inspector.get_table_names())
    if "jobs" not in existing_tables:
        return

    existing_indexes = {
        idx["name"] for idx in inspector.get_indexes("jobs") if idx.get("name")
    }
    jobs_table = Base.metadata.tables["jobs"]
    for idx in jobs_table.indexes:
        if idx.name and idx.name not in existing_indexes:
            idx.create(bind=target_engine, checkfirst=True)
            logger.info(f"[DB] Eksik indeks oluşturuldu: jobs.{idx.name}")


def init_db(db_engine: Optional[Engine] = None) -> None:
    """Veritabanı tabloları yoksa oluşturur, varsa eksik yeni sütun ve indeksleri tamamlar."""
    target_engine = db_engine or engine
    Base.metadata.create_all(bind=target_engine)
    _ensure_columns(target_engine)
    _ensure_indexes(target_engine)
    logger.info(f"[DB] Veritabanı hazırlandı: {target_engine.url}")
