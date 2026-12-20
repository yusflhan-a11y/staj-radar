from datetime import datetime, timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import sessionmaker

from src.api import create_app
from src.auth import (
    GRADE_LEVEL_OPTIONS,
    generate_session_token,
    hash_password,
    hash_session_token,
    is_valid_email,
    merge_user_sync_state,
    normalize_and_validate_phone,
    normalize_email,
    validate_password,
    validate_required_text,
    verify_password,
)
from src.db import JobRepository, create_db_engine, init_db
from src.db.models import UserSessionRecord


@pytest.fixture()
def auth_env():
    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repo = JobRepository(session_factory)
    app = create_app(repository=repo)
    client = TestClient(app)
    try:
        yield client, repo, engine
    finally:
        client.close()
        engine.dispose()


_DEFAULT_PROFILE = {
    "display_name": "Test Öğrenci",
    "phone": "0555 123 45 67",
    "university": "İstanbul Teknik Üniversitesi",
    "department": "Bilgisayar Mühendisliği",
    "grade_level": "3. Sınıf",
    "city": "İstanbul",
}


def _register(client: TestClient, email: str, password: str, **overrides):
    body = {**_DEFAULT_PROFILE, "email": email, "password": password, **overrides}
    return client.post("/auth/register", json=body)


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_password_hashing_and_verification() -> None:
    h1 = hash_password("gucluSifre123")
    h2 = hash_password("gucluSifre123")

    assert h1.startswith("pbkdf2_sha256$310000$")
    assert h1 != h2  # farklı salt
    assert verify_password("gucluSifre123", h1) is True
    assert verify_password("gucluSifre123", h2) is True
    assert verify_password("yanlisSifre", h1) is False

    # Bozuk / eksik formatlı hash güvenli şekilde False dönmeli
    assert verify_password("gucluSifre123", "") is False
    assert verify_password("gucluSifre123", "not-a-valid-hash") is False
    assert verify_password("gucluSifre123", "bcrypt$12$aa$bb") is False
    assert verify_password("gucluSifre123", "pbkdf2_sha256$abc$aa$bb") is False
    assert verify_password("gucluSifre123", "pbkdf2_sha256$0$aa$bb") is False
    assert verify_password("gucluSifre123", "pbkdf2_sha256$1000$zzzz$bb") is False


def test_email_password_and_token_helpers() -> None:
    assert normalize_email("  Yusuf.TEST@Example.COM ") == "yusuf.test@example.com"
    assert is_valid_email("user@example.com") is True
    assert is_valid_email("user@sub.example.co.tr") is True
    assert is_valid_email("invalid-email") is False
    assert is_valid_email("user@domain") is False
    assert is_valid_email("@domain.com") is False
    assert is_valid_email("a" * 250 + "@b.com") is False

    assert validate_password("12345") is not None
    assert validate_password("123456") is None
    assert validate_password("a" * 128) is None
    assert validate_password("a" * 129) is not None

    raw, digest = generate_session_token()
    assert len(raw) >= 32
    assert digest == hash_session_token(raw)
    assert digest != raw
    assert len(digest) == 64


def test_phone_and_required_text_helpers() -> None:
    assert GRADE_LEVEL_OPTIONS == (
        "Hazırlık",
        "1. Sınıf",
        "2. Sınıf",
        "3. Sınıf",
        "4. Sınıf",
        "Yüksek Lisans / Doktora",
        "Yeni Mezun",
    )

    for raw in (
        "0555 123 45 67",
        "+90 (555) 123-45-67",
        "905551234567",
        "5551234567",
        "0555.123.45.67",
    ):
        normalized, err = normalize_and_validate_phone(raw)
        assert err is None
        assert normalized == "+905551234567"

    for invalid in ("", "   ", "0212 123 45 67", "555123", "0555abc4567", "904551234567"):
        normalized, err = normalize_and_validate_phone(invalid)
        assert normalized is None
        assert err == "Geçerli bir cep telefonu numarası girin (ör. 05XX XXX XX XX)."

    cleaned, err = validate_required_text("  İstanbul   Teknik  ", "Üniversite")
    assert err is None
    assert cleaned == "İstanbul Teknik"

    assert validate_required_text("   ", "Üniversite")[0] is None
    assert validate_required_text("A", "Üniversite", min_len=2)[0] is None
    assert validate_required_text("X" * 151, "Üniversite", max_len=150)[0] is None


def test_merge_user_sync_state_unit() -> None:
    cloud = {
        "saved": {
            "1": {"job": {"id": 1, "title": "Eski"}, "status": "saved", "savedAt": "2026-12-01T10:00:00Z"},
            "2": {"job": {"id": 2, "title": "Sadece Cloud"}, "status": "saved", "savedAt": "2026-12-02T10:00:00Z"},
            "3": {"job": {"id": 3, "title": "Aynı Zaman"}, "status": "saved", "savedAt": "2026-12-03T10:00:00+00:00"},
        },
        "applied": {
            "10": {"job": {"id": 10}, "status": "applied", "savedAt": "2026-12-01T09:00:00"},
        },
        "notes": {
            "1": "Cloud notu",
            "2": "   ",
        },
        "hidden": {
            "5": True,
            "6": False,
        },
        "filters": {
            "department": "Bilgisayar & Yazılım",
            "city": "",
            "includeNationwide": False,
        },
    }
    incoming = {
        "saved": {
            "1": {"job": {"id": 1, "title": "Yeni"}, "status": "interview", "savedAt": "2026-12-05T10:00:00Z"},
            "3": {"job": {"id": 3, "title": "Incoming Aynı"}, "status": "applied", "savedAt": "2026-12-03T10:00:00Z"},
            "4": {"job": {"id": 4, "title": "Sadece Incoming"}, "status": "saved", "savedAt": "2026-12-04T10:00:00Z"},
        },
        "applied": {
            "10": {"job": {"id": 10}, "status": "interview", "savedAt": "2026-12-04T09:00:00Z"},
            "11": {"job": {"id": 11}, "status": "applied", "savedAt": "2026-12-05T09:00:00Z"},
        },
        "notes": {
            "1": "Incoming farklı not",
            "2": "Incoming dolu not",
            "4": "Yeni ilan notu",
        },
        "hidden": {
            "7": True,
            "8": False,
        },
        "filters": {
            "department": "Finans",
            "city": "İstanbul",
            "includeNationwide": True,
            "workModel": "Hibrit",
        },
    }

    merged = merge_user_sync_state(cloud, incoming)
    assert set(merged["saved"].keys()) == {"1", "2", "3", "4"}
    assert merged["saved"]["1"]["status"] == "interview"  # incoming daha yeni
    assert merged["saved"]["3"]["status"] == "saved"  # eşitlikte cloud korunur
    assert merged["applied"]["10"]["status"] == "interview"  # timezone-aware vs naive doğru karşılaştırıldı
    assert set(merged["applied"].keys()) == {"10", "11"}

    assert merged["notes"] == {
        "1": "Cloud notu",
        "2": "Incoming dolu not",
        "4": "Yeni ilan notu",
    }
    assert merged["hidden"] == {"5": True, "7": True}
    assert merged["filters"] == {
        "department": "Bilgisayar & Yazılım",
        "city": "İstanbul",
        "includeNationwide": False,  # açık bool değer korunmalı
        "workModel": "Hibrit",
    }


def test_tables_created_and_register_validation(auth_env) -> None:
    client, _repo, engine = auth_env
    tables = set(inspect(engine).get_table_names())
    assert {"users", "user_sessions", "user_state"}.issubset(tables)

    user_cols = {col["name"] for col in inspect(engine).get_columns("users")}
    assert {"phone", "university", "department", "grade_level", "city"}.issubset(user_cols)

    # Geçersiz e-posta -> 400
    r_bad_email = _register(client, "not-an-email", "secret123")
    assert r_bad_email.status_code == 400
    assert r_bad_email.json()["detail"] == "Geçerli bir e-posta adresi girin."

    # Geçersiz telefon -> 400
    r_bad_phone = _register(client, "ok@example.com", "secret123", phone="0212 123 45 67")
    assert r_bad_phone.status_code == 400
    assert r_bad_phone.json()["detail"] == "Geçerli bir cep telefonu numarası girin (ör. 05XX XXX XX XX)."

    # Geçersiz sınıf düzeyi -> 400
    r_bad_grade = _register(client, "ok@example.com", "secret123", grade_level="5. Sınıf")
    assert r_bad_grade.status_code == 400
    assert r_bad_grade.json()["detail"] == "Geçerli bir sınıf düzeyi seçin."

    # Boş zorunlu alanlar -> 400 (Türkçe detail)
    for field in ("display_name", "phone", "university", "department", "grade_level", "city"):
        r_empty = _register(client, "ok@example.com", "secret123", **{field: "   "})
        assert r_empty.status_code == 400, f"{field} için 400 bekleniyordu"
        assert r_empty.json()["detail"]

    # Eksik JSON anahtarı -> 422
    for field in ("display_name", "email", "phone", "university", "department", "grade_level", "city", "password"):
        payload = {**_DEFAULT_PROFILE, "email": "ok@example.com", "password": "secret123"}
        payload.pop(field)
        r_missing = client.post("/auth/register", json=payload)
        assert r_missing.status_code == 422, f"{field} eksik olduğunda 422 bekleniyordu"

    # Kısa şifre -> 400
    r_short = _register(client, "ok@example.com", "12345")
    assert r_short.status_code == 400

    # Çok uzun şifre -> 400
    r_long = _register(client, "ok@example.com", "x" * 129)
    assert r_long.status_code == 400

    # Başarılı kayıt -> 201 ve tam profil yanıtı
    r_ok = _register(
        client,
        "  Yusuf@Example.COM ",
        "secret123",
        display_name="  Yusuf  Kaya ",
        phone="+90 (555) 123-45-67",
        university="  Orta Doğu   Teknik Üniversitesi ",
        department="  Yazılım   Mühendisliği ",
        grade_level="4. Sınıf",
        city="  Ankara ",
    )
    assert r_ok.status_code == 201
    data = r_ok.json()
    assert data["token"]
    assert data["user"]["email"] == "yusuf@example.com"
    assert data["user"]["display_name"] == "Yusuf Kaya"
    assert data["user"]["phone"] == "+905551234567"
    assert data["user"]["university"] == "Orta Doğu Teknik Üniversitesi"
    assert data["user"]["department"] == "Yazılım Mühendisliği"
    assert data["user"]["grade_level"] == "4. Sınıf"
    assert data["user"]["city"] == "Ankara"
    assert isinstance(data["user"]["id"], int)
    assert data["user"]["created_at"]
    assert "password_hash" not in data["user"]

    # Aynı e-posta (farklı büyük/küçük harf) -> 409
    r_dup = _register(client, "yusuf@example.com", "another123")
    assert r_dup.status_code == 409
    assert r_dup.json()["detail"] == "Bu e-posta adresiyle zaten bir hesap var."


def test_legacy_users_table_auto_migrates() -> None:
    engine = create_db_engine("sqlite:///:memory:")
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        email VARCHAR(255) NOT NULL UNIQUE,
                        display_name VARCHAR(120),
                        password_hash VARCHAR(255) NOT NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO users (email, display_name, password_hash, created_at, updated_at)
                    VALUES ('legacy@example.com', 'Eski Kullanıcı', 'hash', '2026-01-01 00:00:00', '2026-01-01 00:00:00')
                    """
                )
            )
        init_db(engine)
        cols = {col["name"] for col in inspect(engine).get_columns("users")}
        assert {"phone", "university", "department", "grade_level", "city"}.issubset(cols)
        session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        repo = JobRepository(session_factory)
        legacy = repo.get_user_by_email("legacy@example.com")
        assert legacy is not None
        assert legacy.phone is None
        assert legacy.university is None
        assert legacy.department is None
        assert legacy.grade_level is None
        assert legacy.city is None
    finally:
        engine.dispose()


def test_login_me_logout_and_expired_session(auth_env) -> None:
    client, repo, _engine = auth_env
    reg = _register(
        client,
        "student@uni.edu.tr",
        "passw0rd",
        display_name="Öğrenci",
        phone="5551234567",
        university="Boğaziçi Üniversitesi",
        department="Bilgisayar Mühendisliği",
        grade_level="3. Sınıf",
        city="İstanbul",
    )
    assert reg.status_code == 201
    token_device_1 = reg.json()["token"]
    expected_profile = {
        "email": "student@uni.edu.tr",
        "display_name": "Öğrenci",
        "phone": "+905551234567",
        "university": "Boğaziçi Üniversitesi",
        "department": "Bilgisayar Mühendisliği",
        "grade_level": "3. Sınıf",
        "city": "İstanbul",
    }

    # Yanlış şifre -> 401
    bad_pw = client.post(
        "/auth/login", json={"email": "student@uni.edu.tr", "password": "wrong"}
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json()["detail"] == "E-posta veya şifre hatalı."

    # Bilinmeyen kullanıcı -> 401
    bad_user = client.post(
        "/auth/login", json={"email": "nobody@uni.edu.tr", "password": "passw0rd"}
    )
    assert bad_user.status_code == 401
    assert bad_user.json()["detail"] == "E-posta veya şifre hatalı."

    # Başarılı giriş (2. cihaz) — tam profil dönmeli
    login = client.post(
        "/auth/login", json={"email": " STUDENT@uni.edu.tr ", "password": "passw0rd"}
    )
    assert login.status_code == 200
    token_device_2 = login.json()["token"]
    assert token_device_2 != token_device_1
    for key, val in expected_profile.items():
        assert login.json()["user"][key] == val

    # /auth/me geçerli, eksik, bozuk ve geçersiz token testleri — tam profil dönmeli
    me = client.get("/auth/me", headers=_auth_header(token_device_1))
    assert me.status_code == 200
    for key, val in expected_profile.items():
        assert me.json()[key] == val

    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Basic abc"}).status_code == 401
    assert client.get("/auth/me", headers=_auth_header("gecersiz-token")).status_code == 401

    # 1. cihaz çıkış yapar; 2. cihaz aktif kalır
    out = client.post("/auth/logout", headers=_auth_header(token_device_1))
    assert out.status_code == 200
    assert out.json() == {"ok": True}
    assert client.get("/auth/me", headers=_auth_header(token_device_1)).status_code == 401
    assert client.get("/auth/me", headers=_auth_header(token_device_2)).status_code == 200

    # Süresi dolmuş oturum -> 401
    with repo.session_factory() as session:
        sess = session.get(UserSessionRecord, hash_session_token(token_device_2))
        assert sess is not None
        sess.expires_at = datetime.now() - timedelta(seconds=5)
        session.commit()
    assert client.get("/auth/me", headers=_auth_header(token_device_2)).status_code == 401


def test_sync_get_put_and_cross_device_merge(auth_env) -> None:
    client, _repo, _engine = auth_env
    user_a = _register(client, "alice@example.com", "alice123").json()
    user_b = _register(client, "bob@example.com", "bob12345").json()
    token_a = user_a["token"]
    token_b = user_b["token"]

    # Kimlik doğrulama olmadan sync erişimi -> 401
    assert client.get("/auth/sync").status_code == 401
    assert client.put("/auth/sync", json={}).status_code == 401
    assert client.post("/auth/sync/merge", json={}).status_code == 401

    # İlk boş durum
    initial = client.get("/auth/sync", headers=_auth_header(token_a))
    assert initial.status_code == 200
    assert initial.json() == {
        "saved": {},
        "applied": {},
        "notes": {},
        "hidden": {},
        "filters": {},
        "updated_at": None,
    }

    # Cihaz 1 (Web) PUT ile durumu kaydeder
    web_payload = {
        "saved": {
            "101": {
                "job": {"id": 101, "title": "Backend Stajyeri", "company_name": "Alpha"},
                "status": "saved",
                "savedAt": "2026-12-10T10:00:00Z",
            },
            "102": {
                "job": {"id": 102, "title": "Veri Bilimi Stajyeri", "company_name": "Beta"},
                "status": "saved",
                "savedAt": "2026-12-10T11:00:00Z",
            },
        },
        "applied": {
            "201": {
                "job": {"id": 201, "title": "Frontend Stajyeri", "company_name": "Gamma"},
                "status": "applied",
                "savedAt": "2026-12-10T12:00:00Z",
            }
        },
        "notes": {"101": "Web'den eklenen not", "102": "   "},
        "hidden": {"999": True, "888": False},
        "filters": {"department": "Bilgisayar & Yazılım", "sort": "newest"},
    }
    put_resp = client.put("/auth/sync", headers=_auth_header(token_a), json=web_payload)
    assert put_resp.status_code == 200
    put_data = put_resp.json()
    assert put_data["updated_at"] is not None
    assert set(put_data["notes"].keys()) == {"101"}
    assert put_data["hidden"] == {"999": True}

    # Farklı kullanıcının verisi izole olmalı
    bob_state = client.get("/auth/sync", headers=_auth_header(token_b)).json()
    assert bob_state["saved"] == {}
    assert bob_state["updated_at"] is None

    # Cihaz 2 (Mobil) aynı hesaba giriş yapıp MERGE yapar
    token_a_mobile = client.post(
        "/auth/login", json={"email": "alice@example.com", "password": "alice123"}
    ).json()["token"]
    mobile_payload = {
        "saved": {
            "101": {
                "job": {"id": 101, "title": "Backend Stajyeri", "company_name": "Alpha"},
                "status": "interview",
                "savedAt": "2026-12-12T08:00:00Z",  # daha yeni
            },
            "103": {
                "job": {"id": 103, "title": "Gömülü Sistemler", "company_name": "Delta"},
                "status": "saved",
                "savedAt": "2026-12-11T09:00:00Z",
            },
        },
        "applied": {
            "202": {
                "job": {"id": 202, "title": "Bulut Stajyeri", "company_name": "Epsilon"},
                "status": "applied",
                "savedAt": "2026-12-11T15:00:00Z",
            }
        },
        "notes": {"101": "Mobil farklı not", "103": "Mülakat için hazırlan"},
        "hidden": {"777": True},
        "filters": {
            "department": "Elektrik & Elektronik",
            "city": "Ankara",
            "includeNationwide": True,
        },
    }
    merge_resp = client.post(
        "/auth/sync/merge", headers=_auth_header(token_a_mobile), json=mobile_payload
    )
    assert merge_resp.status_code == 200
    merged = merge_resp.json()
    assert set(merged["saved"].keys()) == {"101", "102", "103"}
    assert merged["saved"]["101"]["status"] == "interview"
    assert set(merged["applied"].keys()) == {"201", "202"}
    assert merged["notes"] == {
        "101": "Web'den eklenen not",
        "103": "Mülakat için hazırlan",
    }
    assert merged["hidden"] == {"999": True, "777": True}
    assert merged["filters"] == {
        "department": "Bilgisayar & Yazılım",
        "sort": "newest",
        "city": "Ankara",
        "includeNationwide": True,
    }

    # Cihaz 1 tekrar GET yaptığında birleşmiş durumu eksiksiz görür
    refetched = client.get("/auth/sync", headers=_auth_header(token_a)).json()
    assert refetched == merged


def test_cors_allows_put_method(auth_env) -> None:
    client, _repo, _engine = auth_env
    resp = client.options(
        "/auth/sync",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert resp.status_code == 200
    allow_methods = resp.headers.get("access-control-allow-methods", "")
    assert "PUT" in allow_methods
