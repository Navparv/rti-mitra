"""
Pydantic schemas for request/response validation.
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from enum import Enum


# ── Enums ──

class LanguageEnum(str, Enum):
    ENGLISH = "English"
    HINDI = "Hindi"
    MARATHI = "Marathi"


class ServiceTierEnum(str, Enum):
    DIGITAL = "digital"
    FULL_SERVICE = "full_service"
    ENTERPRISE = "enterprise"


class ApplicationStatusEnum(str, Enum):
    DRAFT = "draft"
    GENERATED = "generated"
    PAYMENT_PENDING = "payment_pending"
    PAID = "paid"
    PRINTING = "printing"
    DISPATCHED = "dispatched"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    RESPONSE_RECEIVED = "response_received"
    APPEAL_FILED = "appeal_filed"
    CLOSED = "closed"


# ══════════════════════════════════════════
#  Draft Generation
# ══════════════════════════════════════════

class DraftRequest(BaseModel):
    """Input from the multi-step draft wizard on the frontend."""
    grievance: str = Field(..., min_length=10, max_length=5000, description="User's grievance in any language")
    language: LanguageEnum = LanguageEnum.ENGLISH
    department: str = Field(..., min_length=2, max_length=255)
    custom_department: Optional[str] = Field(None, max_length=255)
    location: str = Field(..., min_length=2, max_length=255)
    state: str = Field(default="Maharashtra", max_length=100)
    district: str = Field(default="", max_length=100)
    date_range: Optional[str] = Field(None, max_length=100)
    applicant_name: str = Field(..., min_length=2, max_length=255)
    applicant_address: str = Field(..., min_length=5, max_length=1000)
    applicant_phone: Optional[str] = Field(None, max_length=20)


class IntentClassification(BaseModel):
    """Output of the AI Intent Classifier step."""
    is_rti_eligible: bool
    category: str  # "rti" | "grievance" | "other"
    confidence: float
    reason: str


class ExtractedEntities(BaseModel):
    """Output of the AI Entity Extractor step."""
    department: str
    location: str
    date_range: Optional[str] = None
    specific_records: list[str] = []
    key_issues: list[str] = []


class DraftResponse(BaseModel):
    """Full response after AI draft generation."""
    application_number: str
    draft: str
    pio_info: Optional[str] = None
    pio_address: Optional[str] = None
    intent: IntentClassification
    entities: ExtractedEntities
    refined_grievance: str
    language: LanguageEnum
    service_tier: ServiceTierEnum = ServiceTierEnum.DIGITAL
    # Token usage transparency
    token_usage: Optional["TokenUsageSummary"] = None


# ══════════════════════════════════════════
#  PIO Lookup
# ══════════════════════════════════════════

class PIOSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    state: Optional[str] = None
    district: Optional[str] = None


class PIORecord(BaseModel):
    id: Optional[str] = None
    department: str
    officer_name: Optional[str] = None
    designation: Optional[str] = None
    address: str
    state: str
    district: str
    taluka: Optional[str] = None
    pincode: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    tags: list[str] = []
    relevance_score: Optional[float] = None


class PIOSearchResponse(BaseModel):
    results: list[PIORecord]
    total: int
    query: str


class PIOAICitation(BaseModel):
    url: str
    title: str = ""


class PIOAISearchResponse(BaseModel):
    results: list[PIORecord]
    total: int
    query: str
    summary: str = ""
    guidance: Optional[str] = None  # Personalized PIO recommendation based on user's issue
    appellate_authority: Optional[str] = None
    citations: list[PIOAICitation] = []
    powered_by: str = "openai_web_search"
    token_usage: Optional["TokenUsageSummary"] = None


# ══════════════════════════════════════════
#  Application Tracking
# ══════════════════════════════════════════

class TimelineEventSchema(BaseModel):
    event: str
    description: Optional[str] = None
    is_completed: bool = False
    date: Optional[str] = None


class ApplicationSummary(BaseModel):
    id: str
    application_number: str
    subject: str
    department: str
    status: ApplicationStatusEnum
    service_tier: ServiceTierEnum
    filed_date: str
    tracking_id: Optional[str] = None
    delivery_date: Optional[str] = None
    timeline: list[TimelineEventSchema] = []
    generated_draft: Optional[str] = None
    language: Optional[str] = None
    location: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None


class TrackingResponse(BaseModel):
    applications: list[ApplicationSummary]
    total: int
    stats: dict  # {total_filed, delivered, in_transit, responses}


class DraftUpdateRequest(BaseModel):
    """Request body for saving edits to a draft."""
    draft: str = Field(..., min_length=1, max_length=50000, description="Updated draft content")


class DraftUpdateResponse(BaseModel):
    """Response after saving draft edits."""
    success: bool
    application_number: str
    message: str


# ══════════════════════════════════════════
#  Payments
# ══════════════════════════════════════════

class CreateOrderRequest(BaseModel):
    application_id: str
    service_tier: ServiceTierEnum


class CreateOrderResponse(BaseModel):
    razorpay_order_id: str
    amount: int  # in paise
    currency: str = "INR"
    key_id: str


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    application_id: str


class PaymentResponse(BaseModel):
    success: bool
    message: str
    application_number: Optional[str] = None


# ══════════════════════════════════════════
#  Notifications
# ══════════════════════════════════════════

class NotificationRequest(BaseModel):
    phone: str
    message: str
    channel: str = "sms"  # "sms" | "whatsapp"


class NotificationResponse(BaseModel):
    success: bool
    message_sid: Optional[str] = None


# ══════════════════════════════════════════
#  Users
# ══════════════════════════════════════════

class UserCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = None
    address: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None


class UserResponse(BaseModel):
    id: str
    full_name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    picture_url: Optional[str] = None
    auth_provider: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    created_at: datetime


# ══════════════════════════════════════════
#  Health / Generic
# ══════════════════════════════════════════

class HealthResponse(BaseModel):
    status: str = "healthy"
    version: str = "1.0.0"
    environment: str = "development"


# ══════════════════════════════════════════
#  Token Usage & Transparent Pricing
# ══════════════════════════════════════════

class TokenUsageSummary(BaseModel):
    """Returned with every AI response so users see what they consumed."""
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    ai_cost_inr: float = 0.0
    platform_fee_inr: float = 0.0
    total_cost_inr: float = 0.0
    model: str = ""
    steps: list[dict] = []   # per-step breakdown: [{feature, model, in, out, cost}]


class TokenUsageDetail(BaseModel):
    """Single API call record for usage history."""
    id: str
    feature: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_inr: float
    date: Optional[str] = None


class UserUsageResponse(BaseModel):
    """Full usage dashboard data for a user."""
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int
    total_ai_cost_inr: float
    total_api_calls: int
    by_feature: list[dict]
    recent_usage: list[dict]


class TransparentPricingResponse(BaseModel):
    """Public pricing breakdown — no secrets."""
    philosophy: str
    usd_to_inr_rate: float
    ai_token_pricing: dict
    platform_fees: dict
    physical_service_fees: dict
    gateway_fee_percent: float
    estimates: dict
    free_tier: dict


class InvoiceBreakdown(BaseModel):
    """Line-item invoice for any operation."""
    ai_token_cost: float
    platform_fee: float
    physical_fees: dict = {}
    physical_total: float = 0.0
    subtotal: float
    gateway_fee: float
    gateway_fee_percent: float
    total_inr: float
