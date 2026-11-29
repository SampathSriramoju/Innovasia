import pytest
from fastapi.testclient import TestClient

def test_officer_dashboard_tickets_filters_and_metrics(client: TestClient, officer_token: str):
    headers = {"Authorization": f"Bearer {officer_token}"}

    # 1. Test Metrics Endpoint
    metrics_res = client.get("/api/v1/tickets/metrics", headers=headers)
    assert metrics_res.status_code == 200, metrics_res.text
    data = metrics_res.json()
    assert "total_tickets" in data
    assert "open_tickets" in data
    assert "urgent_safety_risks" in data
    assert "awaiting_review" in data
    assert "in_progress" in data
    assert "resolved_tickets" in data
    assert "by_mandal" in data
    assert "by_crop" in data

    # 2. Test /stats alias
    stats_res = client.get("/api/v1/tickets/stats", headers=headers)
    assert stats_res.status_code == 200
    assert stats_res.json()["total_tickets"] == data["total_tickets"]

    # 3. Test Filters on List Tickets
    # Filter by mandal
    mandal_res = client.get("/api/v1/tickets/?mandal=Geesugonda", headers=headers)
    assert mandal_res.status_code == 200
    mandal_tickets = mandal_res.json()
    for t in mandal_tickets:
        assert t["mandal"] == "Geesugonda"

    # Filter by status: open, in_progress, resolved
    open_res = client.get("/api/v1/tickets/?status=open", headers=headers)
    assert open_res.status_code == 200

    # Filter by crop
    crop_res = client.get("/api/v1/tickets/?crop=Cotton", headers=headers)
    assert crop_res.status_code == 200

    # Filter by search term
    search_res = client.get("/api/v1/tickets/?search=BK-2026", headers=headers)
    assert search_res.status_code == 200

    # Filter by language
    lang_res = client.get("/api/v1/tickets/?language=te", headers=headers)
    assert lang_res.status_code == 200

def test_officer_reply_persists_to_conversation_and_updates_status(client: TestClient, farmer_token: str, officer_token: str):
    farmer_headers = {"Authorization": f"Bearer {farmer_token}"}
    officer_headers = {"Authorization": f"Bearer {officer_token}"}

    # Step 1: Farmer creates a conversation
    conv_res = client.post("/api/v1/conversations/", json={"title": "Cotton Leaf Blight", "crop": "Cotton", "language": "te"}, headers=farmer_headers)
    assert conv_res.status_code == 200
    conv_id = conv_res.json()["id"]

    # Step 2: Farmer escalates a ticket
    ticket_res = client.post("/api/v1/tickets/", json={
        "crop_name": "Cotton",
        "mandal": "Geesugonda",
        "escalation_reason": "High pest infestation requires officer review",
        "original_question_transcript": "నా పత్తి చేనులో పురుగు తీవ్రంగా ఉంది.",
        "conversation_id": conv_id,
        "priority": "high"
    }, headers=farmer_headers)
    assert ticket_res.status_code == 200
    ticket_id = ticket_res.json()["id"]

    # Step 3: Officer views ticket details (verify farmer info, photos, and conversation messages)
    detail_res = client.get(f"/api/v1/tickets/{ticket_id}", headers=officer_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["farmer"]["name"] is not None
    assert detail["farmer"]["mandal"] == "Geesugonda"
    assert "messages" in detail
    assert "photos" in detail
    assert "exif_verification" in detail

    # Step 4: Status update: pending -> in_progress
    status_res = client.post(f"/api/v1/tickets/{ticket_id}/status", json={"status": "in_progress"}, headers=officer_headers)
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "IN_PROGRESS"

    # Step 5: Officer posts chat message
    chat_res = client.post(f"/api/v1/tickets/{ticket_id}/messages", json={
        "content": "దయచేసి ఆకు అడుగు భాగం ఫోటో పంపండి.",
        "msg_type": "text"
    }, headers=officer_headers)
    assert chat_res.status_code == 200
    assert chat_res.json()["sender_type"] == "OFFICER"

    # Step 6: Officer replies with prescription -> resolves ticket
    resolve_res = client.post(f"/api/v1/tickets/{ticket_id}/resolve", json={
        "prescription": "ఎకరాకు 100 మి.లీ ఇమిడాక్లోప్రిడ్ 200 లీటర్ల నీటిలో కలిపి పిచికారీ చేయండి.",
        "status": "resolved"
    }, headers=officer_headers)
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "RESOLVED"

    # Step 7: Verify message persisted into conversation
    conv_check = client.get(f"/api/v1/conversations/{conv_id}", headers=farmer_headers)
    assert conv_check.status_code == 200
    conv_data = conv_check.json()
    officer_messages = [m for m in conv_data["messages"] if m["sender_type"] == "OFFICER"]
    assert len(officer_messages) >= 1
    assert "ఇమిడాక్లోప్రిడ్" in officer_messages[-1]["response"]

def test_static_image_serving(client: TestClient):
    # Test unauthenticated access to disease images endpoint (static public read)
    # 404 for non-existent image (instead of 401 Unauthorized)
    res = client.get("/api/v1/disease/images/non_existent_crop.jpg")
    assert res.status_code == 404
    assert res.json()["detail"] == "Crop inspection image not found"

    # Also test tickets images alias
    res_ticket = client.get("/api/v1/tickets/images/non_existent_crop.jpg")
    assert res_ticket.status_code == 404
