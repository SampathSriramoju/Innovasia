from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime

class TicketMessageCreate(BaseModel):
    content: str = Field(..., min_length=1)
    msg_type: Optional[str] = "text" # 'text', 'image', 'audio', 'prescription'
    media_url: Optional[str] = None
    status: Optional[str] = None # Optional status override by officer (e.g. 'in_progress', 'replied')

class TicketStatusUpdate(BaseModel):
    status: str

class TicketCreate(BaseModel):
    crop_name: Optional[str] = "Cotton"
    state: Optional[str] = "Telangana"
    district: Optional[str] = "Warangal"
    mandal: Optional[str] = "Geesugonda"
    village: Optional[str] = "Dharmaram"
    escalation_reason: str
    original_question_transcript: str
    conversation_id: Optional[str] = None
    audio_recording_url: Optional[str] = None
    attached_image_urls: Optional[List[str]] = []
    priority: Optional[str] = "high"
    client_ticket_id: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_accuracy: Optional[float] = None
    location_timestamp: Optional[datetime] = None
    accuracy: Optional[float] = None
    timestamp: Optional[int] = None

class TicketRespond(BaseModel):
    prescription: Optional[str] = None
    content: Optional[str] = None
    reply: Optional[str] = None
    officer_notes: Optional[str] = None
    action_type: Optional[str] = "chemical"
    status: Optional[str] = "resolved"

    def get_content(self) -> str:
        text = self.prescription or self.content or self.reply
        if not text:
            raise ValueError("Prescription or reply content is required.")
        return text

    def normalized_status(self) -> str:
        value = (self.status or "RESOLVED").strip().upper()
        allowed = {
            "OPEN", "PENDING", "IN_PROGRESS", "IN_REVIEW", "UNDER_REVIEW",
            "RESPONDED", "REPLIED", "WAITING_FOR_FARMER", "WAITING_FOR_OFFICER",
            "RESOLVED", "CLOSED"
        }
        if value not in allowed:
            # Map aliases
            alias_map = {
                "INPROGRESS": "IN_PROGRESS",
                "UNDERREVIEW": "IN_REVIEW",
                "INREVIEW": "IN_REVIEW",
            }
            if value in alias_map:
                return alias_map[value]
            raise ValueError(f"Unsupported ticket status '{self.status}'. Allowed: {sorted(list(allowed))}")
        return value

class OfflineSyncItem(BaseModel):
    client_uuid: str
    question_text: str
    crop: Optional[str] = None
    crop_name: Optional[str] = None
    language: Optional[str] = "te"
    image_url: Optional[str] = None
    created_at_epoch: Optional[int] = None
    conversation_id: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    accuracy: Optional[float] = None
    village: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None

class OfflineSyncRequest(BaseModel):
    pending_tickets: List[OfflineSyncItem]

class FarmerDossier(BaseModel):
    id: Optional[str] = None
    name: str = "Farmer"
    phone: str = ""
    village: str = "Dharmaram"
    mandal: str = "Geesugonda"
    district: str = "Warangal"
    state: str = "Telangana"
    land_size_acres: float = 3.5
    soil_type: Optional[str] = "Black Cotton"
    primary_crop: Optional[str] = "Cotton"

class ExifVerification(BaseModel):
    latitude: float = 17.9689
    longitude: float = 79.5941
    location_name: str = "Field Inspection, Geesugonda"
    captured_at: Optional[str] = None
    device_model: str = "Farmer Smartphone"
    camera_make: Optional[str] = "Android Mobile Camera"
    is_timestamp_verified: bool = True
    is_gps_verified: bool = True
    is_device_sanitized: bool = True
    tamper_check_status: str = "passed"
    location_accuracy: Optional[float] = None

class PhotoAnnotation(BaseModel):
    id: str
    label: str
    x: float
    y: float
    severity: Optional[str] = "moderate"
    description: Optional[str] = None

class AttachedPhoto(BaseModel):
    url: str
    thumbnail_url: Optional[str] = None
    caption: Optional[str] = None
    tag: Optional[str] = "leaf_dorsal"
    exif: Optional[ExifVerification] = None
    annotations: Optional[List[PhotoAnnotation]] = None

class TicketChatMessage(BaseModel):
    id: str
    ticket_id: str
    sender_id: str
    sender_type: str # 'FARMER', 'OFFICER', 'AI'
    sender_name: str
    msg_type: str = "text"
    content: str
    media_url: Optional[str] = None
    created_at: Optional[str] = None

class TicketSummaryResponse(BaseModel):
    id: str
    ticket_number: str
    farmer_id: str
    farmer_name: str
    farmer_phone: str
    state: str
    district: str
    mandal: str
    village: Optional[str] = None
    status: str
    priority: str
    crop_name: Optional[str] = None
    escalation_reason: str
    original_question_transcript: str
    resolution_prescription: Optional[str] = None
    officer_response: Optional[str] = None
    photo_url: Optional[str] = None
    attached_image_urls: List[str] = []
    has_photo: bool = False
    audio_recording_url: Optional[str] = None
    has_audio: bool = False
    client_ticket_id: Optional[str] = None
    synced_at: Optional[str] = None
    created_at: Optional[str] = None
    resolved_at: Optional[str] = None
    farmer_latitude: Optional[float] = None
    farmer_longitude: Optional[float] = None
    farmer_location_accuracy: Optional[float] = None
    farmer_location_timestamp: Optional[str] = None
    assigned_officer_id: Optional[str] = None
    assigned_officer_name: Optional[str] = None
    assigned_officer_phone: Optional[str] = None
    assigned_officer_code: Optional[str] = None
    assigned_distance_km: Optional[float] = None

class TicketDetailResponse(BaseModel):
    id: str
    ticket_number: str
    state: str
    district: str
    mandal: str
    village: Optional[str] = None
    crop_name: Optional[str] = None
    farmer: FarmerDossier
    status: str
    priority: str
    escalation_reason: str
    original_question_transcript: str
    audio_recording_url: Optional[str] = None
    has_audio: bool = False
    photo_url: Optional[str] = None
    attached_image_urls: List[str] = []
    photos: List[AttachedPhoto] = []
    has_photo: bool = False
    exif_verification: Optional[ExifVerification] = None
    resolution_prescription: Optional[str] = None
    officer_response: Optional[str] = None
    messages: List[TicketChatMessage] = []
    client_ticket_id: Optional[str] = None
    synced_at: Optional[str] = None
    created_at: Optional[str] = None
    resolved_at: Optional[str] = None
    farmer_latitude: Optional[float] = None
    farmer_longitude: Optional[float] = None
    farmer_location_accuracy: Optional[float] = None
    farmer_location_timestamp: Optional[str] = None
    assigned_officer_id: Optional[str] = None
    assigned_officer_name: Optional[str] = None
    assigned_officer_phone: Optional[str] = None
    assigned_officer_code: Optional[str] = None
    assigned_distance_km: Optional[float] = None

class TicketMetricsResponse(BaseModel):
    total_tickets: int
    open_tickets: int
    urgent_safety_risks: int
    awaiting_review: int
    in_progress: int
    resolved_tickets: int
    closed_tickets: int
    by_mandal: Dict[str, int] = {}
    by_crop: Dict[str, int] = {}
    by_priority: Dict[str, int] = {}
