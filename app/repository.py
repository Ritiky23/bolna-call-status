from psycopg import Connection
from psycopg.types.json import Jsonb

from app.models import (
    STATUS_RANK,
    CallEventRecord,
    CallStateResponse,
    CallStatus,
    WebhookEventRequest,
    WebhookEventResponse,
)


def ingest_event(conn: Connection, event: WebhookEventRequest) -> WebhookEventResponse:
    """Persist a webhook event idempotently and advance call state if newer."""
    rank = STATUS_RANK[event.status]

    with conn.transaction():
        inserted = conn.execute(
            """
            INSERT INTO call_events (event_id, call_id, status, event_timestamp, metadata)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (event_id) DO NOTHING
            RETURNING event_id
            """,
            (
                event.event_id,
                event.call_id,
                event.status.value,
                event.timestamp,
                Jsonb(event.metadata),
            ),
        ).fetchone()

        if inserted is None:
            current = conn.execute(
                "SELECT status FROM calls WHERE call_id = %s",
                (event.call_id,),
            ).fetchone()
            current_status = CallStatus(current["status"]) if current else event.status
            return WebhookEventResponse(
                event_id=event.event_id,
                call_id=event.call_id,
                duplicate=True,
                state_updated=False,
                current_status=current_status,
            )

        upserted = conn.execute(
            """
            INSERT INTO calls (call_id, status, status_rank, last_event_timestamp, metadata)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (call_id) DO UPDATE
            SET status = EXCLUDED.status,
                status_rank = EXCLUDED.status_rank,
                last_event_timestamp = EXCLUDED.last_event_timestamp,
                metadata = calls.metadata || EXCLUDED.metadata,
                updated_at = now()
            WHERE EXCLUDED.status_rank > calls.status_rank
               OR (
                   EXCLUDED.status_rank = calls.status_rank
                   AND EXCLUDED.last_event_timestamp > calls.last_event_timestamp
               )
            RETURNING status
            """,
            (
                event.call_id,
                event.status.value,
                rank,
                event.timestamp,
                Jsonb(event.metadata),
            ),
        ).fetchone()

        if upserted is not None:
            return WebhookEventResponse(
                event_id=event.event_id,
                call_id=event.call_id,
                duplicate=False,
                state_updated=True,
                current_status=CallStatus(upserted["status"]),
            )

        current = conn.execute(
            "SELECT status FROM calls WHERE call_id = %s",
            (event.call_id,),
        ).fetchone()
        return WebhookEventResponse(
            event_id=event.event_id,
            call_id=event.call_id,
            duplicate=False,
            state_updated=False,
            current_status=CallStatus(current["status"]),
        )


def get_call_state(
    conn: Connection,
    call_id: str,
    include_events: bool = False,
) -> CallStateResponse | None:
    """Fetch the current state of a call and optionally its ordered event history."""
    call_row = conn.execute(
        """
        SELECT call_id, status, last_event_timestamp, metadata, updated_at
        FROM calls
        WHERE call_id = %s
        """,
        (call_id,),
    ).fetchone()

    if call_row is None:
        return None

    events: list[CallEventRecord] | None = None
    if include_events:
        event_rows = conn.execute(
            """
            SELECT event_id, status, event_timestamp, metadata, received_at
            FROM call_events
            WHERE call_id = %s
            ORDER BY event_timestamp ASC, received_at ASC
            """,
            (call_id,),
        ).fetchall()
        events = [
            CallEventRecord(
                event_id=row["event_id"],
                status=CallStatus(row["status"]),
                timestamp=row["event_timestamp"],
                metadata=row["metadata"],
                received_at=row["received_at"],
            )
            for row in event_rows
        ]

    return CallStateResponse(
        call_id=call_row["call_id"],
        status=CallStatus(call_row["status"]),
        last_event_timestamp=call_row["last_event_timestamp"],
        metadata=call_row["metadata"],
        updated_at=call_row["updated_at"],
        events=events,
    )
