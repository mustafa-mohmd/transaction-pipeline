# AI-Powered Transaction Processing Pipeline

A containerized, asynchronous pipeline that ingests raw transaction CSVs, cleans and validates them, flags anomalous transactions with rule-based checks, classifies uncategorised transactions with Gemini, and generates a narrative financial summary — with a React demo UI for upload and job tracking.

CSV in → cleaned, anomaly-flagged, categorised, summarised data out, queryable via a REST API.

## Table of contents

- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Quickstart](#quickstart)
- [API reference](#api-reference)
- [Processing pipeline](#processing-pipeline)
- [Data model](#data-model)
- [Project structure](#project-structure)
- [Design decisions](#design-decisions)
- [Known limitations & scaling notes](#known-limitations--scaling-notes)
- [Testing](#testing)

## Architecture

```
┌──────────────────┐      ┌──────────────────┐      ┌────────────────────┐
│  React frontend   │ ───▶ │   FastAPI API     │ ───▶ │ Redis + Celery     │
│  Upload, poll      │      │ Validate, create  │      │ broker (task queue)│
│  job status        │ ◀── │ job, return job_id │      └─────────┬──────────┘
└──────────────────┘      └──────────────────┘                ▼
        ▲                                              ┌────────────────────┐
        │  poll /status, /results                       │  Celery worker     │
        └──────────────────────────────────────────────│  runs the pipeline  │
                                                          └─────────┬──────────┘
                                                                    ▼
                                                          ┌────────────────────┐
                                                          │   PostgreSQL 15     │
                                                          │ jobs, transactions,  │
                                                          │ job_summaries        │
                                                          └────────────────────┘
```

The upload endpoint never processes a file inline. It validates headers, creates a `Job` row, enqueues a Celery task, and returns immediately with a `job_id`. A separate worker container does the actual processing and writes results back to Postgres, which keeps the HTTP request/response cycle fast regardless of file size or LLM latency. The frontend polls `/jobs/{id}/status` until the job completes, then fetches `/jobs/{id}/results`.

## Tech stack

| Layer | Technology | Why |
|---|---|---|
| API | FastAPI, async SQLAlchemy, asyncpg | Non-blocking I/O for uploads and reads under load |
| Task queue | Celery + Redis | Decouples long-running LLM/analytics work from the request cycle |
| Database | PostgreSQL 15 | Schema constraints, JSONB for merchant aggregates, cascade deletes |
| Migrations | Alembic | Schema applied automatically before API/worker start, no manual setup |
| LLM | Gemini (`gemini-2.5-flash`) via direct REST calls | Cheap, fast, batchable classification and summarisation |
| Frontend | React + Vite + TypeScript | Minimal upload / poll / results demo UI |
| Orchestration | Docker Compose | One-command spin-up of all six services with healthchecks |

## Quickstart

```bash
git clone https://github.com/mustafa-mohmd/transaction-pipeline.git
cd transaction-pipeline
cp .env.example .env
# add your GEMINI_API_KEY to .env
docker compose up --build
```

This starts PostgreSQL, Redis, runs Alembic migrations, then launches the FastAPI API, Celery worker, and demo frontend. No manual database setup is required.

- **Frontend:** http://localhost:3000
- **API docs (Swagger):** http://localhost:8000/docs

## API reference

### Upload a CSV

```bash
curl -X POST http://localhost:8000/jobs/upload \
  -F "file=@transactions.csv"
```

Required CSV columns: `txn_id, date, merchant, amount, currency, status, category, account_id, notes`. Returns `202 Accepted` with a `job_id`.

### Poll job status

```bash
curl http://localhost:8000/jobs/{job_id}/status
```

### Fetch results

```bash
curl http://localhost:8000/jobs/{job_id}/results
```

Returns the job summary, all cleaned transactions, the anomaly subset, and a category-wise spend breakdown.

### List jobs

```bash
curl "http://localhost:8000/jobs?status=completed"
```

## Processing pipeline

Each upload runs through five sequential stages inside the Celery worker:

1. **Clean & validate** — parses the CSV, normalises three possible date formats, strips currency symbols from amounts, fills missing categories with `"Uncategorised"`, auto-generates a `txn_id` where missing, and deduplicates exact-match rows.
2. **Detect anomalies** — rule-based, not ML: flags transactions over 3× the median amount for that account, and flags USD transactions at merchants pinned as domestic-only (e.g. Swiggy, IRCTC).
3. **Classify categories** — sends only the rows still marked `"Uncategorised"` to Gemini in batches of 20, with a prompt constrained to a fixed category enum and a strict JSON-only response format. Responses are validated against the allowed category set; anything malformed is marked `llm_failed` rather than trusted blindly.
4. **Generate summary** — computes totals, top merchants, and a risk level deterministically in Python first, then asks Gemini only to rewrite the narrative and risk label on top of those real numbers. Gemini never invents the totals, only the phrasing.
5. **Persist results** — bulk-inserts all transaction rows and one job summary row in a single transaction, then marks the job `completed`.

If any stage raises, the job is marked `failed` with the error message stored on the job row.

## Data model

```
jobs                 transactions              job_summaries
─────                ────────────              ─────────────
id (PK)              id (PK)                   id (PK)
filename             job_id (FK → jobs)        job_id (FK → jobs, unique)
status                txn_id                    total_spend_inr
row_count_raw         date                      total_spend_usd
row_count_clean       merchant                  top_merchants (JSONB)
created_at            amount                     anomaly_count
completed_at          currency                   narrative
error_message         status                     risk_level
                       category
                       account_id
                       notes
                       is_anomaly
                       anomaly_reason
                       llm_category
                       llm_raw_response
                       llm_failed
```

Deleting a job cascades to its transactions and summary.

## Project structure

```
app/
├── main.py              # FastAPI app factory
├── config.py             # pydantic-settings, reads .env
├── database.py           # async + sync SQLAlchemy session setup
├── models/                # SQLAlchemy ORM models (Job, Transaction, JobSummary)
├── schemas/               # Pydantic request/response schemas
├── routers/
│   └── jobs.py            # upload / status / results / list endpoints
├── pipeline/
│   ├── cleaner.py          # CSV parsing & normalisation
│   ├── anomaly.py          # rule-based anomaly detection
│   ├── llm_classifier.py   # Gemini batch classification
│   ├── llm_summary.py      # deterministic stats + Gemini narrative
│   └── gemini_client.py    # raw REST client for the Gemini API
└── worker/
    ├── celery_app.py       # Celery app config
    └── tasks.py             # process_job task, orchestrates the 5 stages

frontend/                  # React + Vite + TypeScript demo UI
alembic/                   # database migrations
tests/                     # pytest suite
docker-compose.yml          # db, redis, migration, api, worker, frontend
```

## Design decisions

- **FastAPI with async SQLAlchemy** keeps upload and read endpoints non-blocking while Postgres queries run concurrently under load.
- **Celery + Redis** gives durable background jobs and decouples slow LLM calls and analytics work from the HTTP request/response cycle.
- **PostgreSQL** was chosen for strong schema constraints, JSONB support for merchant aggregates, and cascading deletes between jobs and their child records.
- **Redis as broker** offers low-latency task dispatch with minimal operational overhead for this workload's scale.
- **Gemini 1.5/2.5 Flash via direct REST calls** is a cost-effective LLM for batch classification and narrative summaries, avoiding an SDK dependency.
- **Deterministic-first summarisation**: numeric totals and risk thresholds are computed in plain Python before the LLM is ever called, so the model only rewrites phrasing — it can't fabricate financial figures.

## Known limitations & scaling notes

The current setup runs a single Celery worker (`--concurrency=2`), makes Gemini calls sequentially per batch rather than in parallel, and uses a single PostgreSQL primary with no caching layer. To scale roughly 100×:

- Tune SQLAlchemy/asyncpg pool sizes and add PgBouncer for both API and worker connection pools.
- Run multiple Celery worker containers against the shared Redis broker, with queues partitioned by priority.
- Add PostgreSQL read replicas — route status/list/results reads to replicas, keep writes on the primary.
- Increase LLM batch sizes where prompt limits allow, and cache merchant → category mappings for repeat merchants to cut redundant Gemini calls.

## Testing

```bash
pytest
```

## License

Add your preferred license here (MIT recommended for portfolio projects).
