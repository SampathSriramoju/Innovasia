import pytest
from starlette.testclient import TestClient

def test_ticket_idempotency_online_escalate(client: TestClient, farmer_token: str):
    headers = {"Authorization": f"Bearer {farmer_token}"}
    client_uuid = "OFFLINE-ESC-TEST-9988"

    payload = {
        "crop_name": "Cotton",
        "mandal": "Geesugonda",
        "village": "Dharmaram",
        "escalation_reason": f"Offline test escalation ({client_uuid})",
        "original_question_transcript": "నా పత్తి పంటలో తెగులు లక్షణాలు కనిపిస్తున్నాయి.",
        "priority": "high",
        "client_ticket_id": client_uuid
    }

    # First attempt: Should create ticket
    res1 = client.post("/api/v1/tickets/escalate", json=payload, headers=headers)
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["status"] == "created"
    ticket_id = data1["ticket_id"]
    ticket_number = data1["ticket_number"]

    # Second attempt with same client_ticket_id: Idempotency must return existing without duplicate
    res2 = client.post("/api/v1/tickets/escalate", json=payload, headers=headers)
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["status"] == "already_exists"
    assert data2["ticket_id"] == ticket_id
    assert data2["ticket_number"] == ticket_number

def test_ticket_idempotency_offline_sync(client: TestClient, farmer_token: str, officer_token: str):
    headers = {"Authorization": f"Bearer {farmer_token}"}
    officer_headers = {"Authorization": f"Bearer {officer_token}"}
    client_uuid = "OFFLINE-ESC-BATCH-4455"

    sync_payload = {
        "pending_tickets": [
            {
                "client_uuid": client_uuid,
                "crop_name": "Rice",
                "question_text": "వరి పొలంలో ఎండాకు తెగులు.",
                "language": "te",
                "created_at_epoch": 1731470000000
            }
        ]
    }

    # First sync: Should create ticket
    sync_res1 = client.post("/api/v1/tickets/offline-sync", json=sync_payload, headers=headers)
    assert sync_res1.status_code == 200
    sync_data1 = sync_res1.json()
    assert sync_data1["synced_count"] == 1
    assert client_uuid in sync_data1["synced_client_uuids"]
    ticket_num1 = sync_data1["tickets"][0]["ticket_number"]
    ticket_id1 = sync_data1["tickets"][0]["ticket_id"]

    # Second sync: Idempotency check returns existing without creating duplicate
    sync_res2 = client.post("/api/v1/tickets/offline-sync", json=sync_payload, headers=headers)
    assert sync_res2.status_code == 200
    sync_data2 = sync_res2.json()
    assert sync_data2["synced_count"] == 1
    assert client_uuid in sync_data2["synced_client_uuids"]
    assert sync_data2["tickets"][0]["ticket_number"] == ticket_num1
    assert sync_data2["tickets"][0]["ticket_id"] == ticket_id1

    # Verify detail has client_ticket_id and synced_at populated
    detail_res = client.get(f"/api/v1/tickets/{ticket_id1}", headers=officer_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["client_ticket_id"] == client_uuid
    assert detail["synced_at"] is not None
