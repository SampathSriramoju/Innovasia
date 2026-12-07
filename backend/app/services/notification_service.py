import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set
from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.database.models import DeviceToken, UserNotification

logger = logging.getLogger("bolkisan")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class WebSocketConnectionManager:
    """Tracks active WebSocket connections per user_id for real-time messaging."""

    def __init__(self) -> None:
        self._connections: Dict[str, Set[WebSocket]] = {}

    async def connect(self, user_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        if user_id not in self._connections:
            self._connections[user_id] = set()
        self._connections[user_id].add(websocket)

    def disconnect(self, user_id: str, websocket: WebSocket) -> None:
        conns = self._connections.get(user_id)
        if not conns:
            return
        conns.discard(websocket)
        if not conns:
            self._connections.pop(user_id, None)

    def is_user_online(self, user_id: str) -> bool:
        return bool(self._connections.get(user_id))

    async def send_to_user(self, user_id: str, payload: Dict[str, Any]) -> None:
        conns = list(self._connections.get(user_id, ()))
        if not conns:
            return
        dead: List[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(user_id, ws)


ws_manager = WebSocketConnectionManager()


def _send_fcm_push_safe(tokens: List[str], title: str, body: str, data: Dict[str, str]) -> None:
    """Best-effort FCM push if firebase_admin is installed and initialized."""
    if not tokens:
        return
    try:
        import firebase_admin  # type: ignore
        from firebase_admin import messaging  # type: ignore
        if not getattr(firebase_admin, "_apps", None):
            return
        for tok in tokens:
            try:
                msg = messaging.Message(
                    notification=messaging.Notification(title=title, body=body),
                    data=data,
                    token=tok,
                )
                messaging.send(msg)
            except Exception as exc:
                logger.debug("FCM send skipped/failed for token: %s", exc)
    except ImportError:
        # Firebase Admin SDK not configured in this environment
        return
    except Exception as exc:
        logger.debug("FCM unavailable: %s", exc)


async def notify_new_message(
    db: Session,
    recipient_id: str,
    title: str,
    body: str,
    conversation_id: str,
    message_payload: Dict[str, Any],
) -> UserNotification:
    """Persists an in-app notification, pushes over WebSocket, and attempts FCM if configured."""
    notif = UserNotification(
        user_id=recipient_id,
        type="direct_message",
        title=title[:200],
        body=body[:500],
        conversation_id=conversation_id,
        is_read=False,
        created_at=utc_now(),
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)

    # Real-time WebSocket delivery
    await ws_manager.send_to_user(
        recipient_id,
        {
            "event": "new_message",
            "conversation_id": conversation_id,
            "message": message_payload,
            "notification": {
                "id": notif.id,
                "title": notif.title,
                "body": notif.body,
                "conversation_id": notif.conversation_id,
                "is_read": notif.is_read,
                "created_at": notif.created_at.isoformat(),
            },
        },
    )

    # Best-effort FCM push without blocking or failing the request
    device_tokens = [
        row.token
        for row in db.query(DeviceToken).filter(DeviceToken.user_id == recipient_id).all()
        if row.token
    ]
    if device_tokens:
        await asyncio.to_thread(
            _send_fcm_push_safe,
            device_tokens,
            notif.title,
            notif.body,
            {"conversation_id": conversation_id, "type": "direct_message"},
        )

    return notif
