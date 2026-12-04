# Build Log

This log records the development progress, key technical decisions, and use of AI assistance during the development of Social Media Studio.

## Phase 1 — Design and Repository Setup

**Status:** Completed and committed.

- Created the public GitHub repository (`flyrank-capstone-social-studio`) and initial project configuration.
- Defined the system architecture, data model, API surface, platform constraints, publisher interface, and reliability considerations in `DESIGN.md`.
- Established the implementation roadmap and documented the intended system behavior in `README.md`.

## Phase 2 — Database Layer, Ingestion, and Generation

**Status:** Completed and committed.

- Pinned backend dependencies (`fastapi`, `uvicorn`, `SQLAlchemy`, `APScheduler`, `python-dotenv`, `requests`, `pytest`, `httpx`) in `requirements.txt`.
- Configured SQLite database engine with thread-safe session handling in `app/database.py`.
- Implemented normalized ORM models (`Post`, `Variant`, `ScheduleSlot`, `PublishAttempt`) in `app/models.py` establishing the single source of truth and database-level idempotency constraints.
- Added request/response schemas in `app/schemas.py`, multi-platform variant generation in `app/services/generator.py`, and platform constraint validation in `app/services/constraints.py`.
- Implemented `POST /api/posts` (Markdown and URL ingestion), `POST /api/posts/{post_id}/generate` (multi-platform `draft` variant generation from the stored post), and `POST /api/variants/validate-candidate` (returning HTTP `422` naming violated rules such as `max_hashtags` and `max_length`) in `app/routers/posts.py` and `app/main.py`.
- Added automated verification in `tests/test_phase2.py` confirming distinct platform variants and constraint-violation rejection (`max_hashtags` and `max_length`) via `PYTHONPATH=. python -m pytest -v` under Python `3.12.14` in the `socialstudio` environment.

## Phase 3 — Review Workflow and Scheduling Guards

**Status:** Completed and committed.

- Implemented variant review lifecycle transitions (`draft`, `approved`, `rejected`, `published`) and endpoints (`PUT /api/variants/{variant_id}`, `POST /api/variants/{variant_id}/approve`, `POST /api/variants/{variant_id}/reject`) so edits revalidate against platform constraint profiles.
- Enforced scheduling guards on `POST /api/variants/{variant_id}/schedule`, rejecting `draft` and `rejected` variants with a `4xx` response (`400 Bad Request`) while allowing `approved` variants to schedule with a deterministic slot idempotency key.
- Added automated test coverage in `tests/test_phase3.py` (`test_unapproved_draft_and_rejected_variants_cannot_be_scheduled` and `test_edit_revalidates_and_approved_variant_can_be_scheduled`), bringing the test suite to `3 passed` (`PYTHONPATH=. python -m pytest -v` under Python `3.12.14` in the `socialstudio` environment).

## Phase 4 — Publisher Adapters and Idempotent Publish

**Status:** Completed and committed.

- Defined the `SocialPublisher` interface and `PublishResult` model in `app/publishers/base.py`, alongside `TelegramPublisher` (`app/publishers/telegram.py`), `MockXPublisher` and `MockLinkedInPublisher` (`app/publishers/mocks.py`), and `PublisherRegistry` with `resolve_publisher_for_variant` (`override_adapter` > `PUBLISHER_DEFAULT_ADAPTER` > `variant_platform`) in `app/publishers/registry.py`.
- Implemented idempotent publishing and attempt recording in `app/services/publisher_service.py` plus schedule listing, publish execution, and publish history endpoints (`GET /api/schedules`, `POST /api/schedules/{slot_id}/publish`, `GET /api/publish-history`) in `app/routers/publish.py`, wired into `app/main.py` and `app/schemas.py`.
- Added `.env.example` with safe placeholder values for `DATABASE_URL`, `PUBLISHER_DEFAULT_ADAPTER`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID`.
- Added automated test coverage in `tests/test_phase4.py` (`6` tests covering duplicate slot idempotency, idempotent publish replay and history, `PUBLISHER_DEFAULT_ADAPTER` override swapping, failed attempt recording with retry, and adapter registry resolution), bringing the test suite to `9 passed` (`PYTHONPATH=. python -m pytest -v` under Python `3.12.14` in the `socialstudio` environment).

## AI Assistance

AI assistance was used for technical discussion, requirement analysis, implementation planning, design decision support, and documentation structuring. Core implementation, architectural decisions, and test verification were driven directly, with every suggested change reviewed and validated against real execution before committing:

- **Test structure verification:** Confirmed that Phase 2–4 automated tests live in a dedicated `tests/` directory (`tests/test_phase2.py`, `tests/test_phase3.py`, `tests/test_phase4.py`) separate from `app/`, and verified behavior directly by executing `PYTHONPATH=. python -m pytest -v`.
- **Documentation and evidence discipline:** Checked generated documentation wording and transcripts against the actual codebase, command outputs, and `PYTHONPATH=. python -m pytest -v` test runs so that only implemented Phase 1–4 endpoints, models, services, publisher adapters, configuration, automated tests, and verified acceptance probes (`AP-01`–`AP-04`, `AP-06` in `EVIDENCE.md`) are described as complete, while Phase 5 and remaining probe (`AP-05`) remain explicitly marked pending until end-to-end execution.
- **Review and scheduling guard verification:** Validated Phase 3 variant review state transitions, edit revalidation, and `400` guards on unapproved scheduling requests directly through `tests/test_phase3.py`, `PYTHONPATH=. python -m pytest -v`, and manual `curl` runs rather than assuming suggested endpoint behavior worked as written.
- **Adapter resolution, idempotent publish, and history verification:** Validated Phase 4 `resolve_publisher_for_variant` adapter selection and `PUBLISHER_DEFAULT_ADAPTER` override behavior, duplicate slot and publish idempotency replay, failed attempt recording and retry, adapter registry resolution, and `GET /api/publish-history` lookups directly through `tests/test_phase4.py`, `PYTHONPATH=. python -m pytest -v`, and manual `curl` checks.

## Development Progress

Design, repository setup, core database models, post ingestion, variant generation, constraint validation, review workflows, scheduling guards, publisher adapters, idempotent publish execution, publish history endpoints, and automated tests (`tests/test_phase2.py`, `tests/test_phase3.py`, `tests/test_phase4.py`) have been implemented, verified, and committed, with acceptance probes `AP-01`–`AP-04` and `AP-06` marked passed in `EVIDENCE.md`. Automated due-time scheduling, worker crash/restart recovery, duplicate protection under restarts, and remaining acceptance probe (`AP-05` in `EVIDENCE.md`) remain pending at this stage. Progress and significant technical decisions will be recorded as the corresponding work is completed.