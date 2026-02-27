"""
Pydantic schemas for request/response validation.
"""

from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from enum import Enum


# ── Enums ──

class LanguageEnum(str, Enum):
    ENGLISH = "English"
    HINDI = "Hindi"
    MARATHI = "Marathi"
    GUJARATI = "Gujarati"
    BENGALI = "Bengali"
    TAMIL = "Tamil"
    TELUGU = "Telugu"
    KANNADA = "Kannada"
    MALAYALAM = "Malayalam"
    ODIA = "Odia"
    ASSAMESE = "Assamese"
    PUNJABI = "Punjabi"
    KONKANI = "Konkani"
    MANIPURI = "Manipuri"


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


class FilingMethodEnum(str, Enum):
    SELF = "self"
    EMAIL = "email"
    EFILING = "efiling"
    POST = "post"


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
    attachments: Optional[list[dict]] = None  # Each item: {id, filename, doc_name, doc_description, text_content}
    quality_mode: str = Field(default="standard", description="Generation quality: quick, standard, professional, premium")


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
    courier_service: Optional[str] = None
    dispatch_notes: Optional[str] = None
    dispatched_at: Optional[str] = None
    delivery_date: Optional[str] = None
    filing_method: Optional[str] = None
    pio_email: Optional[str] = None
    filed_at: Optional[str] = None
    response_deadline: Optional[str] = None
    timeline: list[TimelineEventSchema] = []
    responses: list["RTIResponseSchema"] = []
    attachments: list["AttachmentSchema"] = []
    generated_draft: Optional[str] = None
    language: Optional[str] = None
    location: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    is_shared: bool = False
    share_token: Optional[str] = None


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


# ══════════════════════════════════════════
#  Response Tracking
# ══════════════════════════════════════════

class RTIResponseSchema(BaseModel):
    """Schema for a PIO response record."""
    id: str
    response_type: str  # "interim" | "final" | "transfer" | "rejection" | "partial"
    received_date: str
    summary: Optional[str] = None
    full_text: Optional[str] = None
    is_satisfactory: Optional[bool] = None
    notes: Optional[str] = None
    attachment_ids: Optional[str] = None
    created_at: Optional[str] = None


class CreateResponseRequest(BaseModel):
    """Request to record a new PIO response."""
    response_type: str = Field(..., description="interim | final | transfer | rejection | partial")
    received_date: str = Field(..., description="Date response was received (YYYY-MM-DD)")
    summary: Optional[str] = Field(None, max_length=2000)
    full_text: Optional[str] = Field(None, max_length=50000)
    is_satisfactory: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=5000)
    attachment_ids: Optional[str] = None


class UpdateResponseRequest(BaseModel):
    """Request to update an existing PIO response."""
    response_type: Optional[str] = None
    received_date: Optional[str] = None
    summary: Optional[str] = None
    full_text: Optional[str] = None
    is_satisfactory: Optional[bool] = None
    notes: Optional[str] = None
    attachment_ids: Optional[str] = None


# ══════════════════════════════════════════
#  Filing & Delivery
# ══════════════════════════════════════════

class FileViaEmailRequest(BaseModel):
    """Request to send RTI via email to PIO."""
    application_number: str
    pio_email: str = Field(..., description="PIO's email address")
    cc_self: bool = True  # CC to user's own email
    custom_message: Optional[str] = None


class SetFilingMethodRequest(BaseModel):
    """Mark how the user filed their RTI."""
    filing_method: FilingMethodEnum
    pio_email: Optional[str] = None
    filed_date: Optional[str] = None  # YYYY-MM-DD


class RequestFilingAssistanceRequest(BaseModel):
    """User requests filing on their behalf."""
    application_number: str
    pio_email: Optional[str] = Field(None, description="PIO email if known")
    notes: Optional[str] = Field(None, max_length=1000, description="Any special instructions")
    review_draft: bool = Field(False, description="Whether user wants draft reviewed for formatting & grammar before filing")


# ══════════════════════════════════════════
#  Attachment Schema
# ══════════════════════════════════════════

class AttachmentSchema(BaseModel):
    """Schema for an attachment record."""
    id: str
    filename: str
    url: Optional[str] = None
    doc_name: Optional[str] = None
    doc_description: Optional[str] = None
    content_type: Optional[str] = None
    uploaded_at: Optional[str] = None


# ══════════════════════════════════════════
#  Appeal Schemas
# ══════════════════════════════════════════

class FirstAppealRequest(BaseModel):
    """Request body for generating a First Appeal under Section 19(1)."""
    application_number: str
    appeal_reason: str = Field(
        ...,
        description="Why the user is filing an appeal: no_response, partial_response, rejection, excessive_fees, other",
    )
    appeal_reason_details: Optional[str] = Field(
        None,
        max_length=2000,
        description="Additional details about why they are appealing",
    )
    language: str = Field("English", description="Language for the appeal document")


class SecondAppealRequest(BaseModel):
    """Request body for generating a Second Appeal under Section 19(3)."""
    application_number: str
    first_appeal_date: Optional[str] = Field(None, description="Date first appeal was filed (YYYY-MM-DD)")
    first_appeal_outcome: Optional[str] = Field(None, description="Outcome of the first appeal")
    appeal_reason: str = Field(
        ...,
        description="Why the user is filing a second appeal",
    )
    appeal_reason_details: Optional[str] = Field(None, max_length=2000)
    language: str = Field("English")


class AppealResponse(BaseModel):
    """Response for appeal generation."""
    appeal_type: str  # "first_appeal" or "second_appeal"
    application_number: str
    appeal_draft: str
    token_usage: Optional[TokenUsageSummary] = None


# ── Lawyer Schemas ──

class LawyerCreate(BaseModel):
    name: str = Field(..., max_length=300)
    slug: str = Field(..., max_length=300)
    email: Optional[str] = None
    phone: Optional[str] = None
    city: str = Field(..., max_length=200)
    state: str = Field(..., max_length=200)
    address: Optional[str] = None
    bar_council_id: Optional[str] = None
    enrollment_year: Optional[int] = None
    specializations: Optional[list[str]] = []
    experience_years: int = 0
    consultation_fee: float = 500.0
    bio: Optional[str] = None
    photo_url: Optional[str] = None
    google_maps_link: Optional[str] = None
    languages: Optional[list[str]] = []
    services: Optional[list[dict]] = None  # [{name, description, price, duration_minutes}]
    is_verified: bool = False
    is_active: bool = True


class LawyerUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=300)
    email: Optional[str] = None
    phone: Optional[str] = None
    city: Optional[str] = Field(None, max_length=200)
    state: Optional[str] = Field(None, max_length=200)
    address: Optional[str] = None
    bar_council_id: Optional[str] = None
    enrollment_year: Optional[int] = None
    specializations: Optional[list[str]] = None
    experience_years: Optional[int] = None
    consultation_fee: Optional[float] = None
    bio: Optional[str] = None
    photo_url: Optional[str] = None
    google_maps_link: Optional[str] = None
    languages: Optional[list[str]] = None
    services: Optional[list[dict]] = None
    is_verified: Optional[bool] = None
    is_active: Optional[bool] = None


class LawyerRegister(BaseModel):
    """Schema for lawyer self-registration."""
    name: str = Field(..., max_length=300)
    phone: Optional[str] = None
    city: str = Field(..., max_length=200)
    state: str = Field(..., max_length=200)
    address: Optional[str] = None
    bar_council_id: Optional[str] = None
    enrollment_year: Optional[int] = None
    specializations: list[str] = []
    experience_years: int = 0
    consultation_fee: float = 500.0
    bio: Optional[str] = None
    photo_url: Optional[str] = None
    google_maps_link: Optional[str] = None
    languages: list[str] = ["English"]
    services: Optional[list[dict]] = None


class LawyerSelfUpdate(BaseModel):
    """Schema for lawyer updating their own profile."""
    name: Optional[str] = Field(None, max_length=300)
    phone: Optional[str] = None
    city: Optional[str] = Field(None, max_length=200)
    state: Optional[str] = Field(None, max_length=200)
    address: Optional[str] = None
    bar_council_id: Optional[str] = None
    enrollment_year: Optional[int] = None
    specializations: Optional[list[str]] = None
    experience_years: Optional[int] = None
    consultation_fee: Optional[float] = None
    bio: Optional[str] = None
    photo_url: Optional[str] = None
    google_maps_link: Optional[str] = None
    languages: Optional[list[str]] = None
    services: Optional[list[dict]] = None


class LawyerResponse(BaseModel):
    id: str
    name: str
    slug: str
    email: Optional[str] = None
    phone: Optional[str] = None
    city: str
    state: str
    address: Optional[str] = None
    bar_council_id: Optional[str] = None
    enrollment_year: Optional[int] = None
    specializations: list[str] = []
    experience_years: int = 0
    consultation_fee: float = 500.0
    bio: Optional[str] = None
    photo_url: Optional[str] = None
    google_maps_link: Optional[str] = None
    languages: list[str] = []
    services: Optional[list[dict]] = None
    is_verified: bool = False
    is_active: bool = True
    rating: float = 0.0
    total_consultations: int = 0
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class LawyerListResponse(BaseModel):
    lawyers: list[LawyerResponse]
    total: int
    page: int
    page_size: int


class LawyerBookingCreate(BaseModel):
    lawyer_id: str
    user_name: Optional[str] = None
    user_email: Optional[str] = None
    user_phone: Optional[str] = None
    notes: Optional[str] = None


class LawyerBookingResponse(BaseModel):
    id: str
    lawyer_id: str
    lawyer_name: Optional[str] = None
    user_name: Optional[str] = None
    user_email: Optional[str] = None
    amount: float
    status: str
    razorpay_order_id: Optional[str] = None
    booked_at: Optional[str] = None


# ── Blog Schemas ──

class BlogPostCreate(BaseModel):
    slug: str = Field(..., max_length=255)
    title: str = Field(..., max_length=500)
    excerpt: Optional[str] = None
    content: str
    category: str = Field(..., max_length=100)
    tags: Optional[list[str]] = []
    meta_title: Optional[str] = Field(None, max_length=200)
    meta_description: Optional[str] = Field(None, max_length=500)
    featured_image: Optional[str] = None
    author: str = "Navparv Team"
    status: str = "draft"


class BlogPostUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=500)
    excerpt: Optional[str] = None
    content: Optional[str] = None
    category: Optional[str] = Field(None, max_length=100)
    tags: Optional[list[str]] = None
    meta_title: Optional[str] = Field(None, max_length=200)
    meta_description: Optional[str] = Field(None, max_length=500)
    featured_image: Optional[str] = None
    author: Optional[str] = None
    status: Optional[str] = None


class BlogPostResponse(BaseModel):
    id: str
    slug: str
    title: str
    excerpt: Optional[str] = None
    content: str
    category: str
    tags: list[str] = []
    meta_title: Optional[str] = None
    meta_description: Optional[str] = None
    featured_image: Optional[str] = None
    author: str
    status: str
    published_at: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class BlogPostListResponse(BaseModel):
    posts: list[BlogPostResponse]
    total: int
    page: int
    page_size: int


# ══════════════════════════════════════════
#  LLM Structured Output Models
#  Used with client.beta.chat.completions.parse()
# ══════════════════════════════════════════

# ── Complaint Service ──

class EscalationStep(BaseModel):
    step: int
    authority: str
    action: str
    timeline: str
    portal_url: Optional[str] = None

class ComplaintAIResponse(BaseModel):
    """Structured response from LLM for complaint generation."""
    authority_name: str
    authority_address: str
    authority_type: str
    authority_portal_url: Optional[str] = None
    complaint_text: str
    escalation_ladder: List[EscalationStep] = []
    confidence: float = Field(ge=0.0, le=1.0)
    important_deadlines: Optional[str] = None


# ── Legal Notice Service ──

class LegalGround(BaseModel):
    law: str
    section: str
    description: str

class LegalNoticeAIResponse(BaseModel):
    """Structured response from LLM for legal notice generation."""
    notice_text: str
    legal_grounds: List[LegalGround] = []
    next_steps: List[str] = []
    confidence: float = Field(ge=0.0, le=1.0)
    notice_type_detected: str


# ── Legal Advisor Service ──

class ApplicableLaw(BaseModel):
    law: str
    section: str
    title: str
    relevance: str

class PossibleAction(BaseModel):
    action: str
    description: str
    authority: str
    timeline: str
    cost: str
    success_likelihood: str
    priority: int

class RiskTimeline(BaseModel):
    risk: str
    probability: str
    timeline: str

class LegalAdvisorAIResponse(BaseModel):
    """Structured response from LLM for legal advisor queries."""
    category: str
    summary: str
    applicable_laws: List[ApplicableLaw] = []
    possible_actions: List[PossibleAction] = []
    risks_and_timelines: List[RiskTimeline] = []
    cost_approximation: Optional[str] = None
    lawyer_needed: bool = False
    lawyer_reason: Optional[str] = None
    limitation_period: Optional[str] = None


# ── Legal Translator Service ──

class KeyObligation(BaseModel):
    obligation: str
    deadline: str
    consequence: str

class Deadline(BaseModel):
    item: str
    date: str
    importance: str

class RiskIfIgnored(BaseModel):
    risk: str
    severity: str
    explanation: str

class SuggestedAction(BaseModel):
    action: str
    priority: str
    description: str

class LegalTranslationAIResponse(BaseModel):
    """Structured response from LLM for legal document translation."""
    document_summary: str
    plain_explanation: str
    key_obligations: List[KeyObligation] = []
    deadlines: List[Deadline] = []
    risks_if_ignored: List[RiskIfIgnored] = []
    suggested_actions: List[SuggestedAction] = []
    red_flags: List[str] = []
    document_type_detected: str


# ── YouTube Analysis Service ──

class YTCommentAnalysisResponse(BaseModel):
    """Structured response from LLM for YouTube comment analysis."""
    rti_relevance_score: float = Field(ge=0.0, le=1.0)
    rti_topics: List[str] = []
    intent: str
    sentiment: str
    language: str
    brief_summary: str


# ── YouTube Draft Reply Service ──

class YTDraftReplyResponse(BaseModel):
    """Structured response from LLM for YouTube reply drafting."""
    draft_reply: str
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str


# ── Document Generator Service ──

class DocumentParty(BaseModel):
    """A structured party in a legal document."""
    role: str  # e.g. "LANDLORD", "TENANT", "DONOR", "TESTATOR"
    name: str
    parent_spouse_name: Optional[str] = None
    age: Optional[int] = None
    address: Optional[str] = None
    id_reference: Optional[str] = None  # PAN / Aadhaar last 4 etc.

class DocumentClause(BaseModel):
    """A single clause/section in a generated legal document."""
    clause_number: str
    title: str
    text: str

class DocumentLegalNote(BaseModel):
    """Legal notes/advisories for a generated document."""
    note: str
    importance: str  # high | medium | low

class DocumentSignatory(BaseModel):
    """Signature block entry for a party or witness."""
    role: str  # "LANDLORD", "TENANT", "WITNESS 1", etc.
    name: str
    label: Optional[str] = None  # "First Party", "Second Party", "Witness"

class DocumentGeneratorAIResponse(BaseModel):
    """Structured response from LLM for legal document generation.
    The AI returns a fully structured document with separate sections
    so that PDF/DOCX renderers can produce beautifully formatted output."""
    document_title: str
    document_type_detected: str

    # ── Structured sections ──
    preamble: str = ""  # Opening text — recitals, "This Agreement is made on ..." etc.
    party_details: List[DocumentParty] = []
    definitions: Optional[str] = None  # Optional definitions / interpretation section
    clauses: List[DocumentClause] = []
    additional_terms: Optional[str] = None  # Any extra terms not fitting into clauses

    # ── Signature & witness blocks ──
    signatories: List[DocumentSignatory] = []
    witness_count: int = 2

    # ── Legal metadata ──
    legal_notes: List[DocumentLegalNote] = []
    stamp_duty_info: Optional[str] = None
    registration_info: Optional[str] = None

    # ── Quality ──
    confidence: float = Field(ge=0.0, le=1.0)

    # ── Full-text fallback (always generated for backward compat & editor) ──
    document_text: str


# ── FIR Drafting Service ──

class ApplicableSection(BaseModel):
    code: str  # "IPC" or "BNS" or special act name
    section: str
    title: str
    description: str
    is_cognizable: bool = True
    is_bailable: bool = True

class FIRAIResponse(BaseModel):
    """Structured response from LLM for FIR generation."""
    fir_text: str
    applicable_sections: List[ApplicableSection] = []
    offence_classification: str  # cognizable_non_bailable | cognizable_bailable | non_cognizable
    jurisdiction_guidance: str
    filing_steps: List[str] = []
    evidence_checklist: List[str] = []
    if_police_refuse: str
    online_filing_info: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)
    important_timelines: Optional[str] = None
