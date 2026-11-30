from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import PublishAttempt, ScheduleSlot
from app.publishers.base import SocialPublisher
from app.publishers.registry import PublisherRegistry


class _CountingPublisher(SocialPublisher):
    def __init__(self, platform: str, should_fail: bool = False) -> None:
        self.platform = platform
        self.should_fail = should_fail
        self.calls: list[tuple[str, str]] = []

    def publish(self, content: str, idempotency_key: str) -> dict:
        self.calls.append((content, idempotency_key))
        if self.should_fail:
            raise RuntimeError("Simulated upstream failure")
        return {
            "status": "published",
            "platform": self.platform,
            "external_id": f"{self.platform}-msg-101",
            "preview": f"[{self.platform}] {content}",
            "error_message": None,
        }


def _make_client(tmp_path: Path):
    db_path = tmp_path / "test_phase4.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)

    def _cleanup() -> None:
        client.close()
        app.dependency_overrides.clear()
        engine.dispose()

    return client, TestingSessionLocal, _cleanup


def _create_approved_variant_and_slot(client: TestClient, platform: str = "mock_x", scheduled_at: str = "2026-12-01T10:00:00+05:30") -> tuple[int, int]:
    post_resp = client.post(
        "/api/posts",
        json={
            "title": "Idempotent Publishing",
            "markdown_content": "# Workers\n\nRetries happen in distributed systems. Stored posts stay authoritative.",
        },
    )
    assert post_resp.status_code == 201
    post_id = post_resp.json()["id"]

    gen_resp = client.post(
        f"/api/posts/{post_id}/generate",
        json={"platforms": ["telegram", "mock_x", "mock_linkedin"]},
    )
    assert gen_resp.status_code == 201
    variants = gen_resp.json()
    target = next(v for v in variants if v["platform"] == platform)
    variant_id = target["id"]

    approve_resp = client.post(f"/api/variants/{variant_id}/approve")
    assert approve_resp.status_code == 200

    sched_resp = client.post(
        f"/api/variants/{variant_id}/schedule",
        json={"scheduled_at": scheduled_at},
    )
    assert sched_resp.status_code == 201
    slot_id = sched_resp.json()["id"]
    return variant_id, slot_id


def test_duplicate_idempotency_key_scheduling_creates_single_slot(tmp_path: Path) -> None:
    client, SessionLocal, cleanup = _make_client(tmp_path)
    try:
        post_resp = client.post(
            "/api/posts",
            json={
                "title": "Timezone Normalization",
                "markdown_content": "# UTC\n\nNormalize offsets before generating slot idempotency keys.",
            },
        )
        assert post_resp.status_code == 201
        post_id = post_resp.json()["id"]

        gen_resp = client.post(
            f"/api/posts/{post_id}/generate",
            json={"platforms": ["telegram", "mock_x"]},
        )
        assert gen_resp.status_code == 201
        variant_id = gen_resp.json()[1]["id"]

        assert client.post(f"/api/variants/{variant_id}/approve").status_code == 200

        # 18:00+05:30 == 12:30+00:00 UTC
        first = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": "2026-12-01T18:00:00+05:30"},
        )
        second = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": "2026-12-01T12:30:00Z"},
        )

        assert first.status_code == 201
        assert second.status_code == 201
        assert first.json()["id"] == second.json()["id"]
        assert first.json()["idempotency_key"] == second.json()["idempotency_key"]

        with SessionLocal() as db:
            slots = (
                db.query(ScheduleSlot)
                .filter(ScheduleSlot.idempotency_key == first.json()["idempotency_key"])
                .all()
            )
            assert len(slots) == 1
    finally:
        cleanup()


def test_idempotent_publish_replay_and_history(tmp_path: Path) -> None:
    client, SessionLocal, cleanup = _make_client(tmp_path)
    try:
        variant_id, slot_id = _create_approved_variant_and_slot(client, platform="mock_x")
        pub = _CountingPublisher(platform="mock_x")

        with patch("app.services.publisher_service.resolve_publisher_for_variant", return_value=pub):
            first_pub = client.post(f"/api/schedules/{slot_id}/publish")
            second_pub = client.post(f"/api/schedules/{slot_id}/publish")

        assert first_pub.status_code == 200
        assert second_pub.status_code == 200
        assert first_pub.json()["idempotent_replay"] is False
        assert second_pub.json()["idempotent_replay"] is True
        assert second_pub.json()["attempt_id"] == first_pub.json()["attempt_id"]
        assert second_pub.json()["external_id"] == first_pub.json()["external_id"]
        assert len(pub.calls) == 1

        history_resp = client.get("/api/publish-history", params={"variant_id": variant_id})
        assert history_resp.status_code == 200
        attempts = history_resp.json()
        assert len(attempts) == 1
        assert attempts[0]["status"] == "success"
        assert attempts[0]["external_id"] == "mock_x-msg-101"

        with SessionLocal() as db:
            db_attempts = db.query(PublishAttempt).filter(PublishAttempt.schedule_slot_id == slot_id).all()
            assert len(db_attempts) == 1
    finally:
        cleanup()


def test_adapter_swap_via_env_override_without_changing_business_logic(tmp_path: Path, monkeypatch) -> None:
    client, _, cleanup = _make_client(tmp_path)
    try:
        _, slot_id = _create_approved_variant_and_slot(client, platform="telegram")
        monkeypatch.setenv("PUBLISHER_DEFAULT_ADAPTER", "mock_x")

        resp = client.post(f"/api/schedules/{slot_id}/publish")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "published"
        assert body["platform"] == "mock_x"
        assert (body["external_id"] or "").startswith("mock_x-")
        assert "[mock_x preview]" in (body["preview"] or "")
    finally:
        cleanup()


def test_publish_failure_records_failed_attempt_and_allows_retry(tmp_path: Path) -> None:
    client, _, cleanup = _make_client(tmp_path)
    try:
        _, slot_id = _create_approved_variant_and_slot(client, platform="mock_linkedin")
        failing_pub = _CountingPublisher(platform="mock_linkedin", should_fail=True)
        recovering_pub = _CountingPublisher(platform="mock_linkedin", should_fail=False)

        with patch("app.services.publisher_service.resolve_publisher_for_variant", return_value=failing_pub):
            fail_resp = client.post(f"/api/schedules/{slot_id}/publish")

        assert fail_resp.status_code == 200
        assert fail_resp.json()["status"] == "failed"
        assert "Simulated upstream failure" in (fail_resp.json()["error_message"] or "")

        with patch("app.services.publisher_service.resolve_publisher_for_variant", return_value=recovering_pub):
            retry_resp = client.post(f"/api/schedules/{slot_id}/publish")

        assert retry_resp.status_code == 200
        assert retry_resp.json()["status"] == "published"
        assert retry_resp.json()["idempotent_replay"] is False

        history_resp = client.get("/api/publish-history", params={"schedule_slot_id": slot_id})
        assert history_resp.status_code == 200
        statuses = [item["status"] for item in history_resp.json()]
        assert "failed" in statuses
        assert "success" in statuses
    finally:
        cleanup()


def test_registry_resolves_registered_adapters() -> None:
    reg = PublisherRegistry()
    custom = _CountingPublisher(platform="mock_x")
    reg.register("mock_x", custom)
    assert reg.resolve("mock_x") is custom

def test_same_variant_and_same_timestamp_scheduled_twice_is_idempotent(tmp_path: Path) -> None:
    client, SessionLocal, cleanup = _make_client(tmp_path)
    try:
        _, slot_id = _create_approved_variant_and_slot(
            client,
            platform="mock_x",
            scheduled_at="2026-12-01T12:30:00Z",
        )
        with SessionLocal() as db:
            first_slot = db.query(ScheduleSlot).filter(ScheduleSlot.id == slot_id).one()
            variant_id = first_slot.variant_id
            scheduled_at = first_slot.scheduled_at.isoformat()

        first = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": scheduled_at},
        )
        second = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": scheduled_at},
        )

        assert first.status_code == 201
        assert second.status_code == 201
        assert second.json()["id"] == first.json()["id"]
        assert second.json()["idempotency_key"] == first.json()["idempotency_key"]

        with SessionLocal() as db:
            count = (
                db.query(ScheduleSlot)
                .filter(ScheduleSlot.idempotency_key == first.json()["idempotency_key"])
                .count()
            )
            assert count == 1
    finally:
        cleanup()