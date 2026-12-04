# Social Media Studio

A backend-focused social media campaign system that turns one stored blog post into platform-specific social media variants, validates platform constraints, supports human review, schedules approved variants, and publishes through interchangeable social publisher adapters.

> **Implementation status:** Phase 1 (design and repository setup), Phase 2 (database layer, core ORM models, post ingestion, multi-platform variant generation, constraint validation, and `tests/test_phase2.py`), Phase 3 (review workflow transitions with edit revalidation, scheduling guards on unapproved variants, and `tests/test_phase3.py`), and Phase 4 (publisher adapters, registry, idempotent publish execution, publish-history endpoints, and `tests/test_phase4.py`) are completed and committed, with acceptance probes `AP-01`–`AP-04` and `AP-06` marked passed in `EVIDENCE.md`. Automated due-time scheduling, worker crash/restart recovery, duplicate protection under restarts, and remaining acceptance evidence (`AP-05`) are being implemented in Phase 5. This README distinguishes planned behavior from behavior that has actually been implemented and verified.

## Project goals

The project demonstrates the core backend engineering requirements in the FlyRank Backend AI Engineering capstone:

- Source ingestion and persistence, with the stored post as the single source of truth.
- Platform-specific content variants and application-enforced constraints.
- Human review, including edit, approve, and reject actions.
- A common `SocialPublisher` interface with a real Telegram adapter and mock X/LinkedIn adapters.
- Idempotent scheduling and publication processing.
- Durable scheduling and recovery after a worker restart.
- Persistent publish-attempt history and evidence for the required acceptance probes.
- Safe handling of credentials and a clear record of AI assistance in `BUILDLOG.md`.

See [`DESIGN.md`](DESIGN.md) for the full architecture, data model, API surface, reliability approach, and acceptance mapping.

## End-to-end workflow

```text
      Blog post URL or pasted Markdown
                    |
                    v
             Ingest and store
                    |
                    v
            Stored source post
                    |
                    v
            Generate variants
                    |
                    v
           Validate constraints
                    |
                    v
               Human review
                /        \
            Approved    Rejected
               |
               v
        Durable scheduler
               |
               v
    SocialPublisher interface
       /       |         \
 Telegram    Mock X     Mock LinkedIn
  (real)  (local only)  (local only)
       \       |        /
               v
        Publish history
```

All generation uses the stored source post. Invalid content is blocked before review. Only approved variants may be scheduled. Publisher-specific API calls belong in adapters, not in campaign or scheduling business logic.

## Initial platform constraint profiles

The application enforces configured platform rules in `app/services/constraints.py` rather than relying on documentation alone.

| Platform | Maximum content length | Intended tone | Maximum hashtags |                         Publishing mode                           |
|----------|------------------------|---------------|------------------|-------------------------------------------------------------------|
| Telegram |     4096 characters    |  Informative  |        5         | Real Telegram Bot API target owned/controlled by the project user |
|    X     |      280 characters    |    Concise    |        3         |             Mock only (`mock_x`); no real X publishing              |
| LinkedIn |     3000 characters    |  Professional |        5         |      Mock only (`mock_linkedin`); no real LinkedIn publishing       |

The implementation uses deterministic templates and testable structural checks for tone. It does not claim perfect human-level tone classification. A failed validation identifies the specific rule that was broken, such as maximum length (`max_length`), hashtag count (`max_hashtags`), or a configured tone-structure rule. Editing a variant must trigger validation again.

## Architecture and design

### Publisher contract

The shared publisher contract is designed around the following method:

```python
class SocialPublisher(ABC):
    @abstractmethod
    def publish(self, content: str, idempotency_key: str) -> dict:
        raise NotImplementedError
```

The application calls the interface through a publisher registry. `TelegramPublisher` performs real publishing to a configured Telegram target. `MockXPublisher` and `MockLinkedInPublisher` persist local mock results and previews without contacting those platforms. Switching the configured adapter does not require changing campaign, review, or scheduling business logic.

### Persistent records

|      Record      |                                            Purpose                                                |
|------------------|---------------------------------------------------------------------------------------------------|
|      `Post`      |     Stores source type, source URL when applicable, stored source content, and creation time.     |
|     `Variant`    |                  Stores platform-specific content and review/publication status.                  |
|  `ScheduleSlot`  |          Stores the scheduled time, state, and unique idempotency key for a variant/slot.         |
| `PublishAttempt` | Records attempts, outcome, error information, and external or mock publication ID when available. |

SQLite and SQLAlchemy persist application data (`app/database.py`, `app/models.py`). APScheduler with a persistent job store will preserve scheduled work across restarts. Schedule timestamps use a consistent UTC convention, and the normalized schedule time is used when deriving an idempotency key.

### Review and scheduling rules

- A newly generated valid variant starts as `draft`.
- A person can edit, approve, or reject a variant.
- Edited content is validated again.
- Only a valid, approved variant can be scheduled.
- Scheduling a draft or rejected variant must return a 4xx response with a clear explanation.
- Successful publication updates the variant and creates persistent publication history.
- Reprocessing the same logical variant and schedule slot must not create a second successful publication within the application's observable state.

### Important delivery limitation

A Telegram API call and a local SQLite transaction cannot be committed as one distributed atomic operation. Telegram may accept a message immediately before the application stops, leaving the local process uncertain about the result. The project documents this boundary honestly and does not claim universal exactly-once delivery across Telegram and SQLite. Tests and evidence describe the retry guarantees actually demonstrated by the implementation.

## API surface

The API is built with FastAPI. The endpoints below define the campaign ingestion, generation, review, scheduling, and publish-history surface for the application.

| Method |                Endpoint               |                  Responsibility                   |
|--------|---------------------------------------|---------------------------------------------------|
| `POST` | `/api/posts`                          | Ingest and store a URL or pasted Markdown source. |
| `GET`  | `/api/posts`                          | List stored posts.                                |
| `GET`  | `/api/posts/{post_id}`                | Retrieve a stored source post.                    |
| `POST` | `/api/posts/{post_id}/generate`       | Generate variants from the stored source.         |
| `GET`  | `/api/posts/{post_id}/variants`       | List variants for a post.                         |
| `GET`  | `/api/variants/{variant_id}`          | Retrieve a variant.                               |
| `PUT`  | `/api/variants/{variant_id}`          | Edit content and revalidate it.                   |
| `POST` | `/api/variants/{variant_id}/approve`  | Approve a valid draft.                            |
| `POST` | `/api/variants/{variant_id}/reject`   | Reject a variant.                                 |
| `POST` | `/api/variants/{variant_id}/schedule` | Schedule an approved variant.                     |
| `GET`  | `/api/schedules`                      | List schedule slots and states.                   |
| `GET`  | `/api/publish-history`                | View publication attempts and results.            |

FastAPI's interactive API documentation is available at `/docs` when the application is running. 

## Technology stack

- Python 3.12
- FastAPI
- SQLite and SQLAlchemy
- APScheduler with a durable SQLAlchemy job store
- Requests for HTTP calls
- Pytest and Httpx for automated API testing
- Environment variables loaded from `.env`
- Telegram Bot API for real publishing
- Database-backed mock adapters for X and LinkedIn
- HTML, CSS, and vanilla JavaScript for a small demonstration interface

The project intentionally avoids PostgreSQL, Redis, Docker, React, microservices, billing, analytics, and other infrastructure that is not required for the capstone.

## Phased engineering roadmap

|               Phase             |                                  Scope                                     |     Acceptance criteria     |
|---------------------------------|----------------------------------------------------------------------------|-----------------------------|
| 1 - Design and repository setup | Public repository, environment template, ignore rules, architecture design | `DESIGN.md` baseline and clean initial Git history |
| 2 - Ingestion and generation    | Database layer, ORM models, URL/Markdown ingestion, multi-platform variant generation, and constraint enforcement | One stored post generates distinct platform variants; invalid content is blocked with a named rule |
| 3 - Review workflow             | `draft`/`approved`/`rejected` states, edit with revalidation, approve/reject endpoints, and scheduling guard | Unapproved variants cannot be scheduled; valid approved variants can be scheduled |
| 4 - Adapters and idempotency    | `SocialPublisher` interface, real Telegram adapter, mock X/LinkedIn adapters, and duplicate protection | Live Telegram delivery; idempotent repeated publication handling; and adapter swapping without business-logic changes |
| 5 - Scheduling, history, and hardening | Durable scheduler, worker restart/retry recovery, publish-attempt history, and final documentation | Worker restart recovery without duplicate app-level publication, and persisted attempt/outcome history |

Repository setup, architecture design, the database layer, post ingestion, multi-platform variant generation, constraint validation, review workflows, scheduling guards, publisher adapters, registry, idempotent publish execution, publish-history endpoints, and automated tests (`tests/test_phase2.py`, `tests/test_phase3.py`, `tests/test_phase4.py`) have been implemented, verified, and committed, with acceptance probes `AP-01`–`AP-04` and `AP-06` marked passed in `EVIDENCE.md`. Automated due-time scheduling, worker crash/restart recovery, duplicate protection under restarts, remaining acceptance probe (`AP-05`), and the sample seed workflow are being added in Phase 5. `EVIDENCE.md` tracks formal acceptance probes, and `BUILDLOG.md` records development progress and AI assistance. Planned functionality is not considered complete until fully implemented and verified.

## Setup, Installation and Testing

### Current repository state

The repository includes the design baseline, project configuration, database layer (`app/database.py`, `app/models.py`), FastAPI application entry point (`app/main.py`), Phase 2 ingestion/generation/validation modules (`app/routers/posts.py`, `app/schemas.py`, `app/services/constraints.py`, `app/services/generator.py`), Phase 3 review workflow and scheduling guard logic (`app/routers/variants.py`, `app/schemas.py`), Phase 4 publisher adapters, registry, publish service, and publish/history routes (`app/publishers/base.py`, `app/publishers/telegram.py`, `app/publishers/mocks.py`, `app/publishers/registry.py`, `app/services/publisher_service.py`, `app/routers/publish.py`, `app/schemas.py`), and automated tests (`tests/test_phase2.py`, `tests/test_phase3.py`, `tests/test_phase4.py`). Automated due-time scheduling, worker crash/restart recovery, duplicate protection under restarts, and the sample seed workflow (`python -m app.seed`) are pending in Phase 5.

### Prerequisites

> **This project was developed and tested with Python 3.12.14.**
>
> **For consistent behavior and to avoid dependency or version conflicts, Python 3.12 is recommended.**
>
> **Ensure Conda (Miniconda or Anaconda) installed — *or* have Python 3.12 pre-installed if using `venv`.**

#### 1. Clone the Repository

```bash
git clone https://github.com/Arghachakraborty05/flyrank-capstone-social-studio.git
```

Navigate to the project directory:

```bash
cd flyrank-capstone-social-studio
```

#### 2. Create a Virtual Environment

Creating a dedicated virtual environment isolates project dependencies and prevents conflicts with other Python projects. Because Python 3.12 security releases on `python.org` are published as source-only archives without standalone binary installers, using **Conda** is the easiest way to provision **Python 3.12** directly.

Choose **one** of the following methods.

**Option 1 — Using Conda (Recommended)**

Create a Conda environment with **Python 3.12:**

```bash
conda create -n socialstudio python=3.12
```

Activate the environment:

```bash
conda activate socialstudio
```

**Option 2 — Using Python `venv` (Windows, with an existing Python 3.12 installation)**

Create the virtual environment using **Python 3.12:**

```bash
py -3.12 -m venv socialstudio
```

Activate the virtual environment:

```bash
socialstudio\Scripts\activate
```

**Option 3 — Using Python `venv` (Linux / macOS, with an existing Python 3.12 installation)**

Create the virtual environment using **Python 3.12:**

```bash
python3.12 -m venv socialstudio
```

Activate the virtual environment:

```bash
source socialstudio/bin/activate
```

#### 3. Verify the Python Version

After activating the environment, verify that the expected Python interpreter **(Python 3.12)** is active:

```bash
python --version
```

Expected output (any `3.12.x` release, such as `3.12.14` or newer):

```plaintext
Python 3.12.x
```

#### 4. Install Project Dependencies

Once the `socialstudio` environment is activated, install all required packages:

```bash
pip install -r requirements.txt
```

#### 5. Configure Environment Variables

Create a local `.env` file from `.env.example` if needed:

```bash
cp .env.example .env
```

#### 6. Start the FastAPI Server

Start the application server:

```bash
uvicorn app.main:app --reload
```

The API will run at:

```plaintext
http://127.0.0.1:8000
```

Inspect interactive API documentation at:

```plaintext
http://127.0.0.1:8000/docs
```

#### 7. Run the Automated Test Suite

With the `socialstudio` environment active in your terminal, execute the verified Phase 2, Phase 3, and Phase 4 test suites (`tests/test_phase2.py`, `tests/test_phase3.py`, `tests/test_phase4.py`):

**Linux / macOS / Git Bash**

```bash
PYTHONPATH=. python -m pytest -v
```

**Windows (PowerShell)**

```powershell
$env:PYTHONPATH="."; python -m pytest -v
```

Instructions for sample data seeding (`python -m app.seed`) and remaining acceptance probe (`AP-05`) will be added as Phase 5 is implemented and verified.

## Configuration and secrets

- Keep real credentials in a local `.env` file.
- Commit only `.env.example` with safe placeholder values.
- Ensure `.env` is ignored by Git.
- Never hard-code or commit bot tokens.
- Never include credentials in screenshots, test output, or evidence transcripts.
- Error responses and logs must not disclose secret values.

A real Telegram test requires a bot token and a Telegram destination that the bot is allowed to post to. The mock X and LinkedIn adapters require no real platform credentials.

## Testing and acceptance evidence

`EVIDENCE.md` captures the actual test names, commands, outputs, API transcripts, and logs for each required probe. The evidence covers:

1. Ingesting one source and generating valid variants for the configured platforms.
2. Blocking a deliberately invalid variant and naming its broken rule.
3. Returning a clear 4xx response when scheduling an unapproved variant.
4. Scheduling an approved Telegram variant and recording the live result and external ID when available.
5. Interrupting and restarting worker processing and checking durable schedule/history state and duplicate protection.
6. Switching to `mock_x` or `mock_linkedin` and publishing through the same workflow without changing business logic.

Only results actually observed from the implementation are recorded as passing. A test that has not run or an acceptance probe that has not been demonstrated remains marked pending or failed, not described as successful.

## AI-use and build log

`BUILDLOG.md` records implementation progress, meaningful decisions, where AI assistance was used, mistakes or incorrect suggestions, and how those were checked or corrected. AI-generated code is reviewed and tested; AI use is not presented as proof that a feature works.

## Explicit non-goals

- Real publishing to X, LinkedIn, or Instagram.
- Image generation.
- Social analytics or engagement tracking.
- Follower management.
- Multi-tenant account management, billing, or payments.
- Complex authentication and authorization.
- Distributed microservices or large-scale production infrastructure.

## Documentation

- [`DESIGN.md`](DESIGN.md) - detailed architecture and phase/acceptance design.
- [`EVIDENCE.md`](EVIDENCE.md) - acceptance probes and their verification status.
- [`BUILDLOG.md`](BUILDLOG.md) - development progress, technical decisions, and AI assistance.

## License

No license has been selected yet. Unless a license is added to the repository, reuse and redistribution are not explicitly granted.
