from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request, status

from app.config import settings
from app.db import create_pool, init_db
from app.models import CallStateResponse, WebhookEventRequest, WebhookEventResponse
from app.repository import get_call_state, ingest_event


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = create_pool(settings.database_url)
    init_db(pool)
    app.state.pool = pool
    try:
        yield
    finally:
        pool.close()


app = FastAPI(
    title="Bolna Call Status Service",
    description="Idempotent, order-safe webhook ingestion and call state query API.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
def health(request: Request) -> dict[str, str]:
    with request.app.state.pool.connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


@app.post(
    "/webhooks/call-events",
    response_model=WebhookEventResponse,
    status_code=status.HTTP_200_OK,
)
def receive_webhook_event(
    payload: WebhookEventRequest,
    request: Request,
) -> WebhookEventResponse:
    with request.app.state.pool.connection() as conn:
        return ingest_event(conn, payload)


@app.get("/calls/{call_id}", response_model=CallStateResponse)
def read_call_state(
    call_id: str,
    request: Request,
    include_events: bool = Query(default=False),
) -> CallStateResponse:
    with request.app.state.pool.connection() as conn:
        call_state = get_call_state(conn, call_id, include_events=include_events)

    if call_state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Call '{call_id}' not found",
        )
    return call_state
