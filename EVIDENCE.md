# Acceptance Evidence

This document tracks verification of the Social Media Studio requirements. Results are recorded only from actual implementation, representative manual API transcripts, and automated test execution.

**Current status:** Phases 1–4 (design and repository setup, database layer and ORM models, post ingestion, multi-platform variant generation, constraint validation, variant review workflow with edit revalidation, scheduling guards on unapproved variants, publisher adapters, idempotent publish execution, publish history endpoints, and `PYTHONPATH=. python -m pytest -v` coverage in `tests/test_phase2.py`, `tests/test_phase3.py`, and `tests/test_phase4.py`) are implemented and committed; acceptance probes `AP-01`–`AP-04` and `AP-06` are marked passed, while automated due-time scheduling, worker crash/restart recovery, duplicate protection under restarts, and remaining acceptance probe `AP-05` remain pending Phase 5.

## Acceptance Probes

|   ID  |                                 Requirement                                  |             Verification evidence             | Status  |
|-------|------------------------------------------------------------------------------|-----------------------------------------------|---------|
| AP-01 | Ingest a source post and generate valid variants for at least two platforms. | Verified via `POST /api/posts` and `POST /api/posts/1/generate` (`201`/JSON response producing distinct `telegram` and `mock_x` `draft` variants from the stored post) and `tests/test_phase2.py::test_phase2_ingestion_generation_and_validation` (`PASSED`).                                                                       | Passed  |
| AP-02 | Reject invalid content before review and identify the violated constraint.   | Verified via `POST /api/variants/validate-candidate` (`422 Unprocessable Entity` naming `max_hashtags`), `PUT /api/variants/2` edit revalidation (`422 Unprocessable Entity` naming `max_hashtags`), and `tests/test_phase2.py::test_phase2_ingestion_generation_and_validation` (`max_hashtags` and `max_length`) + `tests/test_phase3.py::test_edit_revalidates_and_approved_variant_can_be_scheduled` (`PASSED`).                                                           | Passed  |
| AP-03 | Prevent scheduling of an unapproved variant.                                 | Verified via `POST /api/variants/2/schedule` returning `400 Bad Request` for both `draft` and `rejected` variants, `POST /api/variants/3/schedule` returning `201 Created` after `POST /api/variants/3/approve`, and `tests/test_phase3.py::test_unapproved_draft_and_rejected_variants_cannot_be_scheduled` (`PASSED`).                      | Passed  |
| AP-04 | Publish an approved variant through the real Telegram adapter.               | Verified via `POST /api/posts/5/generate` (`variant_id: 9` for `telegram`, `variant_id: 10` for `mock_x`, `post_id: 5`), `POST /api/variants/9/approve` (`variant_id: 9`, `post_id: 5`), `POST /api/variants/9/schedule` (`slot_id: 3`, `variant_id: 9`,`post_id: 5`), `POST /api/schedules/3/publish` returning `200 OK` (`"status": "published"`, `"external_id": "9"`, `"attempt_id": 2`, `"idempotent_replay": false`, `"preview": "VyaparSathi README Raw\n\n..."`), repeated call returning `"idempotent_replay": true`, `GET /api/publish-history?schedule_slot_id=3` returning `"status": "success"` (`id: 2`, `"platform": "telegram"`), and `tests/test_phase4.py::test_idempotent_publish_replay_and_history` (`PASSED`); automatic due-time scheduler execution completes in Phase 5.                                                                                                                                     | Passed  |
| AP-05 | Restart processing and verify recovery and duplicate protection.             | Pending Phase 5 implementation; will record worker restart test output, automated due-time scheduling, worker crash/restart recovery, and duplicate protection under restarts once durable scheduling and worker recovery are implemented.                                                                                        | Pending |
| AP-06 | Switch to the mock X publisher without changing campaign business logic.     | Verified via `POST /api/posts/5/generate` (`variant_id: 11` for `mock_x`, `variant_id: 12` for `mock_linkedin`, `post_id: 5`), `POST /api/variants/11/approve` (`variant_id: 11`, `post_id: 5`), `POST /api/variants/11/schedule` (`slot_id: 4`, `variant_id: 11`, `post_id: 5`), `POST /api/schedules/4/publish` returning `200 OK` (`"status": "published"`, `"external_id": "mock_x-8fe79a816a85"`, `"attempt_id": 3`, `"idempotent_replay": false`, `"preview": "[mock_x preview] ..."`), repeated call returning `"idempotent_replay": true`, `GET /api/publish-history?schedule_slot_id=4` returning `"status": "success"` (`id: 3`, `"platform": "mock_x"`), `POST /api/variants/12/approve` (`variant_id: 12`, `post_id: 5`), `POST /api/variants/12/schedule` (`slot_id: 5`, `variant_id: 12`, `post_id: 5`), `POST /api/schedules/5/publish` returning `200 OK` (`"status": "published"`, `"external_id": "mock_linkedin-b6eebc5ab0fa"`, `"attempt_id": 4`, `"idempotent_replay": false`, `"preview": "[mock_linkedin preview] ...`"), repeated call returning `"idempotent_replay": true`, `GET /api/publish-history?schedule_slot_id=5` returning `"status": "success"` (`id: 4`, `"platform": "mock_linkedin"`), and `tests/test_phase4.py::test_adapter_swap_via_env_override_without_changing_business_logic` + `tests/test_phase4.py::test_registry_resolves_registered_adapters` (`PASSED`).                                                                            | Passed  |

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

### AP-04 — Telegram Adapter Publish, Replay, and History (`2026-11-29`)

**Ingest URL source post (`post_id: 5`) and generate `telegram` and `mock_x` draft variants (`id: 9`, `id: 10`)**

```bash
curl -i -X POST "http://127.0.0.1:8000/api/posts" \
  -H "Content-Type: application/json" \
  -d '{"title":"VyaparSathi README Raw","source_url":"https://raw.githubusercontent.com/Arghachakraborty05/VyaparSathi-Street-Vendor-Digitalization-Agent/main/README.md"}'
```

```http
HTTP/1.1 201 Created
date: Sun, 29 Nov 2026 14:30:30 GMT
server: uvicorn
content-length: 8352
content-type: application/json

{"id":5,"source_type":"url","source_url":"https://raw.githubusercontent.com/Arghachakraborty05/VyaparSathi-Street-Vendor-Digitalization-Agent/main/README.md","title":"VyaparSathi README Raw","content":"# 🛒 Street Vendor Digitalization Agent > **Problem Statement #29** — RAG-powered AI assistant that helps Indian street vendors and micro-entrepreneurs go digital, access government schemes, and grow their hyperlocal business. [![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)](https://python.org) [![Streamlit](https://img.shields.io/badge/Streamlit-1.35%2B-FF4B4B?logo=streamlit)](https://streamlit.io) [![IBM watsonx.ai](https://img.shields.io/badge/IBM-watsonx.ai-0f62fe?logo=ibm)](https://www.ibm.com/products/watsonx-ai) [![LangChain](https://img.shields.io/badge/LangChain-0.2%2B-1c6b48)](https://python.langchain.com) [![FAISS](https://img.shields.io/badge/FAISS-Vector%20Search-orange)](https://faiss.ai) --- 🌐 **Live Application URL:** [https://vyaparsathi-street-vendor-digitalization-agent.streamlit.app/](https://vyaparsathi-street-vendor-digitalization-agent.streamlit.app/) --- ## 🧩 What It Does A vendor simply says **\"I sell fruit in Pune's Camp area\"** and the agent instantly provides: - 📋 **PM SVANidhi Loan guidance** — ₹15k / ₹25k / ₹50k collateral-free working capital loans - 📱 **UPI & QR Code setup** — step-by-step guide for Google Pay, PhonePe, Paytm, BharatPe - 💰 **7% Interest Subsidy** — eligibility, claim process, and quarterly credit details - 🌐 **Local SEO & Digital Marketing** — online listing platforms, WhatsApp Business tips - 🧾 **Government Scheme eligibility** — Certificate of Vending, Udyami Mitra, MSME onboarding - 🗣️ **Multilingual** — auto-detects and responds in English, Hindi, Bengali, Marathi, Odia, Tamil, or any Indian language --- ## 🏗️ Architecture ``` User Query (any language) │ ▼ ┌──────────────────────────────────┐ │ Streamlit Chat UI │ ← Dark theme, quick-prompt buttons, sidebar └───────────────┬──────────────────┘ │ ▼ ┌──────────────────────────────────┐ │ LangChain RAG Pipeline │ │ │ │ 1. DirectoryLoader (.txt files) │ ← data/ folder, UTF-8 │ 2. RecursiveCharacterSplitter │ ← chunk_size=400, overlap=40 │ 3. HuggingFace Embeddings │ ← all-MiniLM-L6-v2 (local, CPU) │ 4. FAISS Vector Store │ ← top-k=2 similarity search │ 5. Prompt Builder │ ← system rules + vendor context + chunks └───────────────┬──────────────────┘ │ ▼ ┌──────────────────────────────────┐ │ IBM watsonx.ai │ │ ibm/granite-4-h-small │ ← primary (Granite 4.0, instruct-tuned) │ ibm/granite-3-1-8b-base │ ← automatic fallback └──────────────────────────────────┘ ``` --- ## 📁 Project Structure ``` street-vendor-digitalization-agent/ ├── app.py # Main Streamlit application ├── requirements.txt # Python dependencies ├── .env # Your credentials (git-ignored) ├── .env.example # Credential template to share/commit ├── .gitignore # Ignores .env, venv/, __pycache__, .faiss ├── README.md # This file └── data/ ├── PM_SVANidhi_knowledge.txt # PM SVANidhi scheme knowledge base └── UPI_setup.txt # UPI & QR code setup guide ``` --- ## ⚡ Quick Start ### 1. Clone / Download ```bash git clone cd street-vendor-digitalization-agent ``` ### 2. Create & Activate Virtual Environment ```bash # Windows python -m venv venv venv\\Scripts\\activate # macOS / Linux python -m venv venv source venv/bin/activate ``` ### 3. Install Dependencies ```bash pip install -r requirements.txt ``` ### 4. Configure IBM watsonx Credentials ```bash cp .env.example .env # then open .env and fill in the three values ``` ```env WATSONX_APIKEY=your_ibm_cloud_api_key_here PROJECT_ID=your_watsonx_project_id_here WATSONX_URL=https://us-south.ml.cloud.ibm.com ``` | Variable | Where to get it | |---|---| | `WATSONX_APIKEY` | [IBM Cloud → IAM → API Keys](https://cloud.ibm.com/iam/apikeys) | | `PROJECT_ID` | [watsonx.ai Studio](https://dataplatform.cloud.ibm.com/) → Your Project → Manage → General | | `WATSONX_URL` | `https://us-south.ml.cloud.ibm.com` for US South (IBM Cloud Lite default) | ### 5. Run the App ```bash streamlit run app.py ``` Opens at **http://localhost:8501**. --- ## 🖥️ UI Features | Feature | Description | |---|---| | **Welcome Screen** | Namaste greeting shown when chat history is empty | | **Quick-Prompt Buttons** | 6 one-click prompts for the most common vendor queries | | **Sidebar Context** | Optional Business Category + Vending Location fed into the prompt | | **Source Expander** | Every AI answer shows the 2 retrieved knowledge-base snippets | | **Clear History** | One-click reset button in the sidebar | | **Always-visible Sidebar** | No collapse/expand — sidebar stays open permanently | | **Multilingual** | Auto-detects input language; responds in the same language | --- ## 🤖 IBM Granite Model Configuration The app uses a **prioritized fallback loop** — it tries each model in order and returns the first one that initializes successfully for your region and project. ### Model Priority | Priority | Model ID | Type | Region | |---|---|---|---| | 1st (primary) | `ibm/granite-4-h-small` | Granite 4.0 Hercules Small — instruct-tuned | us-south Lite ✓ | | 2nd (fallback) | `ibm/granite-3-1-8b-base` | Granite 3.1 8B base | us-south Lite ✓ | ### Generation Parameters | Parameter | Value | Purpose | |---|---|---| | `DECODING_METHOD` | `SAMPLE` | Nucleus sampling for natural multilingual fluency | | `MAX_NEW_TOKENS` | `500` | Sufficient headroom for detailed Hindi/Bengali responses | | `MIN_NEW_TOKENS` | `20` | Prevents empty or single-word replies | | `TEMPERATURE` | `0.3` | Controlled variation — factual but not robotic | | `TOP_P` | `0.9` | Nucleus sampling threshold | | `REPETITION_PENALTY` | `1.1` | Reduces looping phrases common in low-resource language outputs | > **Zero token waste:** `WatsonxLLM` is initialized lazily — no test prompts are sent at startup. Tokens are consumed only when a user submits a query. --- ## 📚 Knowledge Base The agent retrieves answers from two local `.txt` files in `data/`, chunked at `size=400 / overlap=40` and indexed into a FAISS vector store: | File | Contents | |---|---| | `PM_SVANidhi_knowledge.txt` | Loan tranches (₹15k/₹25k/₹50k), 7% interest subsidy, credit guarantee (CGTMSE), RuPay card, digital cashbacks, eligibility criteria, Lok Kalyan Melas, SVANidhi se Samriddhi, FSSAI convergence | | `UPI_setup.txt` | Step-by-step UPI QR code setup via Google Pay Business, PhonePe Business, Paytm for Business, BharatPe | To extend the knowledge base, add any `.txt` file to `data/` and restart the app — the FAISS index rebuilds automatically via `@st.cache_resource`. --- ## 🛠️ Tech Stack | Layer | Technology | Version | |---|---|---| | **Frontend** | Streamlit | `>=1.35.0` | | **RAG Framework** | LangChain + LangChain Community | `>=0.2.0` | | **Vector Store** | FAISS CPU | `>=1.8.0` | | **Embeddings** | `sentence-transformers/all-MiniLM-L6-v2` (local, CPU) | `>=3.0.0` | | **LLM** | IBM Granite via `langchain-ibm` + `ibm-watsonx-ai` | `>=0.1.7` / `>=0.2.6` | | **Env Management** | `python-dotenv` | `>=1.0.0` | --- ## 🔒 Security Notes - `.env` is in `.gitignore` — API keys are never committed to version control. - Only `.env.example` (with placeholder values) is tracked by git. - Credentials are read at runtime via `python-dotenv`; no secrets are hardcoded. --- ## 📜 License & Acknowledgments Created as part of the **IBM SkillsBuild University Engagements Internship on AI and IBM Bob** (Edunet Foundation / AICTE) — **Problem Statement #29: Street Vendor Digitalization Agent**. Platform services and foundation model usage are governed by IBM watsonx.ai terms of service.","created_at":"2026-11-29T14:30:31.951805","variants":[]}
```

```bash
curl -i -X POST "http://127.0.0.1:8000/api/posts/5/generate" \
  -H "Content-Type: application/json" \
  -d '{"platforms":["telegram","mock_x"]}'
```

```http
HTTP/1.1 201 Created
date: Sun, 29 Nov 2026 14:32:27 GMT
server: uvicorn
content-length: 688
content-type: application/json

[{"id":9,"post_id":5,"platform":"telegram","content":"VyaparSathi README Raw\n\n🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps Indian street vendors and micro entrepreneurs go digital,...\n\nFull details inside. #Engineering #Backend","status":"draft","created_at":"2026-11-29T14:32:28.956469","updated_at":"2026-11-29T14:32:28.956469"},{"id":10,"post_id":5,"platform":"mock_x","content":"VyaparSathi README Raw: 🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps... #Backend #Dev","status":"draft","created_at":"2026-11-29T14:32:28.956469","updated_at":"2026-11-29T14:32:28.956469"}]
```

**Approve `telegram` variant `9` (`post_id: 5`) and schedule slot `3`**

```bash
curl -i -X POST "http://127.0.0.1:8000/api/variants/9/approve"
```
```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 14:34:51 GMT
server: uvicorn
content-length: 392
content-type: application/json

{"id":9,"post_id":5,"platform":"telegram","content":"VyaparSathi README Raw\n\n🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps Indian street vendors and micro entrepreneurs go digital,...\n\nFull details inside. #Engineering #Backend","status":"approved","created_at":"2026-11-29T14:32:28.956469","updated_at":"2026-11-29T14:34:51.849841"}
```

```bash
curl -i -X POST "http://127.0.0.1:8000/api/variants/9/schedule" \
  -H "Content-Type: application/json" \
  -d '{"scheduled_at":"2026-11-29T20:15:00+05:30"}'
```

```http
HTTP/1.1 201 Created
date: Sun, 29 Nov 2026 14:36:06 GMT
server: uvicorn
content-length: 142
content-type: application/json

{"id":3,"variant_id":9,"scheduled_at":"2026-11-29T14:45:00","idempotency_key":"variant-9-slot-2026-11-29T14:45:00+00:00","status":"scheduled"}
```

**Publish slot `3` via Telegram adapter (`external_id: "9"`), verify idempotent replay, and inspect publish history**

```bash
curl -i -X POST "http://127.0.0.1:8000/api/schedules/3/publish"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 14:38:32 GMT
server: uvicorn
content-length: 431
content-type: application/json

{"idempotent_replay":false,"status":"published","attempt_id":2,"external_id":"9","platform":"telegram","idempotency_key":"variant-9-slot-2026-11-29T14:45:00+00:00","preview":"VyaparSathi README Raw\n\n🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps Indian street vendors and micro entrepreneurs go digital,...\n\nFull details inside. #Engineering #Backend","error_message":null}
```

```bash
curl -i -X POST "http://127.0.0.1:8000/api/schedules/3/publish"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 14:39:38 GMT
server: uvicorn
content-length: 199
content-type: application/json

{"idempotent_replay":true,"status":"published","attempt_id":2,"external_id":"9","platform":"telegram","idempotency_key":"variant-9-slot-2026-11-29T14:45:00+00:00","preview":null,"error_message":null}
```

```bash
curl -i -X GET "http://127.0.0.1:8000/api/publish-history?schedule_slot_id=3"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 14:41:53 GMT
server: uvicorn
content-length: 231
content-type: application/json

[{"id":2,"variant_id":9,"schedule_slot_id":3,"platform":"telegram","idempotency_key":"variant-9-slot-2026-11-29T14:45:00+00:00","attempted_at":"2026-11-29T14:38:49.094139","status":"success","external_id":"9","error_message":null}]
```

### AP-06 — Mock X and Mock LinkedIn Adapter Publish, Replay, and History (`2026-11-29`)

**Generate `mock_x` (`id: 11`) and `mock_linkedin` (`id: 12`) draft variants from stored `post_id: 5`**

```bash
curl -i -X POST "http://127.0.0.1:8000/api/posts/5/generate" \
  -H "Content-Type: application/json" \
  -d '{"platforms":["mock_x","mock_linkedin"]}'
```

```http
HTTP/1.1 201 Created
date: Sun, 29 Nov 2026 15:51:23 GMT
server: uvicorn
content-length: 741
content-type: application/json

[{"id":11,"post_id":5,"platform":"mock_x","content":"VyaparSathi README Raw: 🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps... #Backend #Dev","status":"draft","created_at":"2026-11-29T15:51:23.869266","updated_at":"2026-11-29T15:51:23.869266"},{"id":12,"post_id":5,"platform":"mock_linkedin","content":"VyaparSathi README Raw\n\n🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps Indian street vendors and micro entrepreneurs go digital,...\n\nWhat are your thoughts on applying this in production? #SoftwareEngineering #Architecture","status":"draft","created_at":"2026-11-29T15:51:23.869266","updated_at":"2026-11-29T15:51:23.869266"}]
```

**Approve `mock_x` variant `11` (`post_id: 5`) and schedule slot `4`**

```bash
curl -i -X POST "http://127.0.0.1:8000/api/variants/11/approve"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 15:52:02 GMT
server: uvicorn
content-length: 299
content-type: application/json

{"id":11,"post_id":5,"platform":"mock_x","content":"VyaparSathi README Raw: 🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps... #Backend #Dev","status":"approved","created_at":"2026-11-29T15:51:23.869266","updated_at":"2026-11-29T15:52:02.923831"}
```

```bash
curl -i -X POST "http://127.0.0.1:8000/api/variants/11/schedule" \
  -H "Content-Type: application/json" \
  -d '{"scheduled_at":"2026-11-29T21:30:00+05:30"}'
```

```http
HTTP/1.1 201 Created
date: Sun, 29 Nov 2026 15:52:12 GMT
server: uvicorn
content-length: 144
content-type: application/json

{"id":4,"variant_id":11,"scheduled_at":"2026-11-29T16:00:00","idempotency_key":"variant-11-slot-2026-11-29T16:00:00+00:00","status":"scheduled"}
```

**Publish slot `4` via `MockXPublisher` (`external_id: "mock_x-8fe79a816a85"`), verify idempotent replay, and inspect publish history**

```bash
curl -i -X POST "http://127.0.0.1:8000/api/schedules/4/publish"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 15:53:02 GMT
server: uvicorn
content-length: 373
content-type: application/json

{"idempotent_replay":false,"status":"published","attempt_id":3,"external_id":"mock_x-8fe79a816a85","platform":"mock_x","idempotency_key":"variant-11-slot-2026-11-29T16:00:00+00:00","preview":"[mock_x preview] VyaparSathi README Raw: 🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps... #Backend #Dev","error_message":null}
```

```bash
curl -i -X POST "http://127.0.0.1:8000/api/schedules/4/publish"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 15:53:12 GMT
server: uvicorn
content-length: 216
content-type: application/json

{"idempotent_replay":true,"status":"published","attempt_id":3,"external_id":"mock_x-8fe79a816a85","platform":"mock_x","idempotency_key":"variant-11-slot-2026-11-29T16:00:00+00:00","preview":null,"error_message":null}
```

```bash
curl -i -X GET "http://127.0.0.1:8000/api/publish-history?schedule_slot_id=4"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 15:53:20 GMT
server: uvicorn
content-length: 249
content-type: application/json

[{"id":3,"variant_id":11,"schedule_slot_id":4,"platform":"mock_x","idempotency_key":"variant-11-slot-2026-11-29T16:00:00+00:00","attempted_at":"2026-11-29T15:53:03.386645","status":"success","external_id":"mock_x-8fe79a816a85","error_message":null}]
```

**Approve `mock_linkedin` variant `12` (`post_id: 5`), schedule slot `5`, publish via `MockLinkedInPublisher`, and verify replay and history**

```bash
curl -i -X POST "http://127.0.0.1:8000/api/variants/12/approve"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 15:53:30 GMT
server: uvicorn
content-length: 445
content-type: application/json

{"id":12,"post_id":5,"platform":"mock_linkedin","content":"VyaparSathi README Raw\n\n🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps Indian street vendors and micro entrepreneurs go digital,...\n\nWhat are your thoughts on applying this in production? #SoftwareEngineering #Architecture","status":"approved","created_at":"2026-11-29T15:51:23.869266","updated_at":"2026-11-29T15:53:31.033400"}
```

```bash
curl -i -X POST "http://127.0.0.1:8000/api/variants/12/schedule" \
  -H "Content-Type: application/json" \
  -d '{"scheduled_at":"2026-11-29T21:35:00+05:30"}'
```

```http
HTTP/1.1 201 Created
date: Sun, 29 Nov 2026 15:53:43 GMT
server: uvicorn
content-length: 144
content-type: application/json

{"id":5,"variant_id":12,"scheduled_at":"2026-11-29T16:05:00","idempotency_key":"variant-12-slot-2026-11-29T16:05:00+00:00","status":"scheduled"}
```

```bash
curl -i -X POST "http://127.0.0.1:8000/api/schedules/5/publish"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 15:54:37 GMT
server: uvicorn
content-length: 533
content-type: application/json

{"idempotent_replay":false,"status":"published","attempt_id":4,"external_id":"mock_linkedin-b6eebc5ab0fa","platform":"mock_linkedin","idempotency_key":"variant-12-slot-2026-11-29T16:05:00+00:00","preview":"[mock_linkedin preview] VyaparSathi README Raw\n\n🛒 Street Vendor Digitalization Agent Problem Statement 29 — RAG powered AI assistant that helps Indian street vendors and micro entrepreneurs go digital,...\n\nWhat are your thoughts on applying this in production? #SoftwareEngineering #Architecture","error_message":null}
```

```bash
curl -i -X POST "http://127.0.0.1:8000/api/schedules/5/publish"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 15:54:47 GMT
server: uvicorn
content-length: 230
content-type: application/json

{"idempotent_replay":true,"status":"published","attempt_id":4,"external_id":"mock_linkedin-b6eebc5ab0fa","platform":"mock_linkedin","idempotency_key":"variant-12-slot-2026-11-29T16:05:00+00:00","preview":null,"error_message":null}
```

```bash
curl -i -X GET "http://127.0.0.1:8000/api/publish-history?schedule_slot_id=5"
```

```http
HTTP/1.1 200 OK
date: Sun, 29 Nov 2026 15:54:58 GMT
server: uvicorn
content-length: 263
content-type: application/json

[{"id":4,"variant_id":12,"schedule_slot_id":5,"platform":"mock_linkedin","idempotency_key":"variant-12-slot-2026-11-29T16:05:00+00:00","attempted_at":"2026-11-29T15:54:38.259351","status":"success","external_id":"mock_linkedin-b6eebc5ab0fa","error_message":null}]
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

### Automated Test Suite (`2026-11-30`)

```bash
PYTHONPATH=. python -m pytest -v
```

```plaintext
=============================================================== test session starts ===============================================================
platform win32 -- Python 3.12.14, pytest-9.1.1, pluggy-1.6.0 -- P:\anaconda3\envs\socialstudio\python.exe
cachedir: .pytest_cache
rootdir: P:\flyrank-capstone-social-studio
plugins: anyio-4.15.1
collected 9 items                                                                                                                                  

tests/test_phase2.py::test_phase2_ingestion_generation_and_validation PASSED                                                                 [ 11%]
tests/test_phase3.py::test_unapproved_draft_and_rejected_variants_cannot_be_scheduled PASSED                                                 [ 22%]
tests/test_phase3.py::test_edit_revalidates_and_approved_variant_can_be_scheduled PASSED                                                     [ 33%]
tests/test_phase4.py::test_duplicate_idempotency_key_scheduling_creates_single_slot PASSED                                                   [ 44%]
tests/test_phase4.py::test_idempotent_publish_replay_and_history PASSED                                                                      [ 55%]
tests/test_phase4.py::test_adapter_swap_via_env_override_without_changing_business_logic PASSED                                              [ 66%]
tests/test_phase4.py::test_publish_failure_records_failed_attempt_and_allows_retry PASSED                                                    [ 77%]
tests/test_phase4.py::test_registry_resolves_registered_adapters PASSED                                                                      [ 88%]
tests/test_phase4.py::test_same_variant_and_same_timestamp_scheduled_twice_is_idempotent PASSED                                              [100%]

================================================================ warnings summary =================================================================
..\anaconda3\envs\socialstudio\Lib\site-packages\fastapi\testclient.py:1
  P:\anaconda3\envs\socialstudio\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

tests/test_phase2.py::test_phase2_ingestion_generation_and_validation
tests/test_phase3.py::test_edit_revalidates_and_approved_variant_can_be_scheduled
  P:\anaconda3\envs\socialstudio\Lib\site-packages\fastapi\telemetry\_api.py:240: StarletteDeprecationWarning: 'HTTP_422_UNPROCESSABLE_ENTITY' is deprecated. Use 'HTTP_422_UNPROCESSABLE_CONTENT' instead.
    return function(**arguments)

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
========================================================== 9 passed, 3 warnings in 2.56s ==========================================================
```

## Additional Verification

The following areas will also be verified as the corresponding functionality or checks are completed:

- Automated due-time scheduling, worker crash/restart recovery, and duplicate protection under restarts (`AP-05`).
- Secret handling and exclusion of credentials from Git.
- Reproducible setup and seed workflow instructions (`python -m app.seed`).

## Evidence Policy

Only observed results from executed tests or verifiable application behavior are marked as passed. Untested requirements remain pending. Failed tests and known limitations will be recorded accurately.