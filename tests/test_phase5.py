from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import PublishAttempt, ScheduleSlot, Variant
from app.publishers.registry import resolve_publisher_for_variant as _real_resolve_publisher
from app.services.publisher_service import publish_schedule_slot
from app.services.scheduler import recover_due_and_interrupted_slots


def _make_isolated_env(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "test_phase5.db"
    monkeypatch.setenv("ENABLE_SCHEDULER", "false")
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

class _StubTelegramAdapter:
    platform = "telegram"

    def publish(self, content: str, idempotency_key: str) -> dict:
        return {
            "status": "published",
            "platform": "telegram",
            "external_id": f"tg-{idempotency_key[-8:]}",
            "preview": f"[telegram preview] {content}",
            "error_message": None,
        }

def _fake_resolve_publisher(variant_platform: str, override_adapter: str | None = None):
    adapter = _real_resolve_publisher(
        variant_platform=variant_platform,
        override_adapter=override_adapter,
    )
    if getattr(adapter, "platform", None) == "telegram":
        return _StubTelegramAdapter()
    return adapter

def test_crash_restart_recovery_prevents_duplicate_publish_attempts(tmp_path: Path, monkeypatch) -> None:
    client, SessionLocal, cleanup = _make_isolated_env(tmp_path, monkeypatch)
    try:
        monkeypatch.setenv("PUBLISHER_DEFAULT_ADAPTER", "mock_x")

        post_resp = client.post(
            "/api/posts",
            json={
                "title": "Crash Recovery Test",
                "markdown_content": "# Recovery\n\nInterrupted workers must resume cleanly without duplicate sends.",
            },
        )
        assert post_resp.status_code == 201
        post_id = post_resp.json()["id"]

        gen_resp = client.post(
            f"/api/posts/{post_id}/generate",
            json={"platforms": ["telegram", "mock_x"]},
        )
        assert gen_resp.status_code == 201
        mock_x_variant = next(v for v in gen_resp.json() if v["platform"] == "mock_x")
        variant_id = mock_x_variant["id"]

        assert client.post(f"/api/variants/{variant_id}/approve").status_code == 200

        past_time = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        sched_resp = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": past_time},
        )
        assert sched_resp.status_code == 201
        slot_id = sched_resp.json()["id"]
        idem_key = sched_resp.json()["idempotency_key"]

        # Simulate a worker crash mid-batch by leaving the due slot in "processing".
        with SessionLocal() as db:
            slot = db.query(ScheduleSlot).filter(ScheduleSlot.id == slot_id).one()
            slot.status = "processing"
            db.commit()

        # First restart recovery pass completes publication once.
        first_recovery = recover_due_and_interrupted_slots(session_factory=SessionLocal)
        assert len(first_recovery) == 1
        assert first_recovery[0]["status"] == "published"

        # Second recovery pass is a safe no-op with zero extra attempts.
        second_recovery = recover_due_and_interrupted_slots(session_factory=SessionLocal)
        assert len(second_recovery) == 0

        with SessionLocal() as db:
            attempts = (
                db.query(PublishAttempt)
                .filter(PublishAttempt.idempotency_key == idem_key)
                .all()
            )
            success_attempts = [a for a in attempts if a.status == "success"]
            assert len(attempts) == 1
            assert len(success_attempts) == 1

            refreshed_slot = db.query(ScheduleSlot).filter(ScheduleSlot.id == slot_id).one()
            refreshed_variant = db.query(Variant).filter(Variant.id == variant_id).one()
            assert refreshed_slot.status == "published"
            assert refreshed_variant.status == "published"
            assert refreshed_slot.created_at is not None
            assert refreshed_slot.updated_at is not None
    finally:
        cleanup()


def test_duplicate_schedule_request_keeps_single_slot_row(tmp_path: Path, monkeypatch) -> None:
    client, SessionLocal, cleanup = _make_isolated_env(tmp_path, monkeypatch)
    try:
        post_resp = client.post(
            "/api/posts",
            json={
                "title": "Slot Deduplication",
                "markdown_content": "# Slots\n\nSame variant and normalized timestamp should map to one slot.",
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

        target_dt = "2026-12-10T15:00:00Z"
        first = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": target_dt},
        )
        second = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": target_dt},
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

def test_full_adapter_swap_and_precedence_across_all_platforms(tmp_path: Path, monkeypatch) -> None:
    client, SessionLocal, cleanup = _make_isolated_env(tmp_path, monkeypatch)
    try:
        monkeypatch.delenv("PUBLISHER_DEFAULT_ADAPTER", raising=False)

        post_resp = client.post(
            "/api/posts",
            json={
                "title": "Full Adapter Matrix",
                "markdown_content": "# Adapters\n\nSwapping adapters across telegram, mock_x, and mock_linkedin leaves core logic untouched.",
            },
        )
        assert post_resp.status_code == 201
        post_id = post_resp.json()["id"]

        gen_resp = client.post(
            f"/api/posts/{post_id}/generate",
            json={"platforms": ["telegram", "mock_x", "mock_linkedin"]},
        )
        assert gen_resp.status_code == 201
        variants = {v["platform"]: v["id"] for v in gen_resp.json()}

        base = datetime.now(timezone.utc).replace(microsecond=0)

        def _approve_and_schedule(variant_id: int, slot_offset_minutes: int) -> int:
            assert client.post(f"/api/variants/{variant_id}/approve").status_code == 200
            scheduled_at = (base + timedelta(minutes=slot_offset_minutes)).isoformat()
            sched_resp = client.post(
                f"/api/variants/{variant_id}/schedule",
                json={"scheduled_at": scheduled_at},
            )
            assert sched_resp.status_code == 201
            return sched_resp.json()["id"]

        with patch(
            "app.services.publisher_service.resolve_publisher_for_variant",
            side_effect=_fake_resolve_publisher,
        ):
            # 1. Variant platform default via HTTP when no env override is set.
            tg_slot_id = _approve_and_schedule(variants["telegram"], 1)
            tg_pub = client.post(f"/api/schedules/{tg_slot_id}/publish")
            assert tg_pub.status_code == 200
            assert tg_pub.json()["platform"] == "telegram"

            # 2. Environment override (PUBLISHER_DEFAULT_ADAPTER) via HTTP swaps adapter cleanly.
            monkeypatch.setenv("PUBLISHER_DEFAULT_ADAPTER", "mock_linkedin")
            x_slot_id = _approve_and_schedule(variants["mock_x"], 2)
            x_pub = client.post(f"/api/schedules/{x_slot_id}/publish")
            assert x_pub.status_code == 200
            assert x_pub.json()["platform"] == "mock_linkedin"
            assert "[mock_linkedin preview]" in (x_pub.json()["preview"] or "")

            # 3. Explicit service-level override_adapter takes precedence over PUBLISHER_DEFAULT_ADAPTER.
            li_slot_id = _approve_and_schedule(variants["mock_linkedin"], 3)
            with SessionLocal() as db:
                li_slot = db.query(ScheduleSlot).filter(ScheduleSlot.id == li_slot_id).one()
                svc_pub = publish_schedule_slot(db=db, slot=li_slot, override_adapter="mock_x")
                assert svc_pub["status"] == "published"
                assert svc_pub["platform"] == "mock_x"

            # 4. Clearing env override restores default variant-platform resolution on new slots.
            monkeypatch.delenv("PUBLISHER_DEFAULT_ADAPTER", raising=False)
            post_resp_2 = client.post(
                "/api/posts",
                json={
                    "title": "Post-Override Reset Check",
                    "markdown_content": "# Reset\n\nClearing env overrides restores default routing on new variants.",
                },
            )
            assert post_resp_2.status_code == 201
            post_id_2 = post_resp_2.json()["id"]

            gen_resp_2 = client.post(
                f"/api/posts/{post_id_2}/generate",
                json={"platforms": ["telegram", "mock_x"]},
            )
            assert gen_resp_2.status_code == 201
            variants_2 = {v["platform"]: v["id"] for v in gen_resp_2.json()}

            x_slot_id_2 = _approve_and_schedule(variants_2["mock_x"], 4)
            x_after_reset = client.post(f"/api/schedules/{x_slot_id_2}/publish")
            assert x_after_reset.status_code == 200
            assert x_after_reset.json()["platform"] == "mock_x"
    finally:
        cleanup()

def test_unsupported_platform_and_rejected_variant_recovery_flow(tmp_path: Path, monkeypatch) -> None:
    client, _, cleanup = _make_isolated_env(tmp_path, monkeypatch)
    try:
        monkeypatch.setenv("PUBLISHER_DEFAULT_ADAPTER", "mock_x")

        post_resp = client.post(
            "/api/posts",
            json={
                "title": "Lifecycle Transitions",
                "markdown_content": "# Lifecycle\n\nRejected variants can be revised before approval; published ones stay locked.",
            },
        )
        assert post_resp.status_code == 201
        post_id = post_resp.json()["id"]

        bad_platform_resp = client.post(
            f"/api/posts/{post_id}/generate",
            json={"platforms": ["mock_x", "facebook"]},
        )
        assert bad_platform_resp.status_code == 422
        assert "facebook" in str(bad_platform_resp.json()["detail"])

        gen_resp = client.post(
            f"/api/posts/{post_id}/generate",
            json={"platforms": ["telegram", "mock_x"]},
        )
        assert gen_resp.status_code == 201
        x_variant_id = next(v["id"] for v in gen_resp.json() if v["platform"] == "mock_x")

        assert client.post(f"/api/variants/{x_variant_id}/reject").status_code == 200

        re_edit_resp = client.put(
            f"/api/variants/{x_variant_id}",
            json={"content": "Revised after rejection with valid tone. #Backend"},
        )
        assert re_edit_resp.status_code == 200
        assert re_edit_resp.json()["status"] == "draft"

        assert client.post(f"/api/variants/{x_variant_id}/approve").status_code == 200

        run_at = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
        sched_resp = client.post(
            f"/api/variants/{x_variant_id}/schedule",
            json={"scheduled_at": run_at},
        )
        assert sched_resp.status_code == 201
        slot_id = sched_resp.json()["id"]

        pub_resp = client.post(f"/api/schedules/{slot_id}/publish")
        assert pub_resp.status_code == 200
        assert pub_resp.json()["status"] == "published"

        # Published variant cannot be edited, re-approved, or rejected.
        assert client.put(
            f"/api/variants/{x_variant_id}",
            json={"content": "Attempted post-publish edit #Backend"},
        ).status_code == 400
        assert client.post(f"/api/variants/{x_variant_id}/approve").status_code == 400
        assert client.post(f"/api/variants/{x_variant_id}/reject").status_code == 400
    finally:
        cleanup()

def test_multiple_slots_on_approved_variant_publish_once_and_block_second_slot(
    tmp_path: Path, monkeypatch
) -> None:
    client, SessionLocal, cleanup = _make_isolated_env(tmp_path, monkeypatch)
    try:
        monkeypatch.setenv("PUBLISHER_DEFAULT_ADAPTER", "mock_x")

        post_resp = client.post(
            "/api/posts",
            json={
                "title": "Multi-Slot Guard",
                "markdown_content": "# Slots\n\nOnce a variant is published, subsequent slots or schedule calls do not re-publish it.",
            },
        )
        assert post_resp.status_code == 201
        post_id = post_resp.json()["id"]

        gen_resp = client.post(
            f"/api/posts/{post_id}/generate",
            json={"platforms": ["telegram", "mock_x"]},
        )
        assert gen_resp.status_code == 201
        variant_id = next(v["id"] for v in gen_resp.json() if v["platform"] == "mock_x")

        assert client.post(f"/api/variants/{variant_id}/approve").status_code == 200

        base = datetime.now(timezone.utc).replace(microsecond=0)
        slot_1_time = (base + timedelta(minutes=10)).isoformat()
        slot_2_time = (base + timedelta(minutes=30)).isoformat()

        slot_1 = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": slot_1_time},
        )
        slot_2 = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": slot_2_time},
        )

        assert slot_1.status_code == 201
        assert slot_2.status_code == 201
        assert slot_1.json()["id"] != slot_2.json()["id"]
        assert slot_1.json()["idempotency_key"] != slot_2.json()["idempotency_key"]

        slot_1_id = slot_1.json()["id"]
        slot_2_id = slot_2.json()["id"]

        # First slot publishes once and marks variant + slot_1 as published.
        pub_1 = client.post(f"/api/schedules/{slot_1_id}/publish")
        assert pub_1.status_code == 200
        assert pub_1.json()["status"] == "published"

        # Second pre-existing slot cannot publish because variant is already published.
        pub_2 = client.post(f"/api/schedules/{slot_2_id}/publish")
        assert pub_2.status_code == 400
        assert "approved" in pub_2.json()["detail"].lower()

        # Scheduling a brand-new slot after publish is also blocked with 400.
        slot_3_time = (base + timedelta(hours=1)).isoformat()
        slot_3 = client.post(
            f"/api/variants/{variant_id}/schedule",
            json={"scheduled_at": slot_3_time},
        )
        assert slot_3.status_code == 400

        with SessionLocal() as db:
            success_attempts = (
                db.query(PublishAttempt)
                .filter(PublishAttempt.variant_id == variant_id, PublishAttempt.status == "success")
                .all()
            )
            assert len(success_attempts) == 1
            assert success_attempts[0].schedule_slot_id == slot_1_id
    finally:
        cleanup()