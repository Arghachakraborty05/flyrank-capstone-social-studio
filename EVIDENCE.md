# Acceptance Evidence

This document tracks verification of the Social Media Studio requirements. Results are recorded only from actual implementation, representative manual API transcripts, and automated test execution.

**Current status:** Phases 1–3 (design and repository setup, database layer and ORM models, post ingestion, multi-platform variant generation, constraint validation, variant review workflow with edit revalidation, scheduling guards on unapproved variants, and `pytest` coverage in `tests/test_phase2.py` and `tests/test_phase3.py`) are implemented and committed; publisher adapters, persistent scheduling, crash/restart recovery, publish history, and remaining acceptance probes (`AP-04`–`AP-06`) remain pending.

## Acceptance Probes

|   ID  |                                 Requirement                                  |             Verification evidence             | Status  |
|-------|------------------------------------------------------------------------------|-----------------------------------------------|---------|
| AP-01 | Ingest a source post and generate valid variants for at least two platforms. | Verified via `POST /api/posts` and `POST /api/posts/1/generate` (`201`/JSON response producing distinct `telegram` and `mock_x` `draft` variants from the stored post) and `tests/test_phase2.py::test_phase2_ingestion_generation_and_validation` (`PASSED`).                                                                       | Passed  |
| AP-02 | Reject invalid content before review and identify the violated constraint.   | Verified via `POST /api/variants/validate-candidate` (`422 Unprocessable Entity` naming `max_hashtags`), `PUT /api/variants/2` edit revalidation (`422 Unprocessable Entity` naming `max_hashtags`), and `tests/test_phase2.py` (`max_hashtags` and `max_length`) + `tests/test_phase3.py::test_edit_revalidates_and_approved_variant_can_be_scheduled` (`PASSED`).                                                                                                                            | Passed  |
| AP-03 | Prevent scheduling of an unapproved variant.                                 | Verified via `POST /api/variants/2/schedule` returning `400 Bad Request` for both `draft` and `rejected` variants, `POST /api/variants/3/schedule` returning `201 Created` after `POST /api/variants/3/approve`, and `tests/test_phase3.py::test_unapproved_draft_and_rejected_variants_cannot_be_scheduled` (`PASSED`).                                                                                                                            | Passed  |
| AP-04 | Publish an approved variant through the real Telegram adapter.               | Pending Phases 4–5 implementation; will record test transcript and Telegram publication identifier or verifiable message reference once `TelegramPublisher` and scheduled delivery are implemented.                                                                                                                           | Pending |
| AP-05 | Restart processing and verify recovery and duplicate protection.             | Pending Phases 4–5 implementation; will record restart test output and persistent schedule/publication history once durable scheduling and worker recovery are implemented.                                                                                                                           | Pending |
| AP-06 | Switch to the mock X publisher without changing campaign business logic.     | Pending Phases 4–5 implementation; will record configuration, test output, and persisted mock publication preview once adapter selection/registry is implemented.                                                                                                                           | Pending |

## Representative Verification Transcripts

### AP-01 — Source Ingestion and Multi-Platform Variant Generation (`2026-11-19`)

**Ingest Markdown source post (`post_id: 1`)**

```bash
curl -i -X POST "http://127.0.0.1:8000/api/posts" \
  -H "Content-Type: application/json" \
  -d '{"title": "Durable Background Workers",
    "markdown_content": "# Idempotent Publishing\n\nRetries happen in distributed systems. A stored post acts as the single source of truth."}'
```

```http
HTTP/1.1 201 Created
date: Thu, 19 Nov 2026 06:17:03 GMT
server: uvicorn
content-length: 272
content-type: application/json

{"id":1,"source_type":"markdown","source_url":null,"title":"Durable Background Workers","content":"# Idempotent Publishing\n\nRetries happen in distributed systems. A stored post acts as the single source of truth.","created_at":"2026-11-19T06:17:03.463194","variants":[]}
```

**Generate `telegram` and `mock_x` draft variants (`id: 1`, `id: 2`)**

```bash
curl -i -X POST "http://127.0.0.1:8000/api/posts/1/generate" \
  -H "Content-Type: application/json" \
  -d '{"platforms": ["telegram", "mock_x"]}'
```

```http
HTTP/1.1 201 Created
date: Thu, 19 Nov 2026 06:18:12 GMT
server: uvicorn
content-length: 637
content-type: application/json

[{"id":1,"post_id":1,"platform":"telegram","content":"Durable Background Workers\n\nIdempotent Publishing Retries happen in distributed systems. A stored post acts as the single source of truth.\n\nFull details inside. #Engineering #Backend","status":"draft","created_at":"2026-11-19T06:18:12.324678","updated_at":"2026-11-19T06:18:12.324678"},{"id":2,"post_id":1,"platform":"mock_x","content":"Durable Background Workers: Idempotent Publishing Retries happen in distributed systems. A stored post acts as the single... #Backend #Dev","status":"draft","created_at":"2026-11-19T06:18:12.324678","updated_at":"2026-11-19T06:18:12.324678"}]
```

### AP-02 — Constraint Blocking Before Review and Edit Revalidation (`2026-11-19` & `2026-11-20`)

**Block candidate violating `mock_x` hashtag limit**

```bash
curl -i -s -X POST "http://127.0.0.1:8000/api/variants/validate-candidate" \
  -H "Content-Type: application/json" \
  -d '{"platform": "mock_x",
    "content": "Short post #one #two #three #four"}'
```

```http
HTTP/1.1 422 Unprocessable Entity
date: Thu, 19 Nov 2026 06:20:02 GMT
server: uvicorn
content-length: 93
content-type: application/json

{"detail":"Blocked variant for 'mock_x' — broken rule(s): max_hashtags (4 > 3 for mock_x)"}
```

**Reject edit that still exceeds `mock_x` hashtag limit**

```bash
curl -i -X PUT http://localhost:8000/api/variants/2 \
  -H "Content-Type: application/json" \
  -d '{"content":"Too many tags #a #b #c #d"}'
```

```http
HTTP/1.1 422 Unprocessable Entity
date: Fri, 20 Nov 2026 16:08:52 GMT
server: uvicorn
content-length: 93
content-type: application/json

{"detail":"Blocked variant for 'mock_x' — broken rule(s): max_hashtags (4 > 3 for mock_x)"}
```

**Accept compliant edit and revalidate variant `2`**

```bash
curl -i -X PUT http://localhost:8000/api/variants/2 \
  -H "Content-Type: application/json" \
  -d '{"content":"Clean concise update on scheduling guards. #Backend"}'
```

```http
HTTP/1.1 200 OK
date: Fri, 20 Nov 2026 16:09:22 GMT
server: uvicorn
content-length: 205
content-type: application/json

{"id":2,"post_id":1,"platform":"mock_x","content":"Clean concise update on scheduling guards. #Backend","status":"draft","created_at":"2026-11-19T06:18:12.324678","updated_at":"2026-11-20T16:09:22.652700"}
```

### AP-03 — Review Transitions and Unapproved Scheduling Guards (`2026-11-20`)

**Ingest Phase 3 test post (`post_id: 2`) and generate variants (`id: 3`, `id: 4`)**

```bash
curl -i -X POST http://localhost:8000/api/posts \
  -H "Content-Type: application/json" \
  -d '{"title":"Phase 3 Manual Check","markdown_content":"Testing review states and scheduling guards manually in Bash."}'
```

```http
HTTP/1.1 201 Created
date: Fri, 20 Nov 2026 16:03:57 GMT
server: uvicorn
content-length: 212
content-type: application/json

{"id":2,"source_type":"markdown","source_url":null,"title":"Phase 3 Manual Check","content":"Testing review states and scheduling guards manually in Bash.","created_at":"2026-11-20T16:03:58.207837","variants":[]}
```

```bash
curl -i -X POST http://localhost:8000/api/posts/2/generate \
  -H "Content-Type: application/json" \
  -d '{"platforms":["telegram","mock_x"]}'
```

```http
HTTP/1.1 201 Created
date: Fri, 20 Nov 2026 16:05:00 GMT
server: uvicorn
content-length: 541
content-type: application/json

[{"id":3,"post_id":2,"platform":"telegram","content":"Phase 3 Manual Check\n\nTesting review states and scheduling guards manually in Bash.\n\nFull details inside. #Engineering #Backend","status":"draft","created_at":"2026-11-20T16:05:00.102891","updated_at":"2026-11-20T16:05:00.102891"},{"id":4,"post_id":2,"platform":"mock_x","content":"Phase 3 Manual Check: Testing review states and scheduling guards manually in Bash. #Backend #Dev","status":"draft","created_at":"2026-11-20T16:05:00.102891","updated_at":"2026-11-20T16:05:00.102891"}]
```

**Block scheduling while variant `2` is still `draft`**

```bash
curl -i -X POST http://localhost:8000/api/variants/2/schedule \
  -H "Content-Type: application/json" \
  -d '{"scheduled_at":"2026-11-21T12:00:00Z"}'
```

```http
HTTP/1.1 400 Bad Request
date: Fri, 20 Nov 2026 16:06:54 GMT
server: uvicorn
content-length: 101
content-type: application/json

{"detail":"Cannot schedule variant in 'draft' status. Variant must be 'approved' before scheduling."}
```

**Transition variant `2` to `rejected`**

```bash
curl -i -X POST http://localhost:8000/api/variants/2/reject
```

```http
HTTP/1.1 200 OK
date: Fri, 20 Nov 2026 16:10:17 GMT
server: uvicorn
content-length: 208
content-type: application/json

{"id":2,"post_id":1,"platform":"mock_x","content":"Clean concise update on scheduling guards. #Backend","status":"rejected","created_at":"2026-11-19T06:18:12.324678","updated_at":"2026-11-20T16:10:18.881704"}
```

**Block scheduling while variant `2` is `rejected`**

```bash
curl -i -X POST http://localhost:8000/api/variants/2/schedule \
  -H "Content-Type: application/json" \
  -d '{"scheduled_at":"2026-11-20T16:12:00Z"}'
```

```http
HTTP/1.1 400 Bad Request
date: Fri, 20 Nov 2026 16:11:31 GMT
server: uvicorn
content-length: 104
content-type: application/json

{"detail":"Cannot schedule variant in 'rejected' status. Variant must be 'approved' before scheduling."}
```

**Approve variant `3` (`post_id: 2`)**

```bash
curl -i -X POST http://localhost:8000/api/variants/3/approve
```

```http
HTTP/1.1 200 OK
date: Fri, 20 Nov 2026 16:12:22 GMT
server: uvicorn
content-length: 290
content-type: application/json

{"id":3,"post_id":2,"platform":"telegram","content":"Phase 3 Manual Check\n\nTesting review states and scheduling guards manually in Bash.\n\nFull details inside. #Engineering #Backend","status":"approved","created_at":"2026-11-20T16:05:00.102891","updated_at":"2026-11-20T16:12:22.434315"}
```

**Schedule approved variant `3` with deterministic idempotency key**

```bash
curl -i -X POST http://localhost:8000/api/variants/3/schedule \
  -H "Content-Type: application/json" \
  -d '{"scheduled_at":"2026-11-20T16:23:00Z"}'
```

```http
HTTP/1.1 201 Created
date: Fri, 20 Nov 2026 16:13:22 GMT
server: uvicorn
content-length: 142
content-type: application/json

{"id":1,"variant_id":3,"scheduled_at":"2026-11-20T16:23:00","idempotency_key":"variant-3-slot-2026-11-20T16:23:00+00:00","status":"scheduled"}
```

### Automated Test Suite (`2026-11-21`)

```bash
PYTHONPATH=. python -m pytest -v
```

```plaintext
=============================================================== test session starts ===============================================================
platform win32 -- Python 3.12.14, pytest-9.1.1, pluggy-1.6.0 -- P:\anaconda3\envs\socialstudio\python.exe
cachedir: .pytest_cache
rootdir: P:\flyrank-capstone-social-studio
plugins: anyio-4.15.1
collected 3 items                                                                                                                                  

tests/test_phase2.py::test_phase2_ingestion_generation_and_validation PASSED                                                                 [ 33%]
tests/test_phase3.py::test_unapproved_draft_and_rejected_variants_cannot_be_scheduled PASSED                                                 [ 66%]
tests/test_phase3.py::test_edit_revalidates_and_approved_variant_can_be_scheduled PASSED                                                     [100%]

================================================================ warnings summary =================================================================
..\anaconda3\envs\socialstudio\Lib\site-packages\fastapi\testclient.py:1
  P:\anaconda3\envs\socialstudio\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

tests/test_phase2.py::test_phase2_ingestion_generation_and_validation
tests/test_phase3.py::test_edit_revalidates_and_approved_variant_can_be_scheduled
  P:\anaconda3\envs\socialstudio\Lib\site-packages\fastapi\telemetry\_api.py:240: StarletteDeprecationWarning: 'HTTP_422_UNPROCESSABLE_ENTITY' is deprecated. Use 'HTTP_422_UNPROCESSABLE_CONTENT' instead.
    return function(**arguments)

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
========================================================== 3 passed, 3 warnings in 1.95s ==========================================================
```

## Additional Verification

The following areas will also be verified as the corresponding functionality is implemented:

- Real Telegram adapter delivery and mock X/LinkedIn local preview persistence (`AP-04`, `AP-06`).
- Persistent scheduling, publication-attempt history, worker crash/restart recovery, and duplicate protection (`AP-05`).
- Secret handling and exclusion of credentials from Git.
- Reproducible setup and seed workflow instructions (`python -m app.seed`).

## Evidence Policy

Only observed results from executed tests or verifiable application behavior are marked as passed. Untested requirements remain pending. Failed tests and known limitations will be recorded accurately.