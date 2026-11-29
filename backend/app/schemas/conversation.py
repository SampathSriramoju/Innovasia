from typing import List, Optional
from pydantic import BaseModel, Field

class ConversationCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    crop: str = "Maize"
    language: str = "te" # 'te', 'hi', 'en'

class MessagePost(BaseModel):
    query_text: str = Field(..., min_length=1)
    transcript: Optional[str] = None
    language: Optional[str] = "te"
    crop: Optional[str] = "Maize"
    pest_or_disease: Optional[str] = None
    chemical_mentioned: Optional[str] = None
    force_escalation: Optional[bool] = False

class ConversationMessageResponse(BaseModel):
    id: str
    sender_type: str
    original_query: Optional[str] = None
    transcript: Optional[str] = None
    response: str
    source_citations: List[str] = []
    language: str
    is_safe: bool
    is_escalated: bool
    ticket_id: Optional[str] = None
    timestamp: Optional[str] = None

class ConversationResponse(BaseModel):
    id: str
    title: str
    crop: str
    language: str
    message_count: int
    escalation_status: str
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

class ConversationDetailResponse(BaseModel):
    id: str
    title: str
    crop: str
    language: str
    message_count: int
    escalation_status: str
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    messages: List[ConversationMessageResponse] = []
