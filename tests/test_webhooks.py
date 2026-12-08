from fastapi.testclient import TestClient


def test_duplicate_event_is_idempotent(client: TestClient) -> None:
    payload = {
        "event_id": "evt_dup_1",
        "call_id": "call_dup_1",
        "status": "initiated",
        "timestamp": "2024-01-15T10:28:00Z",
        "metadata": {"provider": "twilio"},
    }

    first = client.post("/webhooks/call-events", json=payload)
    assert first.status_code == 200
    assert first.json() == {
        "event_id": "evt_dup_1",
        "call_id": "call_dup_1",
        "duplicate": False,
        "state_updated": True,
        "current_status": "initiated",
    }

    second = client.post("/webhooks/call-events", json=payload)
    assert second.status_code == 200
    assert second.json() == {
        "event_id": "evt_dup_1",
        "call_id": "call_dup_1",
        "duplicate": True,
        "state_updated": False,
        "current_status": "initiated",
    }

    state = client.get("/calls/call_dup_1?include_events=true")
    assert state.status_code == 200
    body = state.json()
    assert body["status"] == "initiated"
    assert len(body["events"]) == 1


def test_out_of_order_completed_before_in_progress(client: TestClient) -> None:
    completed = client.post(
        "/webhooks/call-events",
        json={
            "event_id": "evt_ooo_3",
            "call_id": "call_ooo_1",
            "status": "completed",
            "timestamp": "2024-01-15T10:30:00Z",
            "metadata": {"duration_sec": 42},
        },
    )
    assert completed.status_code == 200
    assert completed.json()["current_status"] == "completed"
    assert completed.json()["state_updated"] is True

    late_in_progress = client.post(
        "/webhooks/call-events",
        json={
            "event_id": "evt_ooo_2",
            "call_id": "call_ooo_1",
            "status": "in-progress",
            "timestamp": "2024-01-15T10:29:00Z",
            "metadata": {"answered_at": "10:29:00Z"},
        },
    )
    assert late_in_progress.status_code == 200
    assert late_in_progress.json()["duplicate"] is False
    assert late_in_progress.json()["state_updated"] is False
    assert late_in_progress.json()["current_status"] == "completed"

    late_ringing = client.post(
        "/webhooks/call-events",
        json={
            "event_id": "evt_ooo_1",
            "call_id": "call_ooo_1",
            "status": "ringing",
            "timestamp": "2024-01-15T10:28:15Z",
            "metadata": {},
        },
    )
    assert late_ringing.status_code == 200
    assert late_ringing.json()["state_updated"] is False
    assert late_ringing.json()["current_status"] == "completed"

    state = client.get("/calls/call_ooo_1?include_events=true")
    assert state.status_code == 200
    body = state.json()
    assert body["status"] == "completed"
    assert [e["event_id"] for e in body["events"]] == [
        "evt_ooo_1",
        "evt_ooo_2",
        "evt_ooo_3",
    ]


def test_happy_path_progression_merges_metadata(client: TestClient) -> None:
    events = [
        ("evt_1", "initiated", "2024-01-15T10:00:00Z", {"direction": "outbound"}),
        ("evt_2", "ringing", "2024-01-15T10:00:05Z", {}),
        ("evt_3", "in-progress", "2024-01-15T10:00:12Z", {}),
        ("evt_4", "completed", "2024-01-15T10:01:00Z", {"duration_sec": 48}),
    ]
    for event_id, call_status, ts, meta in events:
        resp = client.post(
            "/webhooks/call-events",
            json={
                "event_id": event_id,
                "call_id": "call_happy",
                "status": call_status,
                "timestamp": ts,
                "metadata": meta,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["current_status"] == call_status

    state = client.get("/calls/call_happy")
    assert state.status_code == 200
    body = state.json()
    assert body["status"] == "completed"
    assert body["metadata"] == {"direction": "outbound", "duration_sec": 48}


def test_unknown_call_returns_404(client: TestClient) -> None:
    resp = client.get("/calls/nonexistent_call")
    assert resp.status_code == 404
