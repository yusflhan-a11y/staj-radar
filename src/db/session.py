from typing import Optional

from loguru import logger
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import sessionmaker

from src.config import settings
from src.db.models import Base


def create_db_engine(database_url: Optional[str] = None) -> Engine:
    """
    Verilen adrese (SQLite veya PostgreSQL) uygun SQLAlchemy motorunu oluşturur.
    Adres verilmezse config.py içindeki DATABASE_URL ayarını kullanır.
    """
    url = database_url or settings.DATABASE_URL
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, future=True)


engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db(db_engine: Optional[Engine] = None) -> None:
    """Veritabanı tabloları yoksa otomatik olarak oluşturur."""
    target_engine = db_engine or engine
    Base.metadata.create_all(bind=target_engine)
    logger.info(f"[DB] Veritabanı hazırlandı: {target_engine.url}")
