from typing import List, Optional
from pydantic import BaseModel

class OfficerContactInfo(BaseModel):
    name: str
    officer_code: str
    designation: str
    department: str
    office_location: str
    phone_number: str
    alternate_phone: Optional[str] = None
    official_email: Optional[str] = None
    rythu_vedika: Optional[str] = None
    jurisdiction_mandal: str
    jurisdiction_district: str
    jurisdiction_state: str
    availability_hours: str = "09:30 AM - 05:30 PM (Mon-Fri)"
    is_verified: bool = True

class OfficerLookupResponse(BaseModel):
    query_district: Optional[str] = None
    query_mandal: Optional[str] = None
    query_state: Optional[str] = None
    total_found: int
    data_source: str
    officers: List[OfficerContactInfo]

class OfficerLoginRequest(BaseModel):
    officer_code: str
    phone_number: str
    otp: str

class OfficerProfileResponse(BaseModel):
    id: str
    officer_code: str
    designation: str
    department: str
    assigned_state: str
    assigned_district: str
    assigned_mandals: List[str] = []
    approval_status: str
    employee_id: Optional[str] = None
    official_email: Optional[str] = None
