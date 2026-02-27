"""
Navparv — Case Management API Router

Full CRUD endpoints for the legal practice / case management suite:
  - Dashboard & analytics
  - Clients
  - Cases / Matters
  - Hearings
  - Notes, Tasks, Documents
  - Time Entries & Invoices
  - Activity log
"""

import uuid as _uuid
import logging
from datetime import date
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.routers.auth_router import get_current_user
from app.services import case_service as svc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/cases", tags=["Case Management"])


# ═══════════════════════════════════════════
#  Pydantic schemas  (inline — keeps everything in one file)
# ═══════════════════════════════════════════

# ── Client ──

class ClientCreate(BaseModel):
    name: str
    client_type: str = "individual"
    email: Optional[str] = None
    phone: Optional[str] = None
    secondary_phone: Optional[str] = None
    address: Optional[str] = None
    company_name: Optional[str] = None
    designation: Optional[str] = None
    gst_number: Optional[str] = None
    aadhaar_last4: Optional[str] = None
    pan: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[list] = None

class ClientUpdate(BaseModel):
    name: Optional[str] = None
    client_type: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    secondary_phone: Optional[str] = None
    address: Optional[str] = None
    company_name: Optional[str] = None
    designation: Optional[str] = None
    gst_number: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[list] = None
    is_active: Optional[bool] = None


# ── Case ──

class CaseCreate(BaseModel):
    title: str
    case_type: str  # criminal | civil | writ | ...
    description: Optional[str] = None
    client_id: Optional[str] = None

    # Court identifiers
    court_case_number: Optional[str] = None
    cnr_number: Optional[str] = None
    filing_number: Optional[str] = None
    fir_number: Optional[str] = None
    diary_number: Optional[str] = None

    # Classification
    case_category: Optional[str] = None
    case_stage: str = "filing"
    priority: str = "medium"

    # Court
    court_type: Optional[str] = None
    court_name: Optional[str] = None
    court_number: Optional[str] = None
    bench: Optional[str] = None
    judge_name: Optional[str] = None

    # Parties
    petitioner_names: Optional[list] = None
    respondent_names: Optional[list] = None
    party_role: Optional[str] = None
    opposing_counsel_name: Optional[str] = None
    opposing_counsel_phone: Optional[str] = None
    opposing_counsel_email: Optional[str] = None

    # Law
    applicable_acts: Optional[list] = None
    applicable_sections: Optional[list] = None

    # Dates
    filing_date: Optional[str] = None
    registration_date: Optional[str] = None
    first_hearing_date: Optional[str] = None
    next_hearing_date: Optional[str] = None
    limitation_date: Optional[str] = None

    # Fees
    fee_type: Optional[str] = None
    fee_amount: Optional[float] = None
    retainer_amount: Optional[float] = None
    hourly_rate: Optional[float] = None


class CaseUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    case_type: Optional[str] = None
    case_category: Optional[str] = None
    case_stage: Optional[str] = None
    priority: Optional[str] = None
    court_type: Optional[str] = None
    court_name: Optional[str] = None
    court_number: Optional[str] = None
    bench: Optional[str] = None
    judge_name: Optional[str] = None
    court_case_number: Optional[str] = None
    cnr_number: Optional[str] = None
    filing_number: Optional[str] = None
    fir_number: Optional[str] = None
    diary_number: Optional[str] = None
    client_id: Optional[str] = None
    petitioner_names: Optional[list] = None
    respondent_names: Optional[list] = None
    party_role: Optional[str] = None
    opposing_counsel_name: Optional[str] = None
    opposing_counsel_phone: Optional[str] = None
    opposing_counsel_email: Optional[str] = None
    applicable_acts: Optional[list] = None
    applicable_sections: Optional[list] = None
    filing_date: Optional[str] = None
    registration_date: Optional[str] = None
    first_hearing_date: Optional[str] = None
    next_hearing_date: Optional[str] = None
    limitation_date: Optional[str] = None
    disposal_date: Optional[str] = None
    outcome: Optional[str] = None
    outcome_summary: Optional[str] = None
    order_date: Optional[str] = None
    fee_type: Optional[str] = None
    fee_amount: Optional[float] = None
    retainer_amount: Optional[float] = None
    hourly_rate: Optional[float] = None
    status: Optional[str] = None
    is_starred: Optional[bool] = None


# ── Hearing ──

class HearingCreate(BaseModel):
    hearing_date: str
    hearing_time: Optional[str] = None
    slot: Optional[str] = None
    hearing_type: Optional[str] = None
    purpose: Optional[str] = None
    court_room: Optional[str] = None
    bench: Optional[str] = None

class HearingUpdate(BaseModel):
    hearing_date: Optional[str] = None
    hearing_time: Optional[str] = None
    hearing_type: Optional[str] = None
    purpose: Optional[str] = None
    court_room: Optional[str] = None
    bench: Optional[str] = None
    outcome: Optional[str] = None
    order_summary: Optional[str] = None
    next_date: Optional[str] = None
    next_purpose: Optional[str] = None
    adjournment_reason: Optional[str] = None
    status: Optional[str] = None
    attended: Optional[bool] = None
    notes: Optional[str] = None


# ── Note ──

class NoteCreate(BaseModel):
    title: str
    content: str
    note_type: str = "general"
    is_pinned: bool = False

class NoteUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    note_type: Optional[str] = None
    is_pinned: Optional[bool] = None


# ── Task ──

class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    case_id: Optional[str] = None
    due_date: Optional[str] = None
    priority: str = "medium"

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    due_date: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None


# ── Document ──

class DocumentCreate(BaseModel):
    title: str
    doc_type: Optional[str] = None
    description: Optional[str] = None
    file_url: Optional[str] = None
    content: Optional[str] = None


# ── Time Entry ──

class TimeEntryCreate(BaseModel):
    case_id: str
    entry_date: str
    hours: float
    minutes: int = 0
    description: str
    activity_type: Optional[str] = None
    billable: bool = True
    rate: Optional[float] = None


# ── Invoice ──

class InvoiceCreate(BaseModel):
    client_id: str
    case_id: Optional[str] = None
    invoice_date: str
    due_date: str
    items: Optional[list] = None
    discount: float = 0
    discount_type: str = "flat"              # flat | percent
    tax_rate: float = 18
    notes: Optional[str] = None
    payment_terms: Optional[str] = None
    # GST compliance
    place_of_supply: Optional[str] = None
    sac_code: str = "998211"
    supplier_gstin: Optional[str] = None
    recipient_gstin: Optional[str] = None
    is_reverse_charge: bool = False
    is_igst: bool = False
    # TDS
    tds_applicable: bool = False
    tds_rate: float = 10
    # Type
    invoice_type: str = "tax_invoice"        # tax_invoice | proforma | credit_note

class InvoiceUpdate(BaseModel):
    status: Optional[str] = None
    paid_amount: Optional[float] = None
    paid_date: Optional[str] = None
    payment_mode: Optional[str] = None
    payment_reference: Optional[str] = None
    notes: Optional[str] = None
    items: Optional[list] = None
    discount: Optional[float] = None
    discount_type: Optional[str] = None
    tax_rate: Optional[float] = None
    place_of_supply: Optional[str] = None
    is_igst: Optional[bool] = None
    tds_applicable: Optional[bool] = None
    tds_rate: Optional[float] = None
    is_reverse_charge: Optional[bool] = None

class PaymentRecordRequest(BaseModel):
    paid_amount: float
    payment_mode: Optional[str] = None       # cash | cheque | upi | neft | card
    payment_reference: Optional[str] = None
    paid_date: Optional[str] = None


# ═══════════════════════════════════════════
#  Helper: parse date strings safely
# ═══════════════════════════════════════════

def _parse_date_fields(data: dict) -> dict:
    """Convert ISO date strings to date objects for DB insertion."""
    date_keys = [
        "filing_date", "registration_date", "first_hearing_date",
        "next_hearing_date", "limitation_date", "disposal_date",
        "order_date", "hearing_date", "next_date", "entry_date",
        "invoice_date", "due_date", "paid_date",
    ]
    out = {}
    for k, v in data.items():
        if v is None:
            out[k] = v
        elif k in date_keys and isinstance(v, str):
            try:
                out[k] = date.fromisoformat(v)
            except ValueError:
                out[k] = v  # leave as-is; DB will reject if wrong
        elif k == "client_id" and isinstance(v, str):
            out[k] = _uuid.UUID(v)
        elif k == "case_id" and isinstance(v, str):
            out[k] = _uuid.UUID(v)
        else:
            out[k] = v
    return out


# ═══════════════════════════════════════════
#  Dashboard
# ═══════════════════════════════════════════

@router.get("/dashboard")
async def dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get dashboard stats, upcoming hearings, and recent activity."""
    stats = await svc.get_dashboard_stats(db, user.id)
    hearings = await svc.get_upcoming_hearings(db, user.id, limit=10)
    activities = await svc.get_recent_activities(db, user.id, limit=15)
    return {
        "stats": stats,
        "upcoming_hearings": hearings,
        "recent_activities": activities,
    }


# ═══════════════════════════════════════════
#  Clients
# ═══════════════════════════════════════════

@router.post("/clients")
async def create_client(
    body: ClientCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = body.model_dump(exclude_none=True)
    client = await svc.create_client(db, user.id, data)
    return client


@router.get("/clients")
async def list_clients(
    search: Optional[str] = None,
    client_type: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    return await svc.list_clients(db, user.id, search, client_type, page, page_size)


@router.get("/clients/{client_id}")
async def get_client(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    result = await svc.get_client(db, user.id, _uuid.UUID(client_id))
    if not result:
        raise HTTPException(404, "Client not found")
    return result


@router.put("/clients/{client_id}")
async def update_client(
    client_id: str,
    body: ClientUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = body.model_dump(exclude_none=True)
    result = await svc.update_client(db, user.id, _uuid.UUID(client_id), data)
    if not result:
        raise HTTPException(404, "Client not found")
    return result


@router.delete("/clients/{client_id}")
async def delete_client(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    ok = await svc.delete_client(db, user.id, _uuid.UUID(client_id))
    if not ok:
        raise HTTPException(404, "Client not found")
    return {"deleted": True}


# ═══════════════════════════════════════════
#  Cases
# ═══════════════════════════════════════════

@router.post("")
async def create_case(
    body: CaseCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = _parse_date_fields(body.model_dump(exclude_none=True))
    return await svc.create_case(db, user.id, data)


@router.get("")
async def list_cases(
    search: Optional[str] = None,
    status: Optional[str] = None,
    case_type: Optional[str] = None,
    case_stage: Optional[str] = None,
    client_id: Optional[str] = None,
    priority: Optional[str] = None,
    court_type: Optional[str] = None,
    sort_by: str = "updated_at",
    sort_order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    return await svc.list_cases(
        db, user.id, search, status, case_type, case_stage,
        client_id, priority, court_type, sort_by, sort_order, page, page_size,
    )


# ═══════════════════════════════════════════
#  Invoices & Billing
# ═══════════════════════════════════════════

@router.post("/invoices")
async def create_invoice(
    body: InvoiceCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = _parse_date_fields(body.model_dump(exclude_none=True))
    return await svc.create_invoice(db, user.id, data)


@router.get("/billing/summary")
async def billing_summary(
    financial_year: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    return await svc.get_billing_summary(db, user.id, financial_year)


@router.get("/invoices")
async def list_invoices(
    client_id: Optional[str] = None,
    case_id: Optional[str] = None,
    status: Optional[str] = None,
    invoice_type: Optional[str] = None,
    financial_year: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    cid = _uuid.UUID(client_id) if client_id else None
    csid = _uuid.UUID(case_id) if case_id else None
    return await svc.list_invoices(db, user.id, cid, csid, status, invoice_type, financial_year)


@router.get("/invoices/{invoice_id}")
async def get_invoice(
    invoice_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    result = await svc.get_invoice(db, user.id, _uuid.UUID(invoice_id))
    if not result:
        raise HTTPException(404, "Invoice not found")
    return result


@router.put("/invoices/{invoice_id}")
async def update_invoice(
    invoice_id: str,
    body: InvoiceUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = _parse_date_fields(body.model_dump(exclude_none=True))
    result = await svc.update_invoice(db, user.id, _uuid.UUID(invoice_id), data)
    if not result:
        raise HTTPException(404, "Invoice not found")
    return result


@router.delete("/invoices/{invoice_id}")
async def delete_invoice(
    invoice_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    ok = await svc.delete_invoice(db, user.id, _uuid.UUID(invoice_id))
    if not ok:
        raise HTTPException(400, "Cannot delete — invoice must be in draft or cancelled status")
    return {"message": "Invoice deleted"}


@router.post("/invoices/{invoice_id}/receipt")
async def record_payment(
    invoice_id: str,
    body: PaymentRecordRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    result = await svc.generate_receipt(db, user.id, _uuid.UUID(invoice_id), body.model_dump(exclude_none=True))
    if not result:
        raise HTTPException(404, "Invoice not found")
    return result


# ═══════════════════════════════════════════
#  Tasks (can be standalone or per-case)
# ═══════════════════════════════════════════

@router.post("/tasks")
async def create_task(
    body: TaskCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = _parse_date_fields(body.model_dump(exclude_none=True))
    return await svc.create_task(db, user.id, data)


@router.get("/tasks")
async def list_tasks(
    case_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    cid = _uuid.UUID(case_id) if case_id else None
    return await svc.list_tasks(db, user.id, cid, status, priority, page, page_size)


@router.put("/tasks/{task_id}")
async def update_task(
    task_id: str,
    body: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = _parse_date_fields(body.model_dump(exclude_none=True))
    result = await svc.update_task(db, user.id, _uuid.UUID(task_id), data)
    if not result:
        raise HTTPException(404, "Task not found")
    return result


@router.delete("/tasks/{task_id}")
async def delete_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    ok = await svc.delete_task(db, user.id, _uuid.UUID(task_id))
    if not ok:
        raise HTTPException(404, "Task not found")
    return {"deleted": True}


# ═══════════════════════════════════════════
#  Time Entries
# ═══════════════════════════════════════════

@router.post("/time-entries")
async def create_time_entry(
    body: TimeEntryCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = _parse_date_fields(body.model_dump(exclude_none=True))
    return await svc.create_time_entry(db, user.id, data)


@router.get("/time-entries")
async def list_time_entries(
    case_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    cid = _uuid.UUID(case_id) if case_id else None
    return await svc.list_time_entries(db, user.id, cid)


@router.get("/{case_id}")
async def get_case(
    case_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    result = await svc.get_case(db, user.id, _uuid.UUID(case_id))
    if not result:
        raise HTTPException(404, "Case not found")
    return result


@router.put("/{case_id}")
async def update_case(
    case_id: str,
    body: CaseUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = _parse_date_fields(body.model_dump(exclude_none=True))
    result = await svc.update_case(db, user.id, _uuid.UUID(case_id), data)
    if not result:
        raise HTTPException(404, "Case not found")
    return result


@router.delete("/{case_id}")
async def delete_case(
    case_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    ok = await svc.delete_case(db, user.id, _uuid.UUID(case_id))
    if not ok:
        raise HTTPException(404, "Case not found")
    return {"deleted": True}


# ═══════════════════════════════════════════
#  Hearings (nested under case)
# ═══════════════════════════════════════════

@router.post("/{case_id}/hearings")
async def create_hearing(
    case_id: str,
    body: HearingCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = _parse_date_fields(body.model_dump(exclude_none=True))
    result = await svc.create_hearing(db, user.id, _uuid.UUID(case_id), data)
    if result is None:
        raise HTTPException(404, "Case not found")
    return result


@router.get("/{case_id}/hearings")
async def list_hearings(
    case_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    return await svc.list_hearings(db, user.id, _uuid.UUID(case_id))


@router.put("/hearings/{hearing_id}")
async def update_hearing(
    hearing_id: str,
    body: HearingUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = _parse_date_fields(body.model_dump(exclude_none=True))
    result = await svc.update_hearing(db, user.id, _uuid.UUID(hearing_id), data)
    if not result:
        raise HTTPException(404, "Hearing not found")
    return result


@router.delete("/hearings/{hearing_id}")
async def delete_hearing(
    hearing_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    ok = await svc.delete_hearing(db, user.id, _uuid.UUID(hearing_id))
    if not ok:
        raise HTTPException(404, "Hearing not found")
    return {"deleted": True}


# ═══════════════════════════════════════════
#  Notes (nested under case)
# ═══════════════════════════════════════════

@router.post("/{case_id}/notes")
async def create_note(
    case_id: str,
    body: NoteCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = body.model_dump(exclude_none=True)
    return await svc.create_note(db, user.id, _uuid.UUID(case_id), data)


@router.get("/{case_id}/notes")
async def list_notes(
    case_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    return await svc.list_notes(db, user.id, _uuid.UUID(case_id))


@router.put("/notes/{note_id}")
async def update_note(
    note_id: str,
    body: NoteUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = body.model_dump(exclude_none=True)
    result = await svc.update_note(db, user.id, _uuid.UUID(note_id), data)
    if not result:
        raise HTTPException(404, "Note not found")
    return result


@router.delete("/notes/{note_id}")
async def delete_note(
    note_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    ok = await svc.delete_note(db, user.id, _uuid.UUID(note_id))
    if not ok:
        raise HTTPException(404, "Note not found")
    return {"deleted": True}


# ═══════════════════════════════════════════
#  Documents (nested under case)
# ═══════════════════════════════════════════

@router.post("/{case_id}/documents")
async def create_document(
    case_id: str,
    body: DocumentCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    data = body.model_dump(exclude_none=True)
    return await svc.create_document(db, user.id, _uuid.UUID(case_id), data)


@router.get("/{case_id}/documents")
async def list_documents(
    case_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    return await svc.list_documents(db, user.id, _uuid.UUID(case_id))


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    ok = await svc.delete_document(db, user.id, _uuid.UUID(doc_id))
    if not ok:
        raise HTTPException(404, "Document not found")
    return {"deleted": True}


# ═══════════════════════════════════════════
#  Activity Log
# ═══════════════════════════════════════════

@router.get("/{case_id}/activities")
async def get_case_activities(
    case_id: str,
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    return await svc.get_case_activities(db, _uuid.UUID(case_id), limit)
