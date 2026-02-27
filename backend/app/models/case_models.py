"""
Navparv — Case Management Models

Comprehensive legal practice & case management suite designed for
Indian lawyers. Inspired by Clio, MyCase, PracticePanther, adapted
for Indian courts, Bar Council, and Indian Penal Code / BNS context.
"""

import uuid
from datetime import datetime, date
from sqlalchemy import (
    Column, String, Text, DateTime, Date, Float,
    ForeignKey, Boolean, Integer, JSON
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.models.database import Base


# ═══════════════════════════════════════════
#  Lawyer Profile
# ═══════════════════════════════════════════

class LawyerProfile(Base):
    """
    Extended profile for a lawyer using the case-management suite.
    Linked 1:1 to the main User model.
    """
    __tablename__ = "lawyer_profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False)

    # Bar Council
    bar_council_number = Column(String(50), nullable=True)
    bar_council_state = Column(String(100), nullable=True)
    enrollment_date = Column(Date, nullable=True)

    # Practice
    firm_name = Column(String(255), nullable=True)
    designation = Column(String(100), nullable=True)  # Senior Advocate, Advocate, AOR, etc.
    specializations = Column(JSON, nullable=True)      # ["criminal", "civil", "corporate", ...]
    courts_of_practice = Column(JSON, nullable=True)   # ["Supreme Court", "Delhi High Court", ...]
    experience_years = Column(Integer, nullable=True)

    # Office
    office_address = Column(Text, nullable=True)
    office_phone = Column(String(20), nullable=True)
    office_city = Column(String(100), nullable=True)
    office_state = Column(String(100), nullable=True)

    # Billing defaults
    default_hourly_rate = Column(Float, nullable=True)  # INR per hour
    gst_number = Column(String(20), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")


# ═══════════════════════════════════════════
#  Client
# ═══════════════════════════════════════════

class Client(Base):
    """
    A client represented by the lawyer. Can be an individual,
    company, govt body, or NGO.
    """
    __tablename__ = "clients"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    # Type
    client_type = Column(String(30), default="individual")  # individual | company | government | ngo

    # Identity
    name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=True)
    phone = Column(String(20), nullable=True)
    secondary_phone = Column(String(20), nullable=True)
    address = Column(Text, nullable=True)

    # Company-specific
    company_name = Column(String(255), nullable=True)
    designation = Column(String(100), nullable=True)
    gst_number = Column(String(20), nullable=True)

    # ID references (partial for security)
    aadhaar_last4 = Column(String(4), nullable=True)
    pan = Column(String(10), nullable=True)

    # Notes
    notes = Column(Text, nullable=True)
    tags = Column(JSON, nullable=True)  # freeform tags

    # Status
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    lawyer = relationship("User")
    cases = relationship("Case", back_populates="client")
    invoices = relationship("Invoice", back_populates="client")


# ═══════════════════════════════════════════
#  Case / Matter
# ═══════════════════════════════════════════

class Case(Base):
    """
    The central entity — a legal case or matter.
    Covers all Indian court types and case classifications.
    """
    __tablename__ = "cases"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_number = Column(String(30), unique=True, index=True, nullable=False)  # Internal: NVP-C-000001
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True)

    # ── Case Title & Description ──
    title = Column(String(500), nullable=False)  # Short title, e.g. "Ram Kumar vs State of Delhi"
    description = Column(Text, nullable=True)     # Brief of the case / facts summary

    # ── Court Case Identifiers ──
    court_case_number = Column(String(100), nullable=True)  # e.g. "CRL.A. 1234/2024"
    cnr_number = Column(String(30), nullable=True)           # eCourts Case Number Record
    filing_number = Column(String(50), nullable=True)
    fir_number = Column(String(50), nullable=True)           # For criminal cases
    diary_number = Column(String(50), nullable=True)

    # ── Classification ──
    case_type = Column(String(50), nullable=False)  # criminal | civil | writ | arbitration | tribunal | family | consumer | tax | labor | motor_accident | land | corporate | pil | other
    case_category = Column(String(100), nullable=True)  # Sub-type e.g. "Bail Application", "Specific Performance", "Divorce Petition"
    case_stage = Column(String(50), default="filing")   # new | filing | pre_trial | framing_charges | evidence | arguments | reserved | decided | appeal | execution | closed
    priority = Column(String(20), default="medium")     # low | medium | high | urgent

    # ── Court Details ──
    court_type = Column(String(50), nullable=True)   # supreme_court | high_court | district_court | sessions_court | magistrate_court | tribunal | consumer_forum | family_court | labor_court | nclt | nclat | ncdrc | rera | cat | itat | customs_tribunal | other
    court_name = Column(String(255), nullable=True)  # "Delhi High Court", "Patiala House Courts", etc.
    court_number = Column(String(20), nullable=True)  # Court room number
    bench = Column(String(255), nullable=True)        # Bench composition, e.g. "Hon'ble Justice Sharma & Justice Gupta"
    judge_name = Column(String(255), nullable=True)

    # ── Parties ──
    petitioner_names = Column(JSON, nullable=True)     # [{name, address, contact}, ...]
    respondent_names = Column(JSON, nullable=True)     # [{name, address, contact}, ...]
    party_role = Column(String(30), nullable=True)     # representing: petitioner | respondent | intervenor | amicus_curiae | third_party
    opposing_counsel_name = Column(String(255), nullable=True)
    opposing_counsel_phone = Column(String(20), nullable=True)
    opposing_counsel_email = Column(String(255), nullable=True)

    # ── Applicable Law ──
    applicable_acts = Column(JSON, nullable=True)       # ["IPC", "CrPC", "Indian Evidence Act", ...]
    applicable_sections = Column(JSON, nullable=True)   # ["Section 302", "Section 34", ...]

    # ── Key Dates ──
    filing_date = Column(Date, nullable=True)
    registration_date = Column(Date, nullable=True)
    first_hearing_date = Column(Date, nullable=True)
    next_hearing_date = Column(Date, nullable=True)
    limitation_date = Column(Date, nullable=True)       # Critical: when limitation expires
    disposal_date = Column(Date, nullable=True)

    # ── Outcome ──
    outcome = Column(String(50), nullable=True)          # won | lost | settled | withdrawn | dismissed | disposed | compromised | transferred
    outcome_summary = Column(Text, nullable=True)
    order_date = Column(Date, nullable=True)

    # ── Fees & Billing ──
    fee_type = Column(String(30), nullable=True)         # fixed | hourly | contingency | pro_bono | lumpsum
    fee_amount = Column(Float, nullable=True)            # Fixed / lumpsum amount
    retainer_amount = Column(Float, nullable=True)       # Monthly retainer
    hourly_rate = Column(Float, nullable=True)           # If hourly

    # ── Status ──
    status = Column(String(20), default="active")        # active | disposed | archived | on_hold
    is_starred = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    lawyer = relationship("User")
    client = relationship("Client", back_populates="cases")
    hearings = relationship("Hearing", back_populates="case", order_by="Hearing.hearing_date.desc()")
    notes = relationship("CaseNote", back_populates="case", order_by="CaseNote.created_at.desc()")
    tasks = relationship("CaseTask", back_populates="case", order_by="CaseTask.due_date")
    documents = relationship("CaseDocument", back_populates="case", order_by="CaseDocument.created_at.desc()")
    time_entries = relationship("TimeEntry", back_populates="case")
    invoices = relationship("Invoice", back_populates="case")
    activities = relationship("CaseActivity", back_populates="case", order_by="CaseActivity.created_at.desc()")


# ═══════════════════════════════════════════
#  Hearing
# ═══════════════════════════════════════════

class Hearing(Base):
    """
    Court hearing / date record.
    Tracks past hearings and upcoming ones with outcomes.
    """
    __tablename__ = "hearings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id = Column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    # Schedule
    hearing_date = Column(Date, nullable=False)
    hearing_time = Column(String(20), nullable=True)    # "10:30 AM"
    slot = Column(String(20), nullable=True)             # "morning" | "afternoon" | "post_lunch"

    # Details
    hearing_type = Column(String(50), nullable=True)     # regular | arguments | evidence | compliance | orders | final_hearing | bail | motion | misc
    purpose = Column(String(500), nullable=True)          # e.g. "Cross-examination of PW-3"
    court_room = Column(String(20), nullable=True)
    bench = Column(String(255), nullable=True)

    # After hearing
    outcome = Column(Text, nullable=True)                # What happened
    order_summary = Column(Text, nullable=True)          # Brief of order passed
    next_date = Column(Date, nullable=True)              # Next date set by court
    next_purpose = Column(String(500), nullable=True)    # Purpose for next date
    adjournment_reason = Column(String(255), nullable=True)

    # Status
    status = Column(String(20), default="upcoming")      # upcoming | completed | adjourned | cancelled
    attended = Column(Boolean, nullable=True)

    notes = Column(Text, nullable=True)                  # Lawyer's private notes

    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    case = relationship("Case", back_populates="hearings")
    lawyer = relationship("User")


# ═══════════════════════════════════════════
#  Case Note
# ═══════════════════════════════════════════

class CaseNote(Base):
    """
    Freeform notes attached to a case — strategy, research, observations.
    """
    __tablename__ = "case_notes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id = Column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    note_type = Column(String(30), default="general")   # general | strategy | research | client_instruction | court_observation | memo
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    is_pinned = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    case = relationship("Case", back_populates="notes")
    lawyer = relationship("User")


# ═══════════════════════════════════════════
#  Case Task
# ═══════════════════════════════════════════

class CaseTask(Base):
    """
    To-do items — can be linked to a case or standalone.
    """
    __tablename__ = "case_tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id = Column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=True)
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    due_date = Column(Date, nullable=True)
    priority = Column(String(20), default="medium")     # low | medium | high | urgent
    status = Column(String(20), default="pending")       # pending | in_progress | completed | cancelled
    completed_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    case = relationship("Case", back_populates="tasks")
    lawyer = relationship("User")


# ═══════════════════════════════════════════
#  Case Document
# ═══════════════════════════════════════════

class CaseDocument(Base):
    """
    Documents filed or stored for a case.
    """
    __tablename__ = "case_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id = Column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    doc_type = Column(String(50), nullable=True)         # petition | written_statement | reply | rejoinder | affidavit | vakalatnama | evidence | exhibit | order | judgment | memo | application | bail_bond | surety | undertaking | other
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    file_url = Column(String(500), nullable=True)        # If uploaded
    content = Column(Text, nullable=True)                 # If generated / pasted

    created_at = Column(DateTime, default=datetime.utcnow)

    case = relationship("Case", back_populates="documents")
    lawyer = relationship("User")


# ═══════════════════════════════════════════
#  Time Entry (Billing)
# ═══════════════════════════════════════════

class TimeEntry(Base):
    """
    Time tracking entries for hourly billing.
    """
    __tablename__ = "time_entries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id = Column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    entry_date = Column(Date, nullable=False)
    hours = Column(Float, nullable=False)
    minutes = Column(Integer, default=0)
    description = Column(Text, nullable=False)
    activity_type = Column(String(50), nullable=True)    # consultation | drafting | research | court_appearance | travel | filing | communication | review | other
    billable = Column(Boolean, default=True)
    rate = Column(Float, nullable=True)                  # Override rate for this entry
    amount = Column(Float, nullable=True)                # Computed: hours * rate

    created_at = Column(DateTime, default=datetime.utcnow)

    case = relationship("Case", back_populates="time_entries")
    lawyer = relationship("User")


# ═══════════════════════════════════════════
#  Invoice
# ═══════════════════════════════════════════

class Invoice(Base):
    """
    Fee invoices generated for clients.
    GST-compliant with CGST/SGST/IGST split, TDS support, and SAC code.
    """
    __tablename__ = "invoices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_number = Column(String(30), unique=True, index=True, nullable=False)
    case_id = Column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False)
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    # Dates
    invoice_date = Column(Date, nullable=False)
    due_date = Column(Date, nullable=False)

    # GST compliance
    financial_year = Column(String(10), nullable=True)      # e.g. "2025-26"
    place_of_supply = Column(String(100), nullable=True)     # State name for CGST/SGST vs IGST
    sac_code = Column(String(10), default="998211")          # 998211 = Legal advisory & representation services
    supplier_gstin = Column(String(20), nullable=True)       # Lawyer's GSTIN (copied at invoice time)
    recipient_gstin = Column(String(20), nullable=True)      # Client's GSTIN (for B2B)
    is_reverse_charge = Column(Boolean, default=False)       # Reverse Charge Mechanism (Section 9(3))

    # Line items
    items = Column(JSON, nullable=True)                      # [{description, hsn_sac, quantity, rate, amount}, ...]
    subtotal = Column(Float, default=0)
    discount = Column(Float, default=0)
    discount_type = Column(String(10), default="flat")       # flat | percent

    # Tax breakdown
    tax_rate = Column(Float, default=18)                     # GST 18%
    tax_amount = Column(Float, default=0)                    # Total GST = CGST + SGST or IGST
    cgst_rate = Column(Float, default=9)
    cgst_amount = Column(Float, default=0)
    sgst_rate = Column(Float, default=9)
    sgst_amount = Column(Float, default=0)
    igst_rate = Column(Float, default=0)                     # 18% for inter-state
    igst_amount = Column(Float, default=0)
    is_igst = Column(Boolean, default=False)                 # True if inter-state supply

    # TDS (Section 194J — 10% on professional/legal services)
    tds_applicable = Column(Boolean, default=False)
    tds_rate = Column(Float, default=10)                     # 10% under Section 194J
    tds_amount = Column(Float, default=0)

    # Totals
    total = Column(Float, default=0)                         # subtotal - discount + tax_amount
    net_payable = Column(Float, default=0)                   # total - tds_amount

    notes = Column(Text, nullable=True)
    payment_terms = Column(Text, nullable=True)

    status = Column(String(20), default="draft")             # draft | sent | paid | partially_paid | overdue | cancelled | written_off
    invoice_type = Column(String(20), default="tax_invoice") # tax_invoice | proforma | receipt | credit_note

    paid_amount = Column(Float, default=0)
    paid_date = Column(Date, nullable=True)
    payment_mode = Column(String(30), nullable=True)         # cash | cheque | upi | neft | card
    payment_reference = Column(String(100), nullable=True)   # Transaction ID / cheque number

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    case = relationship("Case", back_populates="invoices")
    client = relationship("Client", back_populates="invoices")
    lawyer = relationship("User")


# ═══════════════════════════════════════════
#  Case Activity Log
# ═══════════════════════════════════════════

class CaseActivity(Base):
    """
    Audit trail / activity feed for a case.
    Auto-generated when things happen.
    """
    __tablename__ = "case_activities"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id = Column(UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False)
    lawyer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    activity_type = Column(String(50), nullable=False)   # case_created | hearing_added | hearing_updated | note_added | task_completed | document_uploaded | invoice_created | status_changed | ...
    description = Column(Text, nullable=False)
    activity_metadata = Column("metadata", JSON, nullable=True)  # Extra context

    created_at = Column(DateTime, default=datetime.utcnow)

    case = relationship("Case", back_populates="activities")
    lawyer = relationship("User")
