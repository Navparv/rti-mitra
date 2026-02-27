"""
SQLAlchemy ORM models for Navparv.
"""

import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Text, DateTime, Enum, Float,
    ForeignKey, Boolean, Integer, JSON
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import relationship
from app.models.database import Base
import enum


# ── Enums ──

class FilingMethod(str, enum.Enum):
    SELF = "self"          # User files themselves (downloaded PDF)
    EMAIL = "email"        # Sent via email to PIO
    EFILING = "efiling"    # Filed via RTI Online Portal
    POST = "post"          # Print & Post service


class ApplicationStatus(str, enum.Enum):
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


class PaymentStatus(str, enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    REFUNDED = "refunded"


class ServiceTier(str, enum.Enum):
    DIGITAL = "digital"           # ₹49  — PDF + PIO lookup
    FULL_SERVICE = "full_service"  # ₹199 — Print + Stamp + Post
    ENTERPRISE = "enterprise"      # ₹1499/mo — Bulk dashboard


class Language(str, enum.Enum):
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
    # Add more languages as needed


# ── Models ──

class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=True)
    phone = Column(String(20), unique=True, index=True, nullable=True)
    address = Column(Text, nullable=True)
    state = Column(String(100), nullable=True)
    district = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False, nullable=False)

    # Google OAuth fields
    google_id = Column(String(255), unique=True, index=True, nullable=True)
    picture_url = Column(String(500), nullable=True)
    auth_provider = Column(String(50), default="local")  # "google" | "local"

    # Signature (base64 data URI stored directly for MVP; S3 in production)
    signature_data = Column(Text, nullable=True)  # base64 PNG data URI

    # Credits & usage
    credit_balance = Column(Float, default=0.0, nullable=False)  # INR balance
    drafts_generated = Column(Integer, default=0, nullable=False)  # lifetime count

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    applications = relationship("RTIApplication", back_populates="user")
    payments = relationship("Payment", back_populates="user")
    token_usage = relationship("TokenUsage", back_populates="user")
    credit_transactions = relationship("CreditTransaction", back_populates="user")
    donations = relationship("Donation", back_populates="user")
    saved_pios = relationship("SavedPIO", back_populates="user")
    saved_pio_searches = relationship("SavedPIOSearch", back_populates="user")


class EmailOTP(Base):
    """
    Stores OTP codes for email-based authentication.
    OTPs expire after 10 minutes.  Max 5 attempts.
    """
    __tablename__ = "email_otps"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), nullable=False, index=True)
    otp_code = Column(String(6), nullable=False)
    purpose = Column(String(30), default="login")           # "login" | "signup"
    full_name = Column(String(255), nullable=True)           # carried for signup
    attempts = Column(Integer, default=0)
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class RTIApplication(Base):
    __tablename__ = "rti_applications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    application_number = Column(String(30), unique=True, index=True, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    # Input fields
    grievance = Column(Text, nullable=False)
    language = Column(Enum(Language), default=Language.ENGLISH)
    department = Column(String(255), nullable=False)
    location = Column(String(255), nullable=False)
    state = Column(String(100), nullable=False)
    district = Column(String(100), nullable=False)
    date_range = Column(String(100), nullable=True)

    # AI-generated output
    generated_draft = Column(Text, nullable=True)
    refined_grievance = Column(Text, nullable=True)  # After Legal Refiner
    intent_classification = Column(String(50), nullable=True)  # "rti" | "grievance" | "other"
    extracted_entities = Column(JSON, nullable=True)  # {department, location, date_range, ...}

    # PIO information (from RAG lookup)
    pio_name = Column(String(255), nullable=True)
    pio_designation = Column(String(255), nullable=True)
    pio_address = Column(Text, nullable=True)
    pio_department = Column(String(255), nullable=True)

    # Service & Status
    service_tier = Column(Enum(ServiceTier), default=ServiceTier.DIGITAL)
    status = Column(Enum(ApplicationStatus), default=ApplicationStatus.DRAFT)

    # Postal tracking (Tier 2)
    tracking_id = Column(String(50), nullable=True)
    courier_service = Column(String(50), default="india_post")  # "india_post" | "speed_post" | "other"
    dispatch_notes = Column(Text, nullable=True)  # Admin notes about dispatch
    dispatched_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)

    # Team review (Print & Post)
    review_status = Column(String(30), default="not_required")  # "not_required" | "pending" | "reviewed" | "corrected"
    reviewed_by = Column(String(255), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_notes = Column(Text, nullable=True)

    # Filing method & delivery
    filing_method = Column(Enum(FilingMethod), nullable=True)  # how the RTI was filed
    pio_email = Column(String(255), nullable=True)  # PIO email for email filing
    filed_at = Column(DateTime, nullable=True)  # when the RTI was actually filed/sent
    response_deadline = Column(DateTime, nullable=True)  # 30 days after delivery/filing

    # User requests admin to file on their behalf
    filing_assistance_requested = Column(Boolean, default=False, nullable=False, server_default="false")
    filing_assistance_requested_at = Column(DateTime, nullable=True)
    filing_assistance_notes = Column(Text, nullable=True)  # Optional notes from user

    # PIO response (user-submitted) — kept for backward compat; see RTIResponse for detailed tracking
    pio_response_text = Column(Text, nullable=True)
    pio_response_date = Column(DateTime, nullable=True)
    pio_response_satisfied = Column(Boolean, nullable=True)  # True = resolved, False = will appeal

    # Appeal drafts
    first_appeal_draft = Column(Text, nullable=True)
    second_appeal_draft = Column(Text, nullable=True)

    # PDF
    pdf_url = Column(String(500), nullable=True)

    # Sharing
    is_shared = Column(Boolean, default=False, nullable=False, server_default="false")
    share_token = Column(String(64), unique=True, nullable=True, index=True)

    # Version tracking for regeneration
    parent_id = Column(UUID(as_uuid=True), ForeignKey("rti_applications.id"), nullable=True)
    version_number = Column(Integer, default=1)
    quality_mode = Column(String(30), default="standard")  # quick | standard | professional | premium
    generation_metadata = Column(JSON, nullable=True)  # {model, tokens_used, temperature, ...}

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="applications")
    payments = relationship("Payment", back_populates="application")
    timeline_events = relationship("TimelineEvent", back_populates="application", order_by="TimelineEvent.created_at")
    attachments = relationship("Attachment", back_populates="application")
    responses = relationship("RTIResponse", back_populates="application", order_by="RTIResponse.received_date")
    parent = relationship("RTIApplication", remote_side="RTIApplication.id", backref="versions")


class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    application_id = Column(UUID(as_uuid=True), ForeignKey("rti_applications.id"), nullable=False)
    event = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    is_completed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    application = relationship("RTIApplication", back_populates="timeline_events")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    application_id = Column(UUID(as_uuid=True), ForeignKey("rti_applications.id"), nullable=True)

    amount = Column(Float, nullable=False)
    currency = Column(String(10), default="INR")
    service_tier = Column(Enum(ServiceTier), nullable=False)
    status = Column(Enum(PaymentStatus), default=PaymentStatus.PENDING)

    # Razorpay fields
    razorpay_order_id = Column(String(100), nullable=True)
    razorpay_payment_id = Column(String(100), nullable=True)
    razorpay_signature = Column(String(255), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="payments")
    application = relationship("RTIApplication", back_populates="payments")


class TokenUsage(Base):
    """
    Tracks every OpenAI API call — token counts, cost, and which feature used it.
    Enables transparent per-user billing: users pay only for tokens they consume.
    """
    __tablename__ = "token_usage"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    application_id = Column(UUID(as_uuid=True), ForeignKey("rti_applications.id"), nullable=True)

    # What triggered this API call
    feature = Column(String(50), nullable=False)  # "draft_intent", "draft_entities", "draft_refine", "draft_generate", "pio_ai_search"
    model = Column(String(50), nullable=False)     # "gpt-4o", "gpt-4o-mini"

    # Token counts
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    total_tokens = Column(Integer, nullable=False, default=0)

    # Cost in INR (calculated from token pricing)
    cost_inr = Column(Float, nullable=False, default=0.0)

    # Request metadata
    request_id = Column(String(50), nullable=True)   # Groups multi-step pipeline calls
    duration_ms = Column(Integer, nullable=True)      # How long the API call took

    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationship to user who triggered the token usage
    user = relationship("User", back_populates="token_usage")

class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    application_id = Column(UUID(as_uuid=True), ForeignKey("rti_applications.id"), nullable=True)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(100), nullable=True)
    s3_key = Column(String(500), nullable=True)
    url = Column(String(1000), nullable=True)
    # User-provided short name and description for the uploaded document
    doc_name = Column(String(255), nullable=True)
    doc_description = Column(String(1000), nullable=True)
    # Extracted plain-text content (if available) for LLM context
    text_content = Column(Text, nullable=True)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    application = relationship("RTIApplication", back_populates="attachments")
    uploader = relationship("User")


class CreditTransaction(Base):
    """
    Ledger of every credit top-up and deduction.
    type: topup | deduction | refund
    """
    __tablename__ = "credit_transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    type = Column(String(20), nullable=False)  # "topup" | "deduction" | "refund"
    amount = Column(Float, nullable=False)  # positive for topup, negative for deduction
    balance_after = Column(Float, nullable=False)  # snapshot of user balance after tx
    description = Column(String(500), nullable=True)
    feature = Column(String(50), nullable=True)  # e.g. "draft_generation", "pio_ai_search"
    razorpay_payment_id = Column(String(100), nullable=True)  # for top-ups
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="credit_transactions")


class PIODirectory(Base):
    """Pre-loaded PIO officer directory — used for RAG-based lookup."""
    __tablename__ = "pio_directory"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    department = Column(String(255), nullable=False, index=True)
    officer_name = Column(String(255), nullable=True)
    designation = Column(String(255), nullable=True)
    address = Column(Text, nullable=False)
    state = Column(String(100), nullable=False, index=True)
    district = Column(String(100), nullable=False, index=True)
    taluka = Column(String(100), nullable=True)
    pincode = Column(String(10), nullable=True)
    phone = Column(String(20), nullable=True)
    email = Column(String(255), nullable=True)
    tags = Column(JSON, nullable=True)  # ["water", "road", "grampanchayat", ...]
    is_active = Column(Boolean, default=True)
    source = Column(String(50), default="manual")  # "manual" | "ai_search"
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class FeeConfig(Base):
    """
    Admin-configurable fees stored in the database.
    Key-value store: each row is one fee setting.
    The admin console can update these; all backend services read from here.
    """
    __tablename__ = "fee_config"

    key = Column(String(100), primary_key=True, nullable=False)  # e.g. "platform.draft_generation"
    value = Column(Float, nullable=False)                         # e.g. 5.00
    label = Column(String(255), nullable=False)                   # Human-readable label
    category = Column(String(50), nullable=False)                 # "platform" | "physical" | "tier" | "system"
    description = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class DonationStatus(str, enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


class Donation(Base):
    """
    Tracks donations from users/anonymous supporters.
    Separate from Payment, since donations are not tied to services.
    """
    __tablename__ = "donations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)  # nullable for anonymous

    # Donor info (may be filled even without login)
    donor_name = Column(String(255), nullable=True)
    donor_email = Column(String(255), nullable=True)
    donor_message = Column(Text, nullable=True)  # optional support message
    is_anonymous = Column(Boolean, default=False)

    # Payment
    amount = Column(Float, nullable=False)  # INR
    currency = Column(String(10), default="INR")
    status = Column(Enum(DonationStatus), default=DonationStatus.PENDING)

    # Razorpay
    razorpay_order_id = Column(String(100), nullable=True, index=True)
    razorpay_payment_id = Column(String(100), nullable=True)
    razorpay_signature = Column(String(255), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="donations")


class SavedPIO(Base):
    """User-saved PIO search results for quick access later."""
    __tablename__ = "saved_pios"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)

    # PIO details (snapshot at time of save)
    department = Column(String(255), nullable=False)
    officer_name = Column(String(255), nullable=True)
    designation = Column(String(255), nullable=True)
    address = Column(Text, nullable=False)
    state = Column(String(100), nullable=False)
    district = Column(String(100), nullable=False)
    taluka = Column(String(100), nullable=True)
    pincode = Column(String(10), nullable=True)
    phone = Column(String(20), nullable=True)
    email = Column(String(255), nullable=True)
    tags = Column(JSON, nullable=True)

    # Optional user note
    note = Column(Text, nullable=True)

    # Source: "directory" or "ai_search"
    source = Column(String(20), default="directory")

    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="saved_pios")


class SavedPIOSearch(Base):
    """
    Saves an entire PIO AI search — query, summary, guidance,
    appellate authority, citations, and all result PIOs in one unit.
    """
    __tablename__ = "saved_pio_searches"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)

    # Search inputs
    query = Column(String(500), nullable=False)
    state = Column(String(100), nullable=True)
    district = Column(String(100), nullable=True)
    grievance = Column(Text, nullable=True)

    # AI results (snapshot)
    summary = Column(Text, nullable=True)
    guidance = Column(Text, nullable=True)
    appellate_authority = Column(Text, nullable=True)
    citations = Column(JSON, nullable=True)   # [{"url":"...", "title":"..."}]
    results = Column(JSON, nullable=True)     # full PIO result list as JSON

    # Optional user label
    label = Column(String(255), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="saved_pio_searches")


class Enquiry(Base):
    __tablename__ = "enquiries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    organisation = Column(String(255), nullable=True)
    org_type = Column(String(100), nullable=True)
    org_size = Column(String(100), nullable=True)
    services = Column(JSON, nullable=True)
    budget = Column(String(100), nullable=True)
    preferred_contact = Column(String(50), nullable=True)
    email = Column(String(255), nullable=False)
    phone = Column(String(40), nullable=True)
    message = Column(Text, nullable=True)
    status = Column(String(30), default="new")  # new | processed
    processed_by = Column(String(255), nullable=True)
    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class SocialReplyLog(Base):
    """Logs replies posted (or attempted) to social platforms by the marketing agent."""
    __tablename__ = "social_reply_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    platform = Column(String(50), nullable=False, index=True)  # 'x', 'reddit', etc.
    post_id = Column(String(200), nullable=False, index=True)
    username = Column(String(200), nullable=True)
    reply_text = Column(Text, nullable=False)
    posted = Column(Boolean, default=False)
    posted_at = Column(DateTime, nullable=True)
    meta = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class ApprovalQueueItem(Base):
    """Stores candidate replies for human approval before posting."""
    __tablename__ = "approval_queue"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    platform = Column(String(50), nullable=False)
    post_id = Column(String(200), nullable=False)
    username = Column(String(200), nullable=True)
    original_text = Column(Text, nullable=True)
    generated_reply = Column(Text, nullable=False)
    status = Column(String(30), default="pending")  # pending | approved | rejected | posted
    reviewer = Column(String(255), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    meta = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# ── Response Tracking & Reminders ──

class RTIResponse(Base):
    """
    Tracks replies/responses received from the PIO for an RTI application.
    Users can record multiple responses (interim replies, final reply, etc.).
    """
    __tablename__ = "rti_responses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    application_id = Column(UUID(as_uuid=True), ForeignKey("rti_applications.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    response_type = Column(String(50), nullable=False)  # "interim" | "final" | "transfer" | "rejection" | "partial"
    received_date = Column(DateTime, nullable=False)
    summary = Column(Text, nullable=True)  # User's summary of the response
    full_text = Column(Text, nullable=True)  # Full response text (if typed/pasted)
    is_satisfactory = Column(Boolean, nullable=True)  # True = resolved, False = will appeal
    notes = Column(Text, nullable=True)  # User's private notes

    # Attachment references (comma-separated attachment IDs)
    attachment_ids = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    application = relationship("RTIApplication", back_populates="responses")
    user = relationship("User")


class ReminderLog(Base):
    """
    Tracks reminders sent to users about pending RTI responses.
    Prevents duplicate reminders for the same milestone.
    """
    __tablename__ = "reminder_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    application_id = Column(UUID(as_uuid=True), ForeignKey("rti_applications.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    reminder_type = Column(String(50), nullable=False)  # "30_day" | "45_day" | "60_day" | "appeal_eligible"
    channel = Column(String(30), nullable=False)  # "email" | "whatsapp" | "sms"
    sent_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String(30), default="sent")  # "sent" | "failed" | "skipped"
    error_message = Column(Text, nullable=True)

    application = relationship("RTIApplication")
    user = relationship("User")


class Lawyer(Base):
    """
    Lawyer / RTI Advocate directory – profiles for consultation bookings.
    Lawyers sign up via the same User account (Google / OTP) and claim a profile.
    """
    __tablename__ = "lawyers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, unique=True, index=True)
    name = Column(String(300), nullable=False)
    slug = Column(String(300), unique=True, nullable=False, index=True)
    email = Column(String(320), nullable=True)
    phone = Column(String(20), nullable=True)
    city = Column(String(200), nullable=False)
    state = Column(String(200), nullable=False, index=True)
    address = Column(Text, nullable=True)
    bar_council_id = Column(String(100), nullable=True)     # e.g. "MH/123/2015"
    enrollment_year = Column(Integer, nullable=True)         # Year of bar enrollment
    specializations = Column(ARRAY(String), default=[])    # e.g. ["RTI", "Consumer", "Property"]
    experience_years = Column(Integer, default=0)
    consultation_fee = Column(Float, default=500.0)          # INR
    bio = Column(Text, nullable=True)
    photo_url = Column(Text, nullable=True)
    google_maps_link = Column(Text, nullable=True)
    languages = Column(ARRAY(String), default=[])            # e.g. ["Hindi", "English"]
    services = Column(JSON, nullable=True)                   # [{name, description, price, duration_minutes}, ...]
    is_verified = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    rating = Column(Float, default=0.0)
    total_consultations = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("User", foreign_keys=[user_id])


class LawyerBooking(Base):
    """
    Tracks consultation bookings with lawyers.
    """
    __tablename__ = "lawyer_bookings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("lawyers.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    user_name = Column(String(300), nullable=True)
    user_email = Column(String(320), nullable=True)
    user_phone = Column(String(20), nullable=True)
    amount = Column(Float, nullable=False)
    status = Column(String(30), default="pending")  # pending | paid | confirmed | completed | cancelled
    razorpay_order_id = Column(String(100), nullable=True)
    razorpay_payment_id = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    booked_at = Column(DateTime, default=datetime.utcnow)
    confirmed_at = Column(DateTime, nullable=True)

    lawyer = relationship("Lawyer")
    user = relationship("User")


class BlogPost(Base):
    """
    Blog / SEO content engine – stores articles, guides, and tutorials.
    """
    __tablename__ = "blog_posts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug = Column(String(255), unique=True, nullable=False, index=True)
    title = Column(String(500), nullable=False)
    excerpt = Column(Text, nullable=True)
    content = Column(Text, nullable=False)          # HTML content
    category = Column(String(100), nullable=False, index=True)
    tags = Column(ARRAY(String), default=[])
    meta_title = Column(String(200), nullable=True)
    meta_description = Column(String(500), nullable=True)
    featured_image = Column(Text, nullable=True)
    author = Column(String(200), default="Navparv Team")
    status = Column(String(30), default="draft", index=True)  # "draft" | "published"
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class NewsletterSubscriber(Base):
    """
    Newsletter email subscriptions — captures emails for RTI news updates.
    """
    __tablename__ = "newsletter_subscribers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=True)
    is_active = Column(Boolean, default=True)
    source = Column(String(50), default="footer")   # "footer" | "blog" | "contact" etc.
    subscribed_at = Column(DateTime, default=datetime.utcnow)
    unsubscribed_at = Column(DateTime, nullable=True)


# ── YouTube Outreach Agent ──

class YTVideo(Base):
    """
    Discovered YouTube videos related to RTI topics.
    """
    __tablename__ = "yt_videos"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    video_id = Column(String(20), unique=True, nullable=False, index=True)
    title = Column(String(500), nullable=False)
    channel_id = Column(String(50), nullable=True)
    channel_title = Column(String(300), nullable=True)
    description = Column(Text, nullable=True)
    published_at = Column(DateTime, nullable=True)
    view_count = Column(Integer, default=0)
    comment_count = Column(Integer, default=0)
    language = Column(String(20), nullable=True)
    is_processed = Column(Boolean, default=False)
    discovered_at = Column(DateTime, default=datetime.utcnow)

    comments = relationship("YTComment", back_populates="video")


class YTComment(Base):
    """
    YouTube comments fetched for analysis.
    """
    __tablename__ = "yt_comments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    comment_id = Column(String(50), unique=True, nullable=False, index=True)
    video_id = Column(String(20), ForeignKey("yt_videos.video_id"), nullable=False, index=True)
    author = Column(String(200), nullable=True)
    text = Column(Text, nullable=False)
    language = Column(String(20), nullable=True)
    like_count = Column(Integer, default=0)
    published_at = Column(DateTime, nullable=True)

    # AI analysis fields
    rti_relevance_score = Column(Float, nullable=True)
    rti_topics = Column(JSON, nullable=True)  # ["drafting", "appeal", "delay", ...]
    intent = Column(String(50), nullable=True)  # seeking_help | procedural_question | frustration | general_discussion | irrelevant
    sentiment = Column(String(20), nullable=True)  # negative | neutral | positive

    # Ethical eligibility
    eligible_for_reply = Column(Boolean, nullable=True)
    rejection_reason = Column(String(300), nullable=True)

    is_processed = Column(Boolean, default=False)
    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    video = relationship("YTVideo", back_populates="comments")
    drafted_replies = relationship("YTDraftedReply", back_populates="comment")


class YTDraftedReply(Base):
    """
    AI-drafted replies awaiting human review.
    """
    __tablename__ = "yt_drafted_replies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    comment_id = Column(UUID(as_uuid=True), ForeignKey("yt_comments.id"), nullable=False, index=True)
    draft_text = Column(Text, nullable=False)
    ai_confidence = Column(Float, nullable=True)
    ai_reasoning = Column(Text, nullable=True)

    # Review status
    status = Column(String(30), default="pending")  # pending | approved | rejected | posted
    reviewed_by = Column(String(255), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    edit_text = Column(Text, nullable=True)  # admin-edited version (if changed before approval)

    created_at = Column(DateTime, default=datetime.utcnow)

    comment = relationship("YTComment", back_populates="drafted_replies")


class YTAuditLog(Base):
    """
    Audit trail for all YouTube agent actions.
    """
    __tablename__ = "yt_audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    action = Column(String(100), nullable=False)  # discover_videos | ingest_comments | analyze | draft_reply | approve | reject | post
    actor = Column(String(255), nullable=True)  # admin email or "system"
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# ══════════════════════════════════════════
#  Legal Tools Models
# ══════════════════════════════════════════


class LegalNotice(Base):
    """
    AI-generated legal notices for citizens.
    """
    __tablename__ = "legal_notices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    # Notice category
    notice_type = Column(String(50), nullable=False)  # salary | product | tenant | harassment | contract | other

    # Parties
    sender_name = Column(String(255), nullable=False)
    sender_address = Column(Text, nullable=False)
    recipient_name = Column(String(255), nullable=False)
    recipient_address = Column(Text, nullable=False)
    recipient_designation = Column(String(255), nullable=True)

    # Send mode
    send_mode = Column(String(20), default="self")  # self | lawyer

    # Input
    facts = Column(Text, nullable=False)
    language = Column(String(30), default="English")
    relief_sought = Column(Text, nullable=True)
    deadline_days = Column(Integer, default=15)

    # AI output
    generated_notice = Column(Text, nullable=True)
    legal_grounds = Column(JSON, nullable=True)      # [{law, section, description}, ...]
    next_steps = Column(JSON, nullable=True)          # ["Step 1", "Step 2", ...]
    ai_confidence = Column(Float, nullable=True)

    # Filing / delivery
    filing_method = Column(String(30), nullable=True)  # self | email | lawyer | registered_post
    recipient_email = Column(String(255), nullable=True)
    filed_at = Column(DateTime, nullable=True)
    filing_assistance_requested = Column(Boolean, default=False)
    filing_assistance_requested_at = Column(DateTime, nullable=True)
    filing_assistance_notes = Column(Text, nullable=True)

    # Sharing
    is_shared = Column(Boolean, default=False, nullable=False, server_default="false")
    share_token = Column(String(64), unique=True, nullable=True, index=True)

    status = Column(String(30), default="draft")  # draft | finalized | sent
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")


class LegalQuery(Base):
    """
    'What Can I Do Legally?' decision engine queries.
    """
    __tablename__ = "legal_queries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    # Input
    query_text = Column(Text, nullable=False)
    language = Column(String(30), default="English")
    category = Column(String(50), nullable=True)  # employment | consumer | property | criminal | family | other

    # AI-structured output
    applicable_laws = Column(JSON, nullable=True)      # [{law, section, title, relevance}, ...]
    possible_actions = Column(JSON, nullable=True)      # [{action, description, authority, timeline}, ...]
    risks_and_timelines = Column(JSON, nullable=True)   # [{risk, probability, timeline}, ...]
    cost_approximation = Column(Text, nullable=True)
    lawyer_needed = Column(Boolean, nullable=True)
    lawyer_reason = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)               # Plain-language summary

    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User")


class Complaint(Base):
    """
    AI-drafted complaints routed to the correct authority.
    """
    __tablename__ = "complaints"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    # Type
    complaint_type = Column(String(50), nullable=False)  # consumer | banking | telecom | insurance | government | other

    # Complainant
    complainant_name = Column(String(255), nullable=False)
    complainant_address = Column(Text, nullable=False)
    complainant_contact = Column(String(100), nullable=True)

    # Against
    against_entity = Column(String(255), nullable=False)  # Company/person name
    against_details = Column(Text, nullable=True)

    # Input
    facts = Column(Text, nullable=False)
    language = Column(String(30), default="English")
    relief_sought = Column(Text, nullable=True)

    # AI output
    authority_name = Column(String(255), nullable=True)
    authority_address = Column(Text, nullable=True)
    authority_type = Column(String(100), nullable=True)  # Consumer Forum, Banking Ombudsman, etc.
    authority_portal_url = Column(String(500), nullable=True)
    generated_complaint = Column(Text, nullable=True)
    escalation_ladder = Column(JSON, nullable=True)  # [{step, authority, action, timeline}, ...]
    ai_confidence = Column(Float, nullable=True)
    important_deadlines = Column(Text, nullable=True)

    # Filing / delivery (mirrors LegalNotice)
    filing_method = Column(String(30), nullable=True)  # self | email | registered_post
    recipient_email = Column(String(255), nullable=True)
    filed_at = Column(DateTime, nullable=True)
    filing_assistance_requested = Column(Boolean, default=False)
    filing_assistance_requested_at = Column(DateTime, nullable=True)
    filing_assistance_notes = Column(Text, nullable=True)

    status = Column(String(30), default="draft")  # draft | sent | filed | escalated
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")


class LegalTranslation(Base):
    """
    Plain-English translations of legal documents.
    """
    __tablename__ = "legal_translations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    # Input
    original_text = Column(Text, nullable=False)
    document_type = Column(String(50), nullable=False)  # court_order | notice | contract | govt_letter | other
    language = Column(String(30), default="English")

    # AI output
    plain_explanation = Column(Text, nullable=True)
    key_obligations = Column(JSON, nullable=True)      # [{obligation, deadline, consequence}, ...]
    deadlines = Column(JSON, nullable=True)             # [{item, date, importance}, ...]
    risks_if_ignored = Column(JSON, nullable=True)      # [{risk, severity, explanation}, ...]
    suggested_actions = Column(JSON, nullable=True)     # [{action, priority, description}, ...]
    document_summary = Column(Text, nullable=True)      # One-paragraph summary

    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User")


class GeneratedDocument(Base):
    """
    AI-generated legal documents: Rent Agreements, Wills, POA, Affidavits, etc.
    """
    __tablename__ = "generated_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    # Document classification
    document_type = Column(String(50), nullable=False)
    # rent_agreement | will | poa_general | poa_special | affidavit |
    # partnership_deed | promissory_note | gift_deed | nda | employment_offer

    # Parties & context (stored as JSON for flexibility across doc types)
    parties = Column(JSON, nullable=False)  # {party1: {...}, party2: {...}, ...}
    document_details = Column(JSON, nullable=False)  # type-specific fields

    # General metadata
    title = Column(String(500), nullable=True)
    language = Column(String(30), default="English")
    state = Column(String(100), nullable=True)  # Indian state (stamp duty varies)
    city = Column(String(100), nullable=True)

    # AI output
    generated_text = Column(Text, nullable=True)
    clauses = Column(JSON, nullable=True)          # [{clause_number, title, text}, ...]
    legal_notes = Column(JSON, nullable=True)      # [{note, importance}, ...]
    stamp_duty_info = Column(Text, nullable=True)   # State-specific stamp duty guidance
    registration_info = Column(Text, nullable=True) # Registration requirements
    ai_confidence = Column(Float, nullable=True)
    structured_data = Column(JSON, nullable=True)  # {preamble, party_details, definitions, signatories, ...}

    # Version tracking for regeneration
    parent_id = Column(UUID(as_uuid=True), ForeignKey("generated_documents.id"), nullable=True)
    version_number = Column(Integer, default=1)
    quality_mode = Column(String(30), default="standard")  # quick | standard | professional | premium
    generation_metadata = Column(JSON, nullable=True)  # {model, tokens_used, temperature, ...}

    status = Column(String(30), default="draft")  # draft | finalized | downloaded
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")
    parent = relationship("GeneratedDocument", remote_side="GeneratedDocument.id", backref="versions")


class FIR(Base):
    """
    AI-drafted First Information Reports (FIR) for citizens.
    """
    __tablename__ = "firs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    # FIR category
    fir_type = Column(String(50), nullable=False)  # theft | fraud | assault | domestic_violence | cyber_crime | ...

    # Complainant
    complainant_name = Column(String(255), nullable=False)
    complainant_address = Column(Text, nullable=False)
    complainant_contact = Column(String(100), nullable=True)
    complainant_id_reference = Column(String(50), nullable=True)  # Aadhaar/PAN last 4

    # Accused
    accused_name = Column(String(255), nullable=True)
    accused_description = Column(Text, nullable=True)

    # Incident
    incident_date = Column(String(50), nullable=True)
    incident_time = Column(String(50), nullable=True)
    incident_location = Column(Text, nullable=False)
    incident_state = Column(String(100), nullable=True)

    # Input
    facts = Column(Text, nullable=False)
    language = Column(String(30), default="English")
    witnesses = Column(Text, nullable=True)
    property_involved = Column(Text, nullable=True)
    evidence_available = Column(Text, nullable=True)

    # AI output
    generated_fir = Column(Text, nullable=True)
    applicable_sections = Column(JSON, nullable=True)       # [{code, section, title, description, is_cognizable, is_bailable}, ...]
    offence_classification = Column(String(50), nullable=True)  # cognizable_non_bailable | cognizable_bailable | non_cognizable
    jurisdiction_guidance = Column(Text, nullable=True)
    filing_steps = Column(JSON, nullable=True)               # ["Step 1", "Step 2", ...]
    evidence_checklist = Column(JSON, nullable=True)         # ["Item 1", "Item 2", ...]
    if_police_refuse = Column(Text, nullable=True)
    online_filing_info = Column(Text, nullable=True)
    ai_confidence = Column(Float, nullable=True)
    important_timelines = Column(Text, nullable=True)

    # Sharing
    is_shared = Column(Boolean, default=False, nullable=False, server_default="false")
    share_token = Column(String(64), unique=True, nullable=True, index=True)

    # Version tracking for regeneration
    parent_id = Column(UUID(as_uuid=True), ForeignKey("firs.id"), nullable=True)
    version_number = Column(Integer, default=1)
    quality_mode = Column(String(30), default="standard")  # quick | standard | professional | premium
    generation_metadata = Column(JSON, nullable=True)  # {model, tokens_used, temperature, ...}

    status = Column(String(30), default="draft")  # draft | filed | closed
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")
    parent = relationship("FIR", remote_side="FIR.id", backref="versions")

    user = relationship("User")
