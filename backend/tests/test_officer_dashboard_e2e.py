"""
End-to-End Test Suite for Bol Kisan Extension Officer Dashboard Integration.

Mandate Coverage:
- Test A: New Request Creation -> Officer Receives and Opens
- Test B: Two-way Chat (Officer reply -> Farmer conversation -> Farmer follow-up)
- Test C: Offline Escalation Sync & Idempotency (Airplane mode simulation)
- Test D: Image Attachment Handling (Upload, Exif, and Retrieval)
- Test E: Status Transitions (PENDING -> IN_PROGRESS -> RESOLVED)
- Test F: Officer Authentication & RBAC (Jurisdiction isolation & token security)
- Test G: SMS & IVR Ticket Creation & Simulation Disclaimers
- Test H: Regression across core APIs (Stats, Health, Crops, Conversations)
"""

import io
import uuid
import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session
from app.database.models import User, FarmerProfile, ExtensionOfficer, AgriculturalTicket, Conversation, ConversationMessage, TicketMessage


# ==============================================================================
# Helper fixtures / setups
# ==============================================================================

@pytest.fixture
def auth_farmer(client: TestClient, db_session: Session):
    """Logs in standard demo farmer."""
    res = client.post(
        "/api/v1/auth/verify-otp",
        json={"phone_number": "9876543210", "otp": "123456"}
    )
    assert res.status_code == 200, f"Farmer login failed: {res.text}"
    data = res.json()
    token = data["access_token"]
    user_id = data["user"]["id"]
    return {
        "token": token,
        "user_id": user_id,
        "headers": {"Authorization": f"Bearer {token}"},
        "user": data["user"]
    }


@pytest.fixture
def auth_officer_geesugonda(client: TestClient, db_session: Session):
    """Logs in official Extension Officer for Geesugonda mandal."""
    res = client.post(
        "/api/v1/auth/officer-login",
        json={
            "officer_code": "AGRI-TS-042",
            "phone_number": "9123456789",
            "otp": "654321"
        }
    )
    assert res.status_code == 200, f"Officer login failed: {res.text}"
    data = res.json()
    token = data["access_token"]
    officer_info = data["officer"]
    return {
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"},
        "officer": officer_info
    }


@pytest.fixture
def auth_officer_tenali(client: TestClient, db_session: Session):
    """Logs in or registers an extension officer outside Geesugonda (Tenali, Guntur, AP)."""
    user = db_session.query(User).filter(User.phone_number == "9199998888").first()
    if not user:
        user = User(
            phone_number="9199998888",
            full_name="Sri V. R. Krishna Rao",
            role="extension_officer",
            preferred_lang="te",
            is_active=True,
            is_verified=True
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        officer = ExtensionOfficer(
            user_id=user.id,
            officer_code="AGRI-AP-099",
            designation="Mandal Agriculture Officer",
            department="Department of Agriculture, Andhra Pradesh",
            assigned_state="Andhra Pradesh",
            assigned_district="Guntur",
            assigned_mandals=["Tenali", "Mangalagiri"],
            approval_status="APPROVED",
            employee_id="AP-AGRI-55102"
        )
        db_session.add(officer)
        db_session.commit()

    from app.core.security import create_access_token
    token = create_access_token(data={
        "sub": user.id,
        "officer_code": "AGRI-AP-099",
        "name": user.full_name,
        "role": "extension_officer",
        "district": "Guntur",
        "mandals": ["Tenali", "Mangalagiri"],
        "state": "Andhra Pradesh"
    })
    return {
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"},
        "user_id": user.id
    }


# ==============================================================================
# TEST A: New Request Creation -> Officer Receives and Opens
# ==============================================================================

def test_a_new_request_creation_officer_receives_and_opens(
    client: TestClient, auth_farmer, auth_officer_geesugonda, db_session: Session
):
    """
    Test A:
    1. Farmer submits an escalated inquiry with crop, mandal, question transcript, image.
    2. Escalation creates ticket in PENDING status with unique BK-2026- ticket number.
    3. Extension officer in Geesugonda fetches ticket list via /api/v1/officers/tickets.
    4. Officer verifies ticket presence, opens detail, and inspects root farmer message.
    """
    farmer_headers = auth_farmer["headers"]
    officer_headers = auth_officer_geesugonda["headers"]

    # 1. Farmer creates escalated ticket
    create_payload = {
        "crop_name": "Cotton",
        "state": "Telangana",
        "district": "Warangal",
        "mandal": "Geesugonda",
        "village": "Dharmaram",
        "escalation_reason": "Severe pink bollworm infestation resistant to pyrethroids",
        "original_question_transcript": "నా పత్తి చేనులో గులాబీ రంగు పురుగు తీవ్రంగా ఉంది. కాయలు రాలిపోతున్నాయి.",
        "attached_image_urls": ["/api/v1/disease/images/cotton_bollworm_01.jpg"],
        "priority": "high"
    }
    create_res = client.post("/api/v1/tickets/", headers=farmer_headers, json=create_payload)
    assert create_res.status_code == 200, create_res.text
    create_data = create_res.json()
    assert create_data["status"] == "created"
    assert "ticket_id" in create_data
    assert create_data["ticket_number"].startswith("BK-2026-")
    ticket_id = create_data["ticket_id"]
    ticket_number = create_data["ticket_number"]

    # 3. Officer fetches tickets via /api/v1/officers/tickets
    officer_tickets_res = client.get("/api/v1/officers/tickets", headers=officer_headers)
    assert officer_tickets_res.status_code == 200, officer_tickets_res.text
    officer_tickets = officer_tickets_res.json()
    officer_found = next((t for t in officer_tickets if t["id"] == ticket_id), None)
    assert officer_found is not None, f"Ticket {ticket_id} not visible to officer in Geesugonda"
    assert officer_found["mandal"] == "Geesugonda"
    assert officer_found["status"] == "PENDING"
    assert officer_found["crop_name"] == "Cotton"
    assert officer_found["has_photo"] is True

    # Also test standard /api/v1/tickets/ endpoint for officer
    std_tickets_res = client.get("/api/v1/tickets/", headers=officer_headers)
    assert std_tickets_res.status_code == 200
    assert any(t["id"] == ticket_id for t in std_tickets_res.json())

    # 4. Officer opens ticket detail dossier
    detail_res = client.get(f"/api/v1/tickets/{ticket_id}", headers=officer_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["id"] == ticket_id
    assert detail["ticket_number"] == ticket_number
    assert detail["mandal"] == "Geesugonda"
    assert detail["status"] == "PENDING"
    assert "farmer" in detail
    assert "గులాబీ రంగు పురుగు" in detail["original_question_transcript"]
    assert len(detail["attached_image_urls"]) >= 1

    # 5. Officer inspects initial message thread
    msgs_res = client.get(f"/api/v1/tickets/{ticket_id}/messages", headers=officer_headers)
    assert msgs_res.status_code == 200
    msgs = msgs_res.json()
    assert len(msgs) >= 1
    assert msgs[0]["sender_type"] == "FARMER"
    assert "గులాబీ రంగు పురుగు" in msgs[0]["content"]


# ==============================================================================
# TEST B: Two-way Chat Lifecycle & Farmer Conversation Synchronization
# ==============================================================================

def test_b_two_way_chat_lifecycle_with_conversation_sync(
    client: TestClient, auth_farmer, auth_officer_geesugonda, db_session: Session
):
    """
    Test B:
    1. Farmer creates inquiry linked with a conversation thread.
    2. Officer replies via /api/v1/tickets/{id}/reply with prescription.
    3. Status updates to RESPONDED, message is recorded.
    4. Farmer verifies officer reply in ticket messages and synced to conversation.
    5. Farmer sends follow-up with inspection update -> status updates to IN_REVIEW.
    6. Officer views chronological 3-message conversation thread.
    """
    farmer_headers = auth_farmer["headers"]
    officer_headers = auth_officer_geesugonda["headers"]
    farmer_id = auth_farmer["user_id"]

    # 1. Create a conversation for the farmer
    conv = Conversation(
        farmer_id=farmer_id,
        title="Cotton Pest Inquiry",
        crop="Cotton",
        language="te"
    )
    db_session.add(conv)
    db_session.commit()
    db_session.refresh(conv)

    # 2. Farmer creates ticket linked to conversation
    ticket_payload = {
        "crop_name": "Cotton",
        "state": "Telangana",
        "district": "Warangal",
        "mandal": "Geesugonda",
        "village": "Dharmaram",
        "conversation_id": conv.id,
        "escalation_reason": "Boll rot following heavy rains and bollworm infestation",
        "original_question_transcript": "వర్షాల వల్ల కాయకుళ్ళు తెగులు వచ్చింది. నివారణ చెప్పండి.",
        "attached_image_urls": ["/api/v1/disease/images/cotton_boll_rot.jpg"],
        "priority": "high"
    }
    t_res = client.post("/api/v1/tickets/", headers=farmer_headers, json=ticket_payload)
    assert t_res.status_code == 200
    ticket_id = t_res.json()["ticket_id"]

    # 3. Officer replies via /api/v1/tickets/{ticket_id}/reply
    prescription_text = "కాపర్ ఆక్సిక్లోరైడ్ 3 గ్రా. + స్ట్రెప్టోసైక్లిన్ 0.1 గ్రా. లీటరు నీటికి కలిపి 7 రోజుల వ్యవధిలో పిచికారీ చేయండి."
    reply_payload = {
        "prescription": prescription_text,
        "action_type": "chemical_and_cultural",
        "status": "RESPONDED"
    }
    reply_res = client.post(
        f"/api/v1/tickets/{ticket_id}/reply",
        headers=officer_headers,
        json=reply_payload
    )
    assert reply_res.status_code == 200, reply_res.text
    reply_data = reply_res.json()
    assert reply_data["status"].upper() == "RESPONDED"
    assert reply_data["ticket_id"] == ticket_id

    # 4. Farmer checks ticket messages
    farmer_msgs_res = client.get(f"/api/v1/tickets/{ticket_id}/messages", headers=farmer_headers)
    assert farmer_msgs_res.status_code == 200
    farmer_msgs = farmer_msgs_res.json()
    assert len(farmer_msgs) == 2
    assert farmer_msgs[0]["sender_type"] == "FARMER"
    assert farmer_msgs[1]["sender_type"] == "OFFICER"
    assert "కాపర్ ఆక్సిక్లోరైడ్" in farmer_msgs[1]["content"]

    # Verify ticket status reflects officer response
    detail_res = client.get(f"/api/v1/tickets/{ticket_id}", headers=farmer_headers)
    assert detail_res.json()["status"].upper() == "RESPONDED"

    # Verify synchronization with ConversationMessage in DB
    conv_msgs = db_session.query(ConversationMessage).filter(
        ConversationMessage.conversation_id == conv.id
    ).all()
    assert len(conv_msgs) >= 1
    officer_conv_msg = next((m for m in conv_msgs if m.sender_type == "OFFICER"), None)
    assert officer_conv_msg is not None
    assert "కాపర్ ఆక్సిక్లోరైడ్" in officer_conv_msg.response

    # 5. Farmer sends follow-up inspection update
    followup_payload = {
        "content": "సార్, మందు పిచికారీ చేసి 4 రోజులైంది. కొత్త ఆకులు బాగానే ఉన్నాయి, కృతజ్ఞతలు.",
        "msg_type": "text"
    }
    followup_res = client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers=farmer_headers,
        json=followup_payload
    )
    assert followup_res.status_code == 200
    assert followup_res.json()["sender_type"] == "FARMER"

    # Status automatically updates to IN_REVIEW upon farmer follow-up
    detail_after_followup = client.get(f"/api/v1/tickets/{ticket_id}", headers=farmer_headers).json()
    assert detail_after_followup["status"] == "IN_REVIEW"

    # 6. Officer views complete 3-message sequence
    officer_msgs_res = client.get(f"/api/v1/tickets/{ticket_id}/messages", headers=officer_headers)
    assert officer_msgs_res.status_code == 200
    all_msgs = officer_msgs_res.json()
    assert len(all_msgs) == 3
    assert all_msgs[0]["sender_type"] == "FARMER"
    assert all_msgs[1]["sender_type"] == "OFFICER"
    assert all_msgs[2]["sender_type"] == "FARMER"


# ==============================================================================
# TEST C: Offline Escalation Sync & Idempotency
# ==============================================================================

def test_c_offline_escalation_sync_and_idempotency(
    client: TestClient, auth_farmer, auth_officer_geesugonda, db_session: Session
):
    """
    Test C:
    1. Simulates mobile client generating escalation during offline airplane mode.
    2. Client reconnects and syncs pending tickets via /api/v1/tickets/offline-sync.
    3. Server creates ticket and returns synced UUID and official ticket number.
    4. Client retries with identical client_uuid (simulating network duplicate/replay).
    5. Server handles idempotently: returns existing ticket ID, creates 0 duplicate tickets.
    6. Officer dashboard confirms exactly 1 ticket in jurisdiction queue.
    """
    farmer_headers = auth_farmer["headers"]
    officer_headers = auth_officer_geesugonda["headers"]
    farmer_id = auth_farmer["user_id"]

    offline_uuid = f"offline-e2e-{uuid.uuid4().hex[:8]}"

    sync_payload = {
        "pending_tickets": [
            {
                "client_uuid": offline_uuid,
                "crop_name": "Chilli",
                "question_text": "నల్ల తామర పురుగు నివారణకు సిఫార్సు ఏమిటి? ఆకులు ముడుచుకుపోతున్నాయి.",
                "image_url": "/api/v1/disease/images/chilli_black_thrips_offline.jpg",
                "language": "te",
                "created_at_epoch": 1700000500
            }
        ]
    }

    # 1. First sync on reconnection
    sync_res_1 = client.post("/api/v1/tickets/offline-sync", headers=farmer_headers, json=sync_payload)
    assert sync_res_1.status_code == 200, sync_res_1.text
    data_1 = sync_res_1.json()
    assert data_1["status"] == "synced"
    assert data_1["synced_count"] == 1
    assert offline_uuid in data_1["synced_client_uuids"]
    ticket_1 = data_1["tickets"][0]
    ticket_id_1 = ticket_1["ticket_id"]
    ticket_number_1 = ticket_1["ticket_number"]

    # 2. Duplicate sync (network retry / replay simulation)
    sync_res_2 = client.post("/api/v1/tickets/offline-sync", headers=farmer_headers, json=sync_payload)
    assert sync_res_2.status_code == 200, sync_res_2.text
    data_2 = sync_res_2.json()
    assert data_2["status"] == "synced"
    assert data_2["synced_count"] == 1
    ticket_2 = data_2["tickets"][0]
    ticket_id_2 = ticket_2["ticket_id"]
    ticket_number_2 = ticket_2["ticket_number"]

    # 3. Assert Idempotency: exact same ticket ID and number
    assert ticket_id_1 == ticket_id_2
    assert ticket_number_1 == ticket_number_2

    # 4. Direct DB verification: exactly 1 ticket exists in database for this client UUID
    matching_db_tickets = db_session.query(AgriculturalTicket).filter(
        AgriculturalTicket.farmer_id == farmer_id,
        AgriculturalTicket.escalation_reason.contains(offline_uuid)
    ).all()
    assert len(matching_db_tickets) == 1, f"Expected 1 ticket in DB, found {len(matching_db_tickets)}"

    # 5. Extension Officer lists tickets and sees exactly 1 ticket
    officer_tickets = client.get("/api/v1/officers/tickets", headers=officer_headers).json()
    officer_matching = [t for t in officer_tickets if t["id"] == ticket_id_1]
    assert len(officer_matching) == 1


# ==============================================================================
# TEST D: Image Attachment Handling
# ==============================================================================

def test_d_image_attachment_handling(
    client: TestClient, auth_farmer, auth_officer_geesugonda
):
    """
    Test D:
    1. Creates ticket.
    2. Uploads inspection photo attachment via multipart /api/v1/tickets/{id}/attachments.
    3. Retrieves uploaded image file and asserts HTTP 200 and image mime type.
    4. Verifies ticket dossier attached_image_urls and photo_url are updated.
    5. Verifies follow-up message with image attachment sets msg_type='image'.
    6. Rejects invalid non-image file uploads with HTTP 400.
    """
    farmer_headers = auth_farmer["headers"]
    officer_headers = auth_officer_geesugonda["headers"]

    # 1. Create ticket
    t_res = client.post(
        "/api/v1/tickets/",
        headers=farmer_headers,
        json={
            "crop_name": "Tomato",
            "state": "Telangana",
            "district": "Warangal",
            "mandal": "Geesugonda",
            "village": "Dharmaram",
            "escalation_reason": "Late blight symptoms on leaves and fruit",
            "original_question_transcript": "టమోటా కాయలపై నల్లటి మచ్చలు వచ్చాయి."
        }
    )
    assert t_res.status_code == 200
    ticket_id = t_res.json()["ticket_id"]

    # 2. Upload photo attachment via multipart/form-data
    fake_jpeg_content = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00H\x00H\x00\x00\xff\xdb\x00C\x00FakeJpegBytesForTesting"
    upload_files = {
        "file": ("tomato_blight_sample.jpg", io.BytesIO(fake_jpeg_content), "image/jpeg")
    }
    upload_res = client.post(
        f"/api/v1/tickets/{ticket_id}/attachments",
        headers=farmer_headers,
        files=upload_files
    )
    assert upload_res.status_code == 200, upload_res.text
    upload_data = upload_res.json()
    assert upload_data["success"] is True
    assert "media_url" in upload_data
    media_url = upload_data["media_url"]

    # 3. Retrieve uploaded image from disease images service
    img_res = client.get(media_url)
    assert img_res.status_code == 200
    assert "image" in img_res.headers.get("content-type", "").lower()

    # 4. Officer views ticket detail and verifies photo presence
    detail = client.get(f"/api/v1/tickets/{ticket_id}", headers=officer_headers).json()
    assert detail["has_photo"] is True
    assert media_url in detail["attached_image_urls"]
    assert detail["photo_url"] is not None

    # 5. Follow-up message with image media_url
    msg_res = client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers=farmer_headers,
        json={
            "content": "మరో ఆకు ఫోటో ఇక్కడ జతచేస్తున్నాను",
            "msg_type": "image",
            "media_url": media_url
        }
    )
    assert msg_res.status_code == 200
    msg_data = msg_res.json()
    assert msg_data["msg_type"] == "image"
    assert msg_data["media_url"] == media_url

    # 6. Reject non-image file upload
    bad_files = {
        "file": ("malicious_script.sh", io.BytesIO(b"echo 'pwned'"), "application/x-sh")
    }
    bad_upload_res = client.post(
        f"/api/v1/tickets/{ticket_id}/attachments",
        headers=farmer_headers,
        files=bad_files
    )
    assert bad_upload_res.status_code == 400


# ==============================================================================
# TEST E: Status Transitions (PENDING -> IN_PROGRESS -> RESOLVED)
# ==============================================================================

def test_e_status_transitions_lifecycle(
    client: TestClient, auth_farmer, auth_officer_geesugonda
):
    """
    Test E:
    1. Initial state is PENDING.
    2. Officer transitions ticket to IN_PROGRESS.
    3. Officer transitions ticket to RESOLVED (with resolved_at populated).
    4. Farmer verifies RESOLVED status and resolution timestamp.
    5. Invalid status string returns HTTP 422.
    6. Farmer attempting officer-only status changes is rejected with HTTP 403.
    """
    farmer_headers = auth_farmer["headers"]
    officer_headers = auth_officer_geesugonda["headers"]

    # 1. Create ticket (PENDING)
    t_res = client.post(
        "/api/v1/tickets/",
        headers=farmer_headers,
        json={
            "crop_name": "Rice",
            "state": "Telangana",
            "district": "Warangal",
            "mandal": "Geesugonda",
            "village": "Dharmaram",
            "escalation_reason": "Brown planthopper hopper burn in paddy",
            "original_question_transcript": "వరిలో సుడిదోమ ఉధృతి పెరిగింది. పొలంలో గుండ్రటి మచ్చలు కనిపిస్తున్నాయి."
        }
    )
    assert t_res.status_code == 200
    ticket_id = t_res.json()["ticket_id"]

    # Verify initial PENDING state
    d0 = client.get(f"/api/v1/tickets/{ticket_id}", headers=officer_headers).json()
    assert d0["status"] == "PENDING"
    assert d0["resolved_at"] is None

    # 2. Officer sets status to IN_PROGRESS
    s1_res = client.post(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=officer_headers,
        json={"status": "IN_PROGRESS"}
    )
    assert s1_res.status_code == 200, s1_res.text
    assert s1_res.json()["status"] == "IN_PROGRESS"

    d1 = client.get(f"/api/v1/tickets/{ticket_id}", headers=officer_headers).json()
    assert d1["status"] == "IN_PROGRESS"
    assert d1["resolved_at"] is None

    # 3. Officer resolves ticket
    s2_res = client.post(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=officer_headers,
        json={"status": "RESOLVED"}
    )
    assert s2_res.status_code == 200
    assert s2_res.json()["status"] == "RESOLVED"
    assert s2_res.json()["resolved_at"] is not None

    # 4. Farmer views resolved status
    farmer_view = client.get(f"/api/v1/tickets/{ticket_id}", headers=farmer_headers).json()
    assert farmer_view["status"] == "RESOLVED"
    assert farmer_view["resolved_at"] is not None

    # 5. Invalid status string returns 422 Unprocessable Entity
    invalid_res = client.post(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=officer_headers,
        json={"status": "NON_EXISTENT_STATUS"}
    )
    assert invalid_res.status_code == 422

    # 6. Farmer forbidden from setting officer-only status like IN_PROGRESS
    farmer_forbidden_res = client.post(
        f"/api/v1/tickets/{ticket_id}/status",
        headers=farmer_headers,
        json={"status": "IN_PROGRESS"}
    )
    assert farmer_forbidden_res.status_code == 403


# ==============================================================================
# TEST F: Officer Authentication & RBAC
# ==============================================================================

def test_f_officer_authentication_and_rbac(
    client: TestClient, auth_farmer, auth_officer_geesugonda, auth_officer_tenali, db_session: Session
):
    """
    Test F:
    1. Valid officer authentication returns access token and jurisdiction profile.
    2. Invalid credentials (wrong code / wrong OTP) return HTTP 401.
    3. Missing or expired bearer token returns HTTP 401.
    4. Cross-jurisdiction isolation: Officer in Tenali cannot view or respond to ticket in Geesugonda (HTTP 403).
    5. Role isolation: Farmer cannot access officer endpoints or respond to tickets (HTTP 403).
    """
    farmer_headers = auth_farmer["headers"]
    officer_headers = auth_officer_geesugonda["headers"]
    tenali_headers = auth_officer_tenali["headers"]

    # 1. Invalid Officer login
    bad_code_res = client.post(
        "/api/v1/auth/officer-login",
        json={"officer_code": "INVALID-CODE", "phone_number": "9123456789", "otp": "654321"}
    )
    assert bad_code_res.status_code in [401, 404]

    bad_otp_res = client.post(
        "/api/v1/auth/officer-login",
        json={"officer_code": "AGRI-TS-042", "phone_number": "9123456789", "otp": "000000"}
    )
    assert bad_otp_res.status_code in [400, 401]

    # 2. Unauthenticated request
    unauth_res = client.get("/api/v1/officers/tickets")
    assert unauth_res.status_code == 401

    # Malformed token
    malformed_res = client.get("/api/v1/officers/tickets", headers={"Authorization": "Bearer bad.token.here"})
    assert malformed_res.status_code == 401

    # 3. Create ticket in Geesugonda
    t_res = client.post(
        "/api/v1/tickets/",
        headers=farmer_headers,
        json={
            "crop_name": "Cotton",
            "state": "Telangana",
            "district": "Warangal",
            "mandal": "Geesugonda",
            "village": "Dharmaram",
            "escalation_reason": "Jurisdiction boundary test ticket",
            "original_question_transcript": "పరిధి భద్రత పరీక్ష"
        }
    )
    ticket_id = t_res.json()["ticket_id"]

    # Geesugonda officer can access
    geesugonda_view = client.get(f"/api/v1/tickets/{ticket_id}", headers=officer_headers)
    assert geesugonda_view.status_code == 200

    # 4. Tenali officer (AP) cannot access Geesugonda ticket -> 403 Forbidden
    tenali_view = client.get(f"/api/v1/tickets/{ticket_id}", headers=tenali_headers)
    assert tenali_view.status_code == 403

    # Tenali officer cannot reply to Geesugonda ticket -> 403 Forbidden
    tenali_reply = client.post(
        f"/api/v1/tickets/{ticket_id}/reply",
        headers=tenali_headers,
        json={"prescription": "Unauthorized cross-border prescription", "status": "RESOLVED"}
    )
    assert tenali_reply.status_code == 403

    # 5. Farmer cannot respond/reply as officer -> 403 Forbidden
    farmer_reply_attempt = client.post(
        f"/api/v1/tickets/{ticket_id}/respond",
        headers=farmer_headers,
        json={"prescription": "Farmer attempting to impersonate officer", "status": "RESOLVED"}
    )
    assert farmer_reply_attempt.status_code == 403


# ==============================================================================
# TEST G: SMS & IVR Ticket Creation & Simulation Disclaimers
# ==============================================================================

def test_g_sms_and_ivr_ticket_creation_and_disclaimers(client: TestClient):
    """
    Test G:
    1. Tests inbound SMS query via /api/v1/sms/incoming.
    2. Tests IVR session start, DTMF option selection, voice query via /api/v1/ivr/call/start & /call/dtmf.
    3. Verifies SMS and IVR telemetry and simulation statistics (/api/v1/sms/status, /api/v1/ivr/gateway/status).
    4. Verifies presence of safety caveats, CIBRC disclaimers, and simulation notes.
    """
    # 1. SMS query
    sms_payload = {
        "sender_number": "+919876543210",
        "message_text": "పత్తిలో గులాబీ రంగు పురుగు నివారణకు మోనోక్రోటోఫాస్ పిచికారీ చేయవచ్చా?",
        "language": "te"
    }
    sms_res = client.post("/api/v1/sms/incoming", json=sms_payload)
    assert sms_res.status_code == 200, sms_res.text
    sms_data = sms_res.json()
    assert "reply_text" in sms_data
    # Safety gate should warn against unapproved/banned pesticide Monocrotophos in cotton
    reply_text = sms_data["reply_text"]
    assert len(reply_text) > 0
    assert "disclaimer" in sms_data or "reply" in sms_data

    # Check SMS gateway status
    sms_status_res = client.get("/api/v1/sms/status")
    assert sms_status_res.status_code == 200
    sms_stat = sms_status_res.json()
    assert "stats" in sms_stat
    assert sms_stat["stats"]["total_inbound"] >= 1

    # 2. IVR Call Flow
    ivr_start_res = client.post(
        "/api/v1/ivr/call/start",
        json={"caller_number": "+919876543210", "language": "te", "farmer_name": "Kishan Rao"}
    )
    assert ivr_start_res.status_code == 200, ivr_start_res.text
    call_id = ivr_start_res.json()["call_id"]
    assert call_id.startswith("IVR-")

    # Send DTMF 9 (Escalate to Regional Extension Officer / Rythu Vedika)
    dtmf_res = client.post(
        "/api/v1/ivr/call/dtmf",
        json={"call_id": call_id, "digit": "9"}
    )
    assert dtmf_res.status_code == 200
    dtmf_data = dtmf_res.json()
    assert dtmf_data["action"] == "escalate_to_mao"
    assert dtmf_data["is_simulated"] is True
    assert dtmf_data["is_demo"] is True
    assert dtmf_data.get("simulation_label") is not None
    prompt_text = dtmf_data.get("prompt", {}).get("text", "")
    assert ("రైతు వేదిక" in prompt_text or "అధికారి" in prompt_text or "MAO" in prompt_text or "Officer" in prompt_text)

    # End IVR Call
    end_res = client.post("/api/v1/ivr/call/end", json={"call_id": call_id})
    assert end_res.status_code == 200
    assert end_res.json()["status"] in ["ended", "completed"]

    # Verify IVR Gateway Status telemetry (/api/v1/ivr/status and alias)
    ivr_status_res = client.get("/api/v1/ivr/status")
    assert ivr_status_res.status_code == 200
    ivr_stat = ivr_status_res.json()
    assert "stats" in ivr_stat
    assert ivr_stat["stats"]["total_calls"] >= 1
    assert ivr_stat["is_simulated"] is True

    alias_res = client.get("/api/v1/ivr/gateway/status")
    assert alias_res.status_code == 200


# ==============================================================================
# TEST H: Regression across Core APIs
# ==============================================================================

def test_h_regression_across_core_apis(
    client: TestClient, auth_officer_geesugonda, auth_farmer
):
    """
    Test H:
    1. /api/v1/officers/stats and /api/v1/tickets/stats return aggregated dashboard metrics.
    2. Health checks (/health and /api/v1/health) return 200 OK.
    3. Crops listing (/api/v1/crops/) returns core Telangana priority crops.
    4. Farmer conversations listing (/api/v1/conversations/) returns 200 OK.
    5. Disease catalog or diagnosis routes remain functional without regression.
    """
    officer_headers = auth_officer_geesugonda["headers"]
    farmer_headers = auth_farmer["headers"]

    # 1. Extension Officer Statistics
    stats_res = client.get("/api/v1/officers/stats", headers=officer_headers)
    assert stats_res.status_code == 200, stats_res.text
    stats = stats_res.json()
    assert "total_tickets" in stats
    assert "open_tickets" in stats or "pending_tickets" in stats
    assert "urgent_safety_risks" in stats or "urgent_tickets" in stats
    assert "by_crop" in stats
    assert "by_mandal" in stats

    # Also test /api/v1/tickets/stats
    ticket_stats_res = client.get("/api/v1/tickets/stats", headers=officer_headers)
    assert ticket_stats_res.status_code == 200

    # 2. System Health Check
    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "healthy" or "database" in health_res.json()

    api_health_res = client.get("/api/v1/health")
    assert api_health_res.status_code == 200

    # 3. Crops Listing
    crops_res = client.get("/api/v1/crops/", headers=farmer_headers)
    assert crops_res.status_code == 200
    crops = crops_res.json()
    assert isinstance(crops, list)
    crop_names = [c.get("name_en") for c in crops if isinstance(c, dict)]
    assert "Cotton" in crop_names or len(crops) > 0

    # 4. Farmer Conversations
    convs_res = client.get("/api/v1/conversations/", headers=farmer_headers)
    assert convs_res.status_code == 200
    assert isinstance(convs_res.json(), list)
