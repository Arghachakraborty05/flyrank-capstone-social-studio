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
- Added automated verification in `tests/test_phase2.py` confirming distinct platform variants and constraint-violation rejection (`max_hashtags` and `max_length`) via `pytest` in the `socialstudio` environment.

## Phase 3 — Review Workflow and Scheduling Guards

**Status:** Completed and committed.

- Implemented variant review lifecycle transitions (`draft`, `approved`, `rejected`, `published`) and endpoints (`PUT /api/variants/{variant_id}`, `POST /api/variants/{variant_id}/approve`, `POST /api/variants/{variant_id}/reject`) so edits revalidate against platform constraint profiles.
- Enforced scheduling guards on `POST /api/variants/{variant_id}/schedule`, rejecting `draft` and `rejected` variants with a `4xx` response (`400 Bad Request`) while allowing `approved` variants to schedule with a deterministic slot idempotency key.
- Added automated test coverage in `tests/test_phase3.py` (`test_unapproved_draft_and_rejected_variants_cannot_be_scheduled` and `test_edit_revalidates_and_approved_variant_can_be_scheduled`), bringing the test suite to `3 passed` (`pytest` under Python `3.12.14` in the `socialstudio` environment).

## AI Assistance

AI assistance was used for technical discussion, requirement analysis, implementation planning, design decision support, and documentation structuring. Core implementation, architectural decisions, and test verification were driven directly, with every suggested change reviewed and validated against real execution before committing:

- **Test structure verification:** Confirmed that Phase 2 and Phase 3 automated tests live in a dedicated `tests/` directory (`tests/test_phase2.py`, `tests/test_phase3.py`) separate from `app/`, and verified behavior directly by executing `pytest`.
- **Documentation and evidence discipline:** Checked generated documentation wording and transcripts against the actual codebase, command outputs, and `pytest` test runs so that only implemented Phase 1–3 endpoints, models, and verified acceptance probes (`AP-01`–`AP-03` in `EVIDENCE.md`) are described as complete, while Phases 4–5 and remaining probes (`AP-04`–`AP-06`) remain explicitly marked pending until end-to-end execution.
- **Review and scheduling guard verification:** Validated Phase 3 variant review state transitions, edit revalidation, and `400` guards on unapproved scheduling requests directly through `tests/test_phase3.py`, `pytest`, and manual `curl` runs rather than assuming suggested endpoint behavior worked as written.

## Development Progress

Design, repository setup, core database models, post ingestion, variant generation, constraint validation, review workflows, scheduling guards, and automated tests (`tests/test_phase2.py`, `tests/test_phase3.py`) have been implemented, verified, and committed, with acceptance probes `AP-01`–`AP-03` marked passed in `EVIDENCE.md`. Publisher adapter integration, persistent scheduling, crash/restart recovery, and remaining acceptance probes (`AP-04`–`AP-06` in `EVIDENCE.md`) remain pending at this stage. Progress and significant technical decisions will be recorded as the corresponding work is completed.