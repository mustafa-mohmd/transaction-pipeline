# AI-Powered Transaction Processing Pipeline

## Setup

```bash
cp .env.example .env
# Add your own key as GEMINI_API_KEY to .env
docker compose up --build
```

The stack starts PostgreSQL, Redis, runs Alembic migrations, then launches the FastAPI API, Celery worker, and demo frontend. No manual database setup is required.

## Demo Frontend

- **Frontend URL:** `http://localhost:3000`
- **API Docs:** `http://localhost:8000/docs`

The frontend exists solely as a simple demonstration interface for the transaction processing pipeline. Upload a CSV, watch job status update in real time, and view the processed results when complete.

## Architecture Overview

The system is a containerised pipeline for ingesting CSV transaction files, cleaning and validating them, detecting anomalies, classifying uncategorised rows with Gemini 1.5 Flash, and generating a narrative financial summary.

- **FastAPI (`api`)** — Accepts CSV uploads, exposes job status/results endpoints, and enqueues background work.
- **Celery worker (`worker`)** — Executes the multi-step processing pipeline asynchronously.
- **Redis** — Message broker and result backend for Celery.
- **PostgreSQL 15** — Stores jobs, transactions, and job summaries with relational integrity.
- **Alembic (`migration`)** — Applies the initial schema before API and worker start.
- **React frontend (`frontend`)** — Minimal Vite demo UI for upload, status polling, and results display.

## API Reference with curl examples

### Upload CSV

```bash
curl -X POST http://localhost:8000/jobs/upload \
  -F "file=@transactions.csv"
```

### Poll Status

```bash
curl http://localhost:8000/jobs/{job_id}/status
```

### Fetch Results

```bash
curl http://localhost:8000/jobs/{job_id}/results
```

### List All Jobs

```bash
curl "http://localhost:8000/jobs?status=completed"
```

## Design Decisions

- **FastAPI with async SQLAlchemy** — Non-blocking I/O for upload and read endpoints while PostgreSQL queries run concurrently under load.
- **Celery + Redis** — Durable background jobs decouple long-running LLM and analytics work from HTTP request/response cycles.
- **PostgreSQL** — Strong schema constraints, JSONB for merchant aggregates, and cascade deletes between jobs and child records.
- **Redis as broker** — Low-latency task dispatch with minimal operational overhead for this workload.
- **Gemini 1.5 Flash via REST** — Cost-effective LLM for batch classification and narrative summaries on the free tier.

## Bottlenecks & Scale

Current limits include single-worker concurrency, synchronous Gemini calls per batch, and a single PostgreSQL primary.

To scale ~100×:

- **Connection pooling** — Tune SQLAlchemy/asyncpg pool sizes and PgBouncer for API and worker pools.
- **Horizontal Celery workers** — Run multiple worker containers with shared Redis broker and partitioned queues by priority.
- **PostgreSQL read replicas** — Route status/list/results reads to replicas; keep writes on primary.
- **Batching & caching** — Increase LLM batch sizes where prompt limits allow; cache merchant/category mappings for repeat merchants.
