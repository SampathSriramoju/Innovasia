import uuid
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.main import app
from app.database.base import Base
from app.database.session import get_db
from app.database.models import User, FarmerProfile, ExtensionOfficer, AgriculturalTicket
from app.core.security import create_access_token


@pytest.fixture
def msg_client_and_users():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    db = TestingSessionLocal()
    farmer_id = f"farmer-{uuid.uuid4()}"
    other_farmer_id = f"farmer-{uuid.uuid4()}"
    officer_id = f"officer-{uuid.uuid4()}"
    other_officer_id = f"officer-{uuid.uuid4()}"

    farmer = User(
        id=farmer_id,
        phone_number="9876500001",
        full_name="Ramesh Reddy",
        role="farmer",
        preferred_lang="te",
        is_active=True,
        is_verified=True,
    )
    other_farmer = User(
        id=other_farmer_id,
        phone_number="9876500002",
        full_name="Suresh Kumar",
        role="farmer",
        preferred_lang="hi",
        is_active=True,
        is_verified=True,
    )
    officer = User(
        id=officer_id,
        phone_number="9000000001",
        full_name="Dr. Anita Rao",
        role="extension_officer",
        preferred_lang="en",
        is_active=True,
        is_verified=True,
    )
    other_officer = User(
        id=other_officer_id,
        phone_number="9000000002",
        full_name="Kiran Verma",
        role="extension_officer",
        preferred_lang="en",
        is_active=True,
        is_verified=True,
    )
    db.add_all([farmer, other_farmer, officer, other_officer])
    db.commit()

    db.add(
        FarmerProfile(
            user_id=farmer_id,
            state="Telangana",
            district="Warangal",
            mandal="Hanamkonda",
            village="Dharmaram",
            soil_type="Black Cotton Soil",
            land_size_acres=3.5,
            crops_data=[{"crop_name": "Cotton"}],
        )
    )
    db.add(
        ExtensionOfficer(
            user_id=officer_id,
            officer_code="MAO-WGL-01",
            designation="Mandal Agricultural Officer (MAO)",
            department="Department of Agriculture",
            assigned_state="Telangana",
            assigned_district="Warangal",
            assigned_mandals=["Hanamkonda"],
            approval_status="APPROVED",
            is_online=True,
        )
    )
    db.add(
        ExtensionOfficer(
            user_id=other_officer_id,
            officer_code="MAO-KHM-02",
            designation="Assistant Director of Agriculture",
            department="Department of Agriculture",
            assigned_state="Telangana",
            assigned_district="Khammam",
            assigned_mandals=["Khammam Rural"],
            approval_status="APPROVED",
            is_online=True,
        )
    )
    ticket_id = f"ticket-{uuid.uuid4()}"
    db.add(
        AgriculturalTicket(
            id=ticket_id,
            ticket_number="BK-TKT-101",
            farmer_id=farmer_id,
            assigned_officer_id=officer_id,
            state="Telangana",
            district="Warangal",
            mandal="Hanamkonda",
            status="PENDING",
            escalation_reason="Pink bollworm check",
            original_question_transcript="Bolls have holes",
        )
    )
    db.commit()
    db.close()

    tokens = {
        "farmer": create_access_token({"sub": farmer_id, "role": "farmer", "phone": "9876500001"}),
        "other_farmer": create_access_token({"sub": other_farmer_id, "role": "farmer", "phone": "9876500002"}),
        "officer": create_access_token({"sub": officer_id, "role": "extension_officer", "phone": "9000000001"}),
        "other_officer": create_access_token({"sub": other_officer_id, "role": "extension_officer", "phone": "9000000002"}),
    }
    ids = {
        "farmer_id": farmer_id,
        "other_farmer_id": other_farmer_id,
        "officer_id": officer_id,
        "other_officer_id": other_officer_id,
        "ticket_id": ticket_id,
    }

    with TestClient(app) as client:
        yield client, tokens, ids

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_full_whatsapp_style_messaging_flow_and_security(msg_client_and_users):
    client, tokens, ids = msg_client_and_users
    officer_headers = {"Authorization": f"Bearer {tokens['officer']}"}
    farmer_headers = {"Authorization": f"Bearer {tokens['farmer']}"}
    other_farmer_headers = {"Authorization": f"Bearer {tokens['other_farmer']}"}
    other_officer_headers = {"Authorization": f"Bearer {tokens['other_officer']}"}

    # 1. Officer searches for farmer by name and by phone; farmer cannot search
    assert client.get("/api/v1/messages/farmers/search?q=Ramesh", headers=farmer_headers).status_code == 403
    res_name = client.get("/api/v1/messages/farmers/search?q=Ramesh", headers=officer_headers)
    assert res_name.status_code == 200
    assert len(res_name.json()["farmers"]) == 1
    assert res_name.json()["farmers"][0]["id"] == ids["farmer_id"]

    res_phone = client.get("/api/v1/messages/farmers/search?q=9876500001", headers=officer_headers)
    assert res_phone.status_code == 200
    assert res_phone.json()["farmers"][0]["full_name"] == "Ramesh Reddy"

    # 2. Officer opens farmer profile and clicks "Message Farmer" (links ticket, avoids duplicates)
    prof_res = client.get(f"/api/v1/messages/farmers/{ids['farmer_id']}", headers=officer_headers)
    assert prof_res.status_code == 200
    assert prof_res.json()["district"] == "Warangal"
    assert prof_res.json()["primary_crop"] == "Cotton"

    conv_res1 = client.post(
        "/api/v1/messages/conversations",
        headers=officer_headers,
        json={"farmer_id": ids["farmer_id"], "related_ticket_id": ids["ticket_id"]},
    )
    assert conv_res1.status_code == 200
    assert conv_res1.json()["created"] is True
    conv_id = conv_res1.json()["conversation"]["id"]
    assert conv_res1.json()["conversation"]["related_ticket_number"] == "BK-TKT-101"

    # Duplicate conversation prevention
    conv_res2 = client.post(
        "/api/v1/messages/conversations",
        headers=officer_headers,
        json={"farmer_id": ids["farmer_id"]},
    )
    assert conv_res2.status_code == 200
    assert conv_res2.json()["created"] is False
    assert conv_res2.json()["conversation"]["id"] == conv_id

    # 3. Officer sends a message (verify HTML sanitization & JWT sender identity)
    send_res = client.post(
        f"/api/v1/messages/conversations/{conv_id}/messages",
        headers=officer_headers,
        json={"message_text": "<b>Namaste Ramesh</b>, please check your cotton bolls today.", "sender_id": "spoofed-id"},
    )
    assert send_res.status_code == 200
    msg1 = send_res.json()["message"]
    assert msg1["sender_id"] == ids["officer_id"]
    assert msg1["sender_role"] == "extension_officer"
    assert msg1["message_text"] == "Namaste Ramesh, please check your cotton bolls today."
    assert msg1["read_at"] is None

    # 4. Farmer receives notification & unread count updates
    unread_res = client.get("/api/v1/messages/unread-count", headers=farmer_headers)
    assert unread_res.status_code == 200
    assert unread_res.json()["unread_count"] == 1
    assert unread_res.json()["unread_notifications"] == 1

    notif_res = client.get("/api/v1/messages/notifications", headers=farmer_headers)
    assert notif_res.status_code == 200
    assert len(notif_res.json()["notifications"]) == 1
    assert "Dr. Anita Rao" in notif_res.json()["notifications"][0]["title"]

    # 5. Farmer opens Chats (sees officer name & designation, marks delivered) and replies
    farmer_convs = client.get("/api/v1/messages/conversations", headers=farmer_headers)
    assert farmer_convs.status_code == 200
    conv_list = farmer_convs.json()["conversations"]
    assert len(conv_list) == 1
    assert conv_list[0]["other_party"]["name"] == "Dr. Anita Rao"
    assert "Mandal Agricultural Officer" in conv_list[0]["other_party"]["designation"]
    assert conv_list[0]["last_message"]["delivered_at"] is not None

    reply_res = client.post(
        f"/api/v1/messages/conversations/{conv_id}/messages",
        headers=farmer_headers,
        json={"message_text": "Yes madam, I see pink larvae inside two bolls."},
    )
    assert reply_res.status_code == 200
    msg2 = reply_res.json()["message"]
    assert msg2["sender_id"] == ids["farmer_id"]
    assert msg2["sender_role"] == "farmer"

    # 6. Officer receives reply & sees farmer_recently_contacted + unread count
    officer_convs = client.get("/api/v1/messages/conversations", headers=officer_headers)
    assert officer_convs.status_code == 200
    off_conv = officer_convs.json()["conversations"][0]
    assert off_conv["unread_count"] == 1
    assert off_conv["farmer_recently_contacted"] is True

    officer_unread = client.get("/api/v1/messages/unread-count", headers=officer_headers)
    assert officer_unread.json()["unread_count"] == 1

    # 7. Pagination & complete history
    hist_page = client.get(
        f"/api/v1/messages/conversations/{conv_id}/messages?limit=1&offset=0",
        headers=officer_headers,
    )
    assert hist_page.status_code == 200
    assert hist_page.json()["total"] == 2
    assert hist_page.json()["has_more"] is True
    assert len(hist_page.json()["messages"]) == 1

    hist_all = client.get(
        f"/api/v1/messages/conversations/{conv_id}/messages?limit=50&offset=0",
        headers=farmer_headers,
    )
    assert hist_all.status_code == 200
    assert len(hist_all.json()["messages"]) == 2
    assert hist_all.json()["messages"][0]["id"] == msg1["id"]
    assert hist_all.json()["messages"][1]["id"] == msg2["id"]

    # 8. Read receipts & unread count reset
    read_farmer = client.post(f"/api/v1/messages/conversations/{conv_id}/read", headers=farmer_headers)
    assert read_farmer.status_code == 200
    assert read_farmer.json()["marked_read"] == 1
    assert client.get("/api/v1/messages/unread-count", headers=farmer_headers).json()["unread_count"] == 0

    read_officer = client.post(f"/api/v1/messages/conversations/{conv_id}/read", headers=officer_headers)
    assert read_officer.status_code == 200
    assert read_officer.json()["marked_read"] == 1
    assert client.get("/api/v1/messages/unread-count", headers=officer_headers).json()["unread_count"] == 0

    # Verify read_at is populated on both messages
    final_hist = client.get(
        f"/api/v1/messages/conversations/{conv_id}/messages",
        headers=officer_headers,
    ).json()["messages"]
    assert all(m["read_at"] is not None for m in final_hist)

    # 9. Unauthorized users cannot access the conversation
    for unauth_headers in (other_farmer_headers, other_officer_headers):
        assert client.get(f"/api/v1/messages/conversations/{conv_id}/messages", headers=unauth_headers).status_code == 403
        assert client.post(
            f"/api/v1/messages/conversations/{conv_id}/messages",
            headers=unauth_headers,
            json={"message_text": "Sneaky message"},
        ).status_code == 403
        assert client.post(f"/api/v1/messages/conversations/{conv_id}/read", headers=unauth_headers).status_code == 403
