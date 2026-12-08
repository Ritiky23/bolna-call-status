# Bolna Call Status Service

A small FastAPI + PostgreSQL service that ingests telephony call-status webhooks, handles duplicate and out-of-order deliveries, and serves the current state of any call by `call_id`.

## Quick Start (One Command)

Requires Docker and Docker Compose:

```bash
docker compose up --build
```

The API will be available at `http://localhost:8000` (interactive docs at `http://localhost:8000/docs`).

## Running Tests

With Docker Compose:

```bash
docker compose run --rm app pytest -v
```

## API Endpoints

### `POST /webhooks/call-events`
Ingests a call status event.

```bash
curl -X POST http://localhost:8000/webhooks/call-events \
  -H "Content-Type: application/json" \
  -d '{
    "event_id": "evt_abc123",
    "call_id": "call_xyz",
    "status": "completed",
    "timestamp": "2024-01-15T10:30:00Z",
    "metadata": {"duration_sec": 45}
  }'
```

### `GET /calls/{call_id}`
Returns the current state of a call (`404` if not found). Pass `?include_events=true` to include the full event history ordered by event timestamp.

```bash
curl http://localhost:8000/calls/call_xyz
```

### `GET /health`
Verifies application and PostgreSQL connectivity.

---

## Key Design Decisions

### 1. How Duplicates Are Handled (Idempotency)
- `call_events` stores every unique webhook with `event_id` as the `PRIMARY KEY`.
- Ingestion inserts into `call_events` using `INSERT ... ON CONFLICT (event_id) DO NOTHING RETURNING event_id` inside a transaction.
- If no row is returned, the event is a duplicate: the `calls` table is **not** mutated, and the endpoint returns `200 OK` (`"duplicate": true`) so the telephony provider stops retrying.

### 2. How Out-of-Order Events Are Handled
- Call statuses are mapped to a monotonic progression rank:
  `initiated (1)` → `ringing (2)` → `in-progress (3)` → `completed (4) / failed (4)`.
- Late-arriving events are still recorded in `call_events` for auditability and debugging.
- `calls` is updated via a single atomic PostgreSQL conditional upsert:
  ```sql
  INSERT INTO calls (...) VALUES (...)
  ON CONFLICT (call_id) DO UPDATE
  SET ...
  WHERE EXCLUDED.status_rank > calls.status_rank
     OR (
         EXCLUDED.status_rank = calls.status_rank
         AND EXCLUDED.last_event_timestamp > calls.last_event_timestamp
     )
  ```
- Because this runs as a single atomic statement, `completed` arriving before `in-progress` is preserved, and concurrent webhooks for the same `call_id` are serialized safely by PostgreSQL row locks. Equal-rank statuses (e.g. `completed` vs `failed`) break ties using `event_timestamp`.

### 3. Known Gaps & What I'd Do Differently With More Time
- **Decouple ingestion from DB writes:** With more time, I would push incoming webhooks onto a durable queue (SQS/Kafka/Redis Streams) and return `202 Accepted` immediately, letting background workers apply the idempotent upsert. That protects webhook availability during traffic spikes or DB maintenance.
- **Webhook security & schema evolution:** Add HMAC signature verification per telephony provider, Alembic for versioned migrations, and structured logging / OpenTelemetry tracing.
