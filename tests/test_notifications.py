from datetime import datetime
import json
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from src.api.notifications import create_notifications_router
from src.db import JobRepository, create_db_engine, init_db
from src.models.job import RawJobListing
from src.notifications import (
    EXPO_PUSH_URL,
    build_push_messages,
    matches_subscription,
    notify_subscribers_for_new_jobs,
    send_expo_push_notifications,
)


@pytest.fixture()
def repo():
    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = JobRepository(session_factory)
    try:
        yield repository, engine
    finally:
        engine.dispose()


def test_push_subscription_table_and_crud(repo) -> None:
    repository, engine = repo
    tables = set(inspect(engine).get_table_names())
    assert "push_subscriptions" in tables

    created = repository.upsert_push_subscription(
        token="ExponentPushToken[abc12345]",
        enabled=True,
        department="Bilgisayar & Yazılım",
        city="İstanbul",
        include_nationwide=True,
        work_model="Hibrit",
        job_type="Stajyer",
        platform="Youthall",
    )
    assert created.expo_push_token == "ExponentPushToken[abc12345]"
    assert created.enabled is True
    assert created.department == "Bilgisayar & Yazılım"
    assert created.city == "İstanbul"

    # Second subscription, disabled
    repository.upsert_push_subscription(
        token="ExponentPushToken[disabled1]",
        enabled=False,
        department="Finans",
    )

    fetched = repository.get_push_subscription("ExponentPushToken[abc12345]")
    assert fetched is not None
    assert fetched.work_model == "Hibrit"

    active_list = repository.list_active_push_subscriptions()
    assert [s.expo_push_token for s in active_list] == ["ExponentPushToken[abc12345]"]

    # Upsert update
    updated = repository.upsert_push_subscription(
        token="ExponentPushToken[abc12345]",
        enabled=True,
        department="Elektrik & Elektronik",
        city="Ankara",
        include_nationwide=False,
        work_model="",
        job_type=None,
        platform="Toptalent",
    )
    assert updated.department == "Elektrik & Elektronik"
    assert updated.city == "Ankara"
    assert updated.include_nationwide is False
    assert updated.work_model is None
    assert updated.platform == "Toptalent"

    assert repository.delete_push_subscription("ExponentPushToken[abc12345]") is True
    assert repository.delete_push_subscription("ExponentPushToken[abc12345]") is False
    assert repository.get_push_subscription("ExponentPushToken[abc12345]") is None


def test_save_jobs_with_inserted_tracks_new_records(repo) -> None:
    repository, _ = repo
    jobs = [
        RawJobListing(
            title="Backend Stajyeri",
            company_name="NovaTech",
            job_url="https://example.com/jobs/101",
            location="İstanbul",
            department_category="Bilgisayar & Yazılım",
            eligible_departments=["Bilgisayar & Yazılım"],
            source_platform="Youthall",
        ),
        RawJobListing(
            title="Veri Stajyeri",
            company_name="DataCorp",
            job_url="https://example.com/jobs/102",
            location="Ankara",
            department_category="Bilgisayar & Yazılım",
            eligible_departments=["Bilgisayar & Yazılım"],
            source_platform="Toptalent",
        ),
    ]
    inserted, updated, new_records = repository.save_jobs_with_inserted(jobs)
    assert inserted == 2
    assert updated == 0
    assert len(new_records) == 2
    assert all(rec.id is not None for rec in new_records)

    # Re-saving same URLs updates without returning them as new_records
    inserted2, updated2, new_records2 = repository.save_jobs_with_inserted(jobs[:1])
    assert inserted2 == 0
    assert updated2 == 1
    assert new_records2 == []


def test_matches_subscription_rules() -> None:
    base_job = SimpleNamespace(
        id=42,
        title="Yazılım Geliştirme Stajyeri",
        company_name="Alpha Tech",
        location="İstanbul, Ankara (+2 şehir)",
        all_locations="İstanbul, Ankara, İzmir, Bursa",
        work_model="Hibrit / Ofiste",
        job_type="Stajyer",
        department_category="Genel / Çok Disiplinli",
        eligible_departments="Bilgisayar & Yazılım, Endüstri Mühendisliği",
        source_platform="Youthall",
        alternate_urls=json.dumps(
            [{"platform": "Toptalent", "url": "https://toptalent.co/alpha-tech"}]
        ),
        is_active=True,
    )

    # Inactive job never matches
    inactive_job = SimpleNamespace(**{**base_job.__dict__, "is_active": False})
    assert matches_subscription(inactive_job, SimpleNamespace()) is False

    # Department matches via eligible_departments
    assert matches_subscription(
        base_job, SimpleNamespace(department="Bilgisayar & Yazılım")
    ) is True
    assert matches_subscription(base_job, SimpleNamespace(department="Hukuk")) is False

    # Turkish case-insensitive city + hidden all_locations city
    assert matches_subscription(
        base_job, SimpleNamespace(city="izmir", include_nationwide=False)
    ) is True
    assert matches_subscription(
        base_job, SimpleNamespace(city="istanbul", include_nationwide=False)
    ) is True

    # City boundary check (Bolu must not match Safranbolu)
    safran_job = SimpleNamespace(
        **{**base_job.__dict__, "location": "Safranbolu", "all_locations": "Safranbolu"}
    )
    assert matches_subscription(
        safran_job, SimpleNamespace(city="Bolu", include_nationwide=False)
    ) is False

    # Nationwide inclusion
    nationwide_job = SimpleNamespace(
        **{**base_job.__dict__, "location": "Tüm Türkiye", "all_locations": None}
    )
    assert matches_subscription(
        nationwide_job, SimpleNamespace(city="İzmir", include_nationwide=True)
    ) is True
    assert matches_subscription(
        nationwide_job, SimpleNamespace(city="İzmir", include_nationwide=False)
    ) is False

    # Work model substring + job type case-insensitive
    assert matches_subscription(
        base_job, SimpleNamespace(work_model="hibrit", job_type="stajyer")
    ) is True
    assert matches_subscription(base_job, SimpleNamespace(work_model="Uzaktan")) is False

    # Platform matches both primary and alternate_urls
    assert matches_subscription(base_job, SimpleNamespace(platform="Youthall")) is True
    assert matches_subscription(base_job, SimpleNamespace(platform="Toptalent")) is True
    assert matches_subscription(base_job, SimpleNamespace(platform="Kariyer.net")) is False


def test_build_push_messages_formatting() -> None:
    jobs = [
        SimpleNamespace(
            id=10,
            title="Frontend Stajyeri",
            company_name="PixelCo",
            location="İstanbul",
            all_locations="İstanbul",
            work_model="Hibrit",
            job_type="Stajyer",
            department_category="Bilgisayar & Yazılım",
            eligible_departments="Bilgisayar & Yazılım",
            source_platform="Youthall",
            alternate_urls=None,
            is_active=True,
        ),
        SimpleNamespace(
            id=11,
            title="Backend Stajyeri",
            company_name="CloudCo",
            location=None,
            all_locations=None,
            work_model="Uzaktan",
            job_type="Stajyer",
            department_category="Bilgisayar & Yazılım",
            eligible_departments="Bilgisayar & Yazılım",
            source_platform="Toptalent",
            alternate_urls=None,
            is_active=True,
        ),
    ]

    subs = [
        SimpleNamespace(
            expo_push_token="ExponentPushToken[single1]",
            enabled=True,
            department="Bilgisayar & Yazılım",
            city="İstanbul",
            include_nationwide=False,
            work_model=None,
            job_type=None,
            platform=None,
        ),
        SimpleNamespace(
            expo_push_token="ExponentPushToken[multi1]",
            enabled=True,
            department="Bilgisayar & Yazılım",
            city=None,
            include_nationwide=True,
            work_model=None,
            job_type=None,
            platform=None,
        ),
        SimpleNamespace(
            expo_push_token="ExponentPushToken[fallbackLoc]",
            enabled=True,
            department="Bilgisayar & Yazılım",
            city=None,
            include_nationwide=True,
            work_model="Uzaktan",
            job_type=None,
            platform=None,
        ),
        SimpleNamespace(
            expo_push_token="ExponentPushToken[disabled1]",
            enabled=False,
            department=None,
        ),
    ]

    messages = build_push_messages(jobs, subs)
    assert len(messages) == 3

    single_msg = messages[0]
    assert single_msg["to"] == "ExponentPushToken[single1]"
    assert single_msg["title"] == "Yeni Staj İlanı · PixelCo"
    assert single_msg["body"] == "Frontend Stajyeri (İstanbul)"
    assert single_msg["sound"] == "default"
    assert single_msg["data"] == {"jobId": 10, "count": 1}

    multi_msg = messages[1]
    assert multi_msg["to"] == "ExponentPushToken[multi1]"
    assert multi_msg["title"] == "2 Yeni Uygun İlan"
    assert multi_msg["body"] == "PixelCo — Frontend Stajyeri ve 1 ilan daha"
    assert multi_msg["data"] == {"jobId": 10, "count": 2}

    fallback_msg = messages[2]
    assert fallback_msg["body"] == "Backend Stajyeri (Türkiye)"


def test_send_expo_push_notifications_batches_and_handles_errors(repo) -> None:
    repository, _ = repo
    sent_batches = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == EXPO_PUSH_URL
        batch = json.loads(request.content.decode("utf-8"))
        sent_batches.append(batch)
        return httpx.Response(200, json={"data": [{"status": "ok"} for _ in batch]})

    messages = [
        {"to": f"ExponentPushToken[t{i}]", "title": "T", "body": "B", "sound": "default"}
        for i in range(150)
    ]
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        count = send_expo_push_notifications(messages, client=client)

    assert count == 150
    assert [len(b) for b in sent_batches] == [100, 50]

    # HTTP 500 error should not raise
    def fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error")

    with httpx.Client(transport=httpx.MockTransport(fail_handler)) as fail_client:
        failed_count = send_expo_push_notifications(messages[:2], client=fail_client)
    assert failed_count == 0

    # End-to-end notify_subscribers_for_new_jobs
    repository.upsert_push_subscription(
        token="ExponentPushToken[sub12345]",
        enabled=True,
        department="Bilgisayar & Yazılım",
        city="İstanbul",
    )
    _, _, new_records = repository.save_jobs_with_inserted(
        [
            RawJobListing(
                title="Mobil Stajyeri",
                company_name="AppLab",
                job_url="https://example.com/jobs/777",
                location="İstanbul",
                department_category="Bilgisayar & Yazılım",
                eligible_departments=["Bilgisayar & Yazılım"],
                source_platform="Youthall",
                scraped_at=datetime.now(),
            )
        ]
    )
    captured = []

    def capture_handler(request: httpx.Request) -> httpx.Response:
        captured.extend(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"data": [{"status": "ok"}]})

    with httpx.Client(transport=httpx.MockTransport(capture_handler)) as client:
        notified = notify_subscribers_for_new_jobs(repository, new_records, client=client)

    assert notified == 1
    assert len(captured) == 1
    assert captured[0]["to"] == "ExponentPushToken[sub12345]"
    assert captured[0]["data"]["jobId"] == new_records[0].id


def test_notifications_router_endpoints(repo) -> None:
    repository, _ = repo
    api = FastAPI()
    api.include_router(create_notifications_router(repository))

    with TestClient(api) as client:
        token = "ExponentPushToken[routerTest1]"

        # Initial status -> not subscribed
        status_before = client.get("/notifications/status", params={"token": token})
        assert status_before.status_code == 200
        assert status_before.json()["subscribed"] is False
        assert status_before.json()["enabled"] is False

        # Short token rejected
        invalid_resp = client.post(
            "/notifications/subscribe",
            json={"token": "short"},
        )
        assert invalid_resp.status_code == 422

        # Subscribe
        sub_resp = client.post(
            "/notifications/subscribe",
            json={
                "token": token,
                "enabled": True,
                "department": "Bilgisayar & Yazılım",
                "city": "Ankara",
                "include_nationwide": False,
                "work_model": "Hibrit",
                "job_type": "Stajyer",
                "platform": "Youthall",
            },
        )
        assert sub_resp.status_code == 200
        body = sub_resp.json()
        assert body["ok"] is True
        assert body["token"] == token
        assert body["enabled"] is True
        assert body["department"] == "Bilgisayar & Yazılım"
        assert body["city"] == "Ankara"
        assert body["include_nationwide"] is False

        # Status after subscribe
        status_after = client.get("/notifications/status", params={"token": token})
        assert status_after.status_code == 200
        status_body = status_after.json()
        assert status_body["subscribed"] is True
        assert status_body["enabled"] is True
        assert status_body["platform"] == "Youthall"

        # Delete subscription
        del_resp = client.delete("/notifications/subscribe", params={"token": token})
        assert del_resp.status_code == 200
        assert del_resp.json() == {"ok": True, "deleted": True}

        # Second delete -> deleted=False
        del_again = client.delete("/notifications/subscribe", params={"token": token})
        assert del_again.status_code == 200
        assert del_again.json() == {"ok": True, "deleted": False}

        # Status after delete
        status_final = client.get("/notifications/status", params={"token": token})
        assert status_final.status_code == 200
        assert status_final.json()["subscribed"] is False
