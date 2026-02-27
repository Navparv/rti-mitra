"""
Navparv — Case Management Service

Business logic for the legal practice / case management suite.
Handles CRUD operations and aggregations for cases, clients,
hearings, tasks, notes, documents, time entries, invoices, and activities.
"""

import uuid
import logging
from datetime import datetime, date, timedelta
from typing import Optional, List

from sqlalchemy import select, func, and_, or_, desc, asc, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.case_models import (
    LawyerProfile, Client, Case, Hearing, CaseNote,
    CaseTask, CaseDocument, TimeEntry, Invoice, CaseActivity,
)

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════
#  Internal Case Number Generator
# ═══════════════════════════════════════════

async def generate_case_number(db: AsyncSession) -> str:
    """Generate a unique internal case number like NVP-C-000001."""
    result = await db.execute(text("SELECT nextval('case_number_seq')"))
    seq = result.scalar()
    return f"NVP-C-{seq:06d}"


# ═══════════════════════════════════════════
#  Activity Logging Helper
# ═══════════════════════════════════════════

async def log_activity(
    db: AsyncSession,
    case_id: uuid.UUID,
    lawyer_id: uuid.UUID,
    activity_type: str,
    description: str,
    metadata: dict = None,
):
    """Insert an activity record for audit trail."""
    activity = CaseActivity(
        case_id=case_id,
        lawyer_id=lawyer_id,
        activity_type=activity_type,
        description=description,
        activity_metadata=metadata,
    )
    db.add(activity)


# ═══════════════════════════════════════════
#  Dashboard / Analytics
# ═══════════════════════════════════════════

async def get_dashboard_stats(db: AsyncSession, lawyer_id: uuid.UUID) -> dict:
    """Compute dashboard stats for a lawyer."""

    # Active cases
    active_cases = await db.execute(
        select(func.count()).where(
            Case.lawyer_id == lawyer_id,
            Case.status == "active",
        )
    )
    active_count = active_cases.scalar() or 0

    # Total cases
    total_cases = await db.execute(
        select(func.count()).where(Case.lawyer_id == lawyer_id)
    )
    total_count = total_cases.scalar() or 0

    # Total clients
    total_clients = await db.execute(
        select(func.count()).where(Client.lawyer_id == lawyer_id)
    )
    client_count = total_clients.scalar() or 0

    # Upcoming hearings (next 30 days)
    today = date.today()
    thirty_days = today + timedelta(days=30)
    upcoming = await db.execute(
        select(func.count()).where(
            Hearing.lawyer_id == lawyer_id,
            Hearing.hearing_date >= today,
            Hearing.hearing_date <= thirty_days,
            Hearing.status == "upcoming",
        )
    )
    upcoming_count = upcoming.scalar() or 0

    # Overdue tasks
    overdue = await db.execute(
        select(func.count()).where(
            CaseTask.lawyer_id == lawyer_id,
            CaseTask.due_date < today,
            CaseTask.status.in_(["pending", "in_progress"]),
        )
    )
    overdue_count = overdue.scalar() or 0

    # Pending tasks
    pending = await db.execute(
        select(func.count()).where(
            CaseTask.lawyer_id == lawyer_id,
            CaseTask.status.in_(["pending", "in_progress"]),
        )
    )
    pending_count = pending.scalar() or 0

    # Hearings today
    today_hearings = await db.execute(
        select(func.count()).where(
            Hearing.lawyer_id == lawyer_id,
            Hearing.hearing_date == today,
            Hearing.status == "upcoming",
        )
    )
    today_hearing_count = today_hearings.scalar() or 0

    # Cases by type
    type_counts_result = await db.execute(
        select(Case.case_type, func.count())
        .where(Case.lawyer_id == lawyer_id, Case.status == "active")
        .group_by(Case.case_type)
    )
    cases_by_type = {row[0]: row[1] for row in type_counts_result.fetchall()}

    # Cases by stage
    stage_counts_result = await db.execute(
        select(Case.case_stage, func.count())
        .where(Case.lawyer_id == lawyer_id, Case.status == "active")
        .group_by(Case.case_stage)
    )
    cases_by_stage = {row[0]: row[1] for row in stage_counts_result.fetchall()}

    # Revenue (paid invoices)
    revenue = await db.execute(
        select(func.coalesce(func.sum(Invoice.paid_amount), 0)).where(
            Invoice.lawyer_id == lawyer_id,
            Invoice.status == "paid",
        )
    )
    total_revenue = float(revenue.scalar() or 0)

    # Outstanding (unpaid invoices)
    outstanding = await db.execute(
        select(func.coalesce(func.sum(Invoice.total - Invoice.paid_amount), 0)).where(
            Invoice.lawyer_id == lawyer_id,
            Invoice.status.in_(["sent", "overdue", "partially_paid"]),
        )
    )
    total_outstanding = float(outstanding.scalar() or 0)

    return {
        "active_cases": active_count,
        "total_cases": total_count,
        "total_clients": client_count,
        "upcoming_hearings": upcoming_count,
        "today_hearings": today_hearing_count,
        "overdue_tasks": overdue_count,
        "pending_tasks": pending_count,
        "cases_by_type": cases_by_type,
        "cases_by_stage": cases_by_stage,
        "total_revenue": total_revenue,
        "total_outstanding": total_outstanding,
    }


async def get_upcoming_hearings(
    db: AsyncSession,
    lawyer_id: uuid.UUID,
    limit: int = 10,
) -> list:
    """Return the next N upcoming hearings with case info."""
    today = date.today()
    result = await db.execute(
        select(Hearing, Case.title, Case.case_number, Case.court_case_number)
        .join(Case, Case.id == Hearing.case_id)
        .where(
            Hearing.lawyer_id == lawyer_id,
            Hearing.hearing_date >= today,
            Hearing.status == "upcoming",
        )
        .order_by(asc(Hearing.hearing_date))
        .limit(limit)
    )
    hearings = []
    for h, title, case_num, court_num in result.fetchall():
        hearings.append({
            "id": str(h.id),
            "case_id": str(h.case_id),
            "case_title": title,
            "case_number": case_num,
            "court_case_number": court_num,
            "hearing_date": h.hearing_date.isoformat() if h.hearing_date else None,
            "hearing_time": h.hearing_time,
            "hearing_type": h.hearing_type,
            "purpose": h.purpose,
            "court_room": h.court_room,
            "status": h.status,
        })
    return hearings


# ═══════════════════════════════════════════
#  Client CRUD
# ═══════════════════════════════════════════

async def create_client(db: AsyncSession, lawyer_id: uuid.UUID, data: dict) -> dict:
    client = Client(lawyer_id=lawyer_id, **data)
    db.add(client)
    await db.commit()
    await db.refresh(client)
    return _client_to_dict(client)


async def list_clients(
    db: AsyncSession,
    lawyer_id: uuid.UUID,
    search: str = None,
    client_type: str = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = select(Client).where(Client.lawyer_id == lawyer_id)
    if search:
        q = q.where(
            or_(
                Client.name.ilike(f"%{search}%"),
                Client.email.ilike(f"%{search}%"),
                Client.phone.ilike(f"%{search}%"),
                Client.company_name.ilike(f"%{search}%"),
            )
        )
    if client_type:
        q = q.where(Client.client_type == client_type)

    # Count
    total_q = select(func.count()).select_from(q.subquery())
    total_result = await db.execute(total_q)
    total = total_result.scalar()

    # Paginate
    q = q.order_by(desc(Client.created_at)).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(q)
    clients = result.scalars().all()

    return {
        "items": [_client_to_dict(c) for c in clients],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def get_client(db: AsyncSession, lawyer_id: uuid.UUID, client_id: uuid.UUID) -> Optional[dict]:
    result = await db.execute(
        select(Client).where(Client.id == client_id, Client.lawyer_id == lawyer_id)
    )
    client = result.scalar_one_or_none()
    if not client:
        return None
    return _client_to_dict(client)


async def update_client(db: AsyncSession, lawyer_id: uuid.UUID, client_id: uuid.UUID, data: dict) -> Optional[dict]:
    result = await db.execute(
        select(Client).where(Client.id == client_id, Client.lawyer_id == lawyer_id)
    )
    client = result.scalar_one_or_none()
    if not client:
        return None
    for k, v in data.items():
        if hasattr(client, k) and k not in ("id", "lawyer_id", "created_at"):
            setattr(client, k, v)
    client.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(client)
    return _client_to_dict(client)


async def delete_client(db: AsyncSession, lawyer_id: uuid.UUID, client_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(Client).where(Client.id == client_id, Client.lawyer_id == lawyer_id)
    )
    client = result.scalar_one_or_none()
    if not client:
        return False
    await db.delete(client)
    await db.commit()
    return True


def _client_to_dict(c: Client) -> dict:
    return {
        "id": str(c.id),
        "client_type": c.client_type,
        "name": c.name,
        "email": c.email,
        "phone": c.phone,
        "secondary_phone": c.secondary_phone,
        "address": c.address,
        "company_name": c.company_name,
        "designation": c.designation,
        "gst_number": c.gst_number,
        "notes": c.notes,
        "tags": c.tags,
        "is_active": c.is_active,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


# ═══════════════════════════════════════════
#  Case CRUD
# ═══════════════════════════════════════════

async def create_case(db: AsyncSession, lawyer_id: uuid.UUID, data: dict) -> dict:
    case_number = await generate_case_number(db)
    case = Case(
        case_number=case_number,
        lawyer_id=lawyer_id,
        **data,
    )
    db.add(case)
    await db.flush()

    await log_activity(db, case.id, lawyer_id, "case_created", f"Case {case_number} created: {case.title}")
    await db.commit()
    await db.refresh(case)
    return _case_to_dict(case)


async def list_cases(
    db: AsyncSession,
    lawyer_id: uuid.UUID,
    search: str = None,
    status: str = None,
    case_type: str = None,
    case_stage: str = None,
    client_id: str = None,
    priority: str = None,
    court_type: str = None,
    sort_by: str = "updated_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = select(Case).where(Case.lawyer_id == lawyer_id)

    if search:
        q = q.where(
            or_(
                Case.title.ilike(f"%{search}%"),
                Case.case_number.ilike(f"%{search}%"),
                Case.court_case_number.ilike(f"%{search}%"),
                Case.cnr_number.ilike(f"%{search}%"),
            )
        )
    if status:
        q = q.where(Case.status == status)
    if case_type:
        q = q.where(Case.case_type == case_type)
    if case_stage:
        q = q.where(Case.case_stage == case_stage)
    if client_id:
        q = q.where(Case.client_id == uuid.UUID(client_id))
    if priority:
        q = q.where(Case.priority == priority)
    if court_type:
        q = q.where(Case.court_type == court_type)

    # Count
    total_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(total_q)).scalar()

    # Sort
    sort_col = getattr(Case, sort_by, Case.updated_at)
    order = desc(sort_col) if sort_order == "desc" else asc(sort_col)
    q = q.order_by(order).offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(q)
    cases = result.scalars().all()

    return {
        "items": [_case_summary(c) for c in cases],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def get_case(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID) -> Optional[dict]:
    result = await db.execute(
        select(Case).where(Case.id == case_id, Case.lawyer_id == lawyer_id)
    )
    case = result.scalar_one_or_none()
    if not case:
        return None
    return _case_to_dict(case)


async def update_case(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID, data: dict) -> Optional[dict]:
    result = await db.execute(
        select(Case).where(Case.id == case_id, Case.lawyer_id == lawyer_id)
    )
    case = result.scalar_one_or_none()
    if not case:
        return None

    changes = []
    for k, v in data.items():
        if hasattr(case, k) and k not in ("id", "lawyer_id", "case_number", "created_at"):
            old = getattr(case, k)
            if old != v:
                changes.append(f"{k}: {old} → {v}")
                setattr(case, k, v)

    case.updated_at = datetime.utcnow()
    if changes:
        await log_activity(db, case.id, lawyer_id, "case_updated", "; ".join(changes[:5]))
    await db.commit()
    await db.refresh(case)
    return _case_to_dict(case)


async def delete_case(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(Case).where(Case.id == case_id, Case.lawyer_id == lawyer_id)
    )
    case = result.scalar_one_or_none()
    if not case:
        return False
    await db.delete(case)
    await db.commit()
    return True


def _case_summary(c: Case) -> dict:
    """Lightweight dict for list views."""
    return {
        "id": str(c.id),
        "case_number": c.case_number,
        "title": c.title,
        "case_type": c.case_type,
        "case_stage": c.case_stage,
        "court_name": c.court_name,
        "court_case_number": c.court_case_number,
        "next_hearing_date": c.next_hearing_date.isoformat() if c.next_hearing_date else None,
        "priority": c.priority,
        "status": c.status,
        "is_starred": c.is_starred,
        "client_id": str(c.client_id) if c.client_id else None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _case_to_dict(c: Case) -> dict:
    """Full case dict."""
    return {
        "id": str(c.id),
        "case_number": c.case_number,
        "title": c.title,
        "description": c.description,
        "case_type": c.case_type,
        "case_category": c.case_category,
        "case_stage": c.case_stage,
        "priority": c.priority,
        "court_type": c.court_type,
        "court_name": c.court_name,
        "court_number": c.court_number,
        "bench": c.bench,
        "judge_name": c.judge_name,
        "court_case_number": c.court_case_number,
        "cnr_number": c.cnr_number,
        "filing_number": c.filing_number,
        "fir_number": c.fir_number,
        "diary_number": c.diary_number,
        "petitioner_names": c.petitioner_names,
        "respondent_names": c.respondent_names,
        "party_role": c.party_role,
        "opposing_counsel_name": c.opposing_counsel_name,
        "opposing_counsel_phone": c.opposing_counsel_phone,
        "opposing_counsel_email": c.opposing_counsel_email,
        "applicable_acts": c.applicable_acts,
        "applicable_sections": c.applicable_sections,
        "filing_date": c.filing_date.isoformat() if c.filing_date else None,
        "registration_date": c.registration_date.isoformat() if c.registration_date else None,
        "first_hearing_date": c.first_hearing_date.isoformat() if c.first_hearing_date else None,
        "next_hearing_date": c.next_hearing_date.isoformat() if c.next_hearing_date else None,
        "limitation_date": c.limitation_date.isoformat() if c.limitation_date else None,
        "disposal_date": c.disposal_date.isoformat() if c.disposal_date else None,
        "outcome": c.outcome,
        "outcome_summary": c.outcome_summary,
        "order_date": c.order_date.isoformat() if c.order_date else None,
        "fee_type": c.fee_type,
        "fee_amount": c.fee_amount,
        "retainer_amount": c.retainer_amount,
        "hourly_rate": c.hourly_rate,
        "status": c.status,
        "is_starred": c.is_starred,
        "client_id": str(c.client_id) if c.client_id else None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


# ═══════════════════════════════════════════
#  Hearing CRUD
# ═══════════════════════════════════════════

async def create_hearing(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID, data: dict) -> dict:
    # Verify case belongs to lawyer
    case_result = await db.execute(
        select(Case).where(Case.id == case_id, Case.lawyer_id == lawyer_id)
    )
    case = case_result.scalar_one_or_none()
    if not case:
        return None

    hearing = Hearing(case_id=case_id, lawyer_id=lawyer_id, **data)
    db.add(hearing)

    # Auto-update next_hearing_date on case
    if data.get("hearing_date"):
        h_date = data["hearing_date"]
        if isinstance(h_date, str):
            h_date = date.fromisoformat(h_date)
        if h_date >= date.today() and (not case.next_hearing_date or h_date < case.next_hearing_date):
            case.next_hearing_date = h_date

    await log_activity(
        db, case_id, lawyer_id, "hearing_added",
        f"Hearing on {data.get('hearing_date', '?')}: {data.get('purpose', 'N/A')}",
    )
    await db.commit()
    await db.refresh(hearing)
    return _hearing_to_dict(hearing)


async def list_hearings(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID) -> list:
    result = await db.execute(
        select(Hearing).where(
            Hearing.case_id == case_id,
            Hearing.lawyer_id == lawyer_id,
        ).order_by(desc(Hearing.hearing_date))
    )
    return [_hearing_to_dict(h) for h in result.scalars().all()]


async def update_hearing(db: AsyncSession, lawyer_id: uuid.UUID, hearing_id: uuid.UUID, data: dict) -> Optional[dict]:
    result = await db.execute(
        select(Hearing).where(Hearing.id == hearing_id, Hearing.lawyer_id == lawyer_id)
    )
    hearing = result.scalar_one_or_none()
    if not hearing:
        return None

    for k, v in data.items():
        if hasattr(hearing, k) and k not in ("id", "case_id", "lawyer_id", "created_at"):
            setattr(hearing, k, v)

    # If hearing completed with a next_date, update case
    if data.get("status") == "completed" and data.get("next_date"):
        case_result = await db.execute(select(Case).where(Case.id == hearing.case_id))
        case = case_result.scalar_one_or_none()
        if case:
            next_d = data["next_date"]
            if isinstance(next_d, str):
                next_d = date.fromisoformat(next_d)
            case.next_hearing_date = next_d

            # Auto-create next hearing
            next_hearing = Hearing(
                case_id=hearing.case_id,
                lawyer_id=lawyer_id,
                hearing_date=next_d,
                purpose=data.get("next_purpose", ""),
                status="upcoming",
            )
            db.add(next_hearing)

    await log_activity(
        db, hearing.case_id, lawyer_id, "hearing_updated",
        f"Hearing {hearing.hearing_date} updated: status={hearing.status}",
    )
    await db.commit()
    await db.refresh(hearing)
    return _hearing_to_dict(hearing)


async def delete_hearing(db: AsyncSession, lawyer_id: uuid.UUID, hearing_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(Hearing).where(Hearing.id == hearing_id, Hearing.lawyer_id == lawyer_id)
    )
    hearing = result.scalar_one_or_none()
    if not hearing:
        return False
    await db.delete(hearing)
    await db.commit()
    return True


def _hearing_to_dict(h: Hearing) -> dict:
    return {
        "id": str(h.id),
        "case_id": str(h.case_id),
        "hearing_date": h.hearing_date.isoformat() if h.hearing_date else None,
        "hearing_time": h.hearing_time,
        "slot": h.slot,
        "hearing_type": h.hearing_type,
        "purpose": h.purpose,
        "court_room": h.court_room,
        "bench": h.bench,
        "outcome": h.outcome,
        "order_summary": h.order_summary,
        "next_date": h.next_date.isoformat() if h.next_date else None,
        "next_purpose": h.next_purpose,
        "adjournment_reason": h.adjournment_reason,
        "status": h.status,
        "attended": h.attended,
        "notes": h.notes,
        "created_at": h.created_at.isoformat() if h.created_at else None,
    }


# ═══════════════════════════════════════════
#  Notes, Tasks, Documents
# ═══════════════════════════════════════════

# ── Notes ──

async def create_note(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID, data: dict) -> dict:
    note = CaseNote(case_id=case_id, lawyer_id=lawyer_id, **data)
    db.add(note)
    await log_activity(db, case_id, lawyer_id, "note_added", f"Note: {data.get('title', '')}")
    await db.commit()
    await db.refresh(note)
    return _note_to_dict(note)


async def list_notes(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID) -> list:
    result = await db.execute(
        select(CaseNote).where(CaseNote.case_id == case_id, CaseNote.lawyer_id == lawyer_id)
        .order_by(desc(CaseNote.is_pinned), desc(CaseNote.created_at))
    )
    return [_note_to_dict(n) for n in result.scalars().all()]


async def update_note(db: AsyncSession, lawyer_id: uuid.UUID, note_id: uuid.UUID, data: dict) -> Optional[dict]:
    result = await db.execute(
        select(CaseNote).where(CaseNote.id == note_id, CaseNote.lawyer_id == lawyer_id)
    )
    note = result.scalar_one_or_none()
    if not note:
        return None
    for k, v in data.items():
        if hasattr(note, k) and k not in ("id", "case_id", "lawyer_id", "created_at"):
            setattr(note, k, v)
    note.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(note)
    return _note_to_dict(note)


async def delete_note(db: AsyncSession, lawyer_id: uuid.UUID, note_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(CaseNote).where(CaseNote.id == note_id, CaseNote.lawyer_id == lawyer_id)
    )
    note = result.scalar_one_or_none()
    if not note:
        return False
    await db.delete(note)
    await db.commit()
    return True


def _note_to_dict(n: CaseNote) -> dict:
    return {
        "id": str(n.id),
        "case_id": str(n.case_id),
        "note_type": n.note_type,
        "title": n.title,
        "content": n.content,
        "is_pinned": n.is_pinned,
        "created_at": n.created_at.isoformat() if n.created_at else None,
        "updated_at": n.updated_at.isoformat() if n.updated_at else None,
    }


# ── Tasks ──

async def create_task(db: AsyncSession, lawyer_id: uuid.UUID, data: dict) -> dict:
    # Ensure status defaults to "pending"
    if "status" not in data:
        data["status"] = "pending"
    task = CaseTask(lawyer_id=lawyer_id, **data)
    db.add(task)
    if data.get("case_id"):
        await log_activity(
            db, uuid.UUID(str(data["case_id"])), lawyer_id, "task_added",
            f"Task: {data.get('title', '')}",
        )
    await db.commit()
    await db.refresh(task)
    return _task_to_dict(task)


async def list_tasks(
    db: AsyncSession,
    lawyer_id: uuid.UUID,
    case_id: uuid.UUID = None,
    status: str = None,
    priority: str = None,
    page: int = 1,
    page_size: int = 50,
) -> dict:
    q = select(CaseTask).where(CaseTask.lawyer_id == lawyer_id)
    if case_id:
        q = q.where(CaseTask.case_id == case_id)
    if status:
        q = q.where(CaseTask.status == status)
    if priority:
        q = q.where(CaseTask.priority == priority)

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar()
    q = q.order_by(
        asc(CaseTask.status != "pending"),  # pending first
        asc(CaseTask.due_date),
    ).offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(q)
    return {
        "items": [_task_to_dict(t) for t in result.scalars().all()],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def update_task(db: AsyncSession, lawyer_id: uuid.UUID, task_id: uuid.UUID, data: dict) -> Optional[dict]:
    result = await db.execute(
        select(CaseTask).where(CaseTask.id == task_id, CaseTask.lawyer_id == lawyer_id)
    )
    task = result.scalar_one_or_none()
    if not task:
        return None

    for k, v in data.items():
        if hasattr(task, k) and k not in ("id", "lawyer_id", "created_at"):
            setattr(task, k, v)

    if data.get("status") == "completed" and not task.completed_at:
        task.completed_at = datetime.utcnow()
        if task.case_id:
            await log_activity(
                db, task.case_id, lawyer_id, "task_completed",
                f"Task completed: {task.title}",
            )

    task.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(task)
    return _task_to_dict(task)


async def delete_task(db: AsyncSession, lawyer_id: uuid.UUID, task_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(CaseTask).where(CaseTask.id == task_id, CaseTask.lawyer_id == lawyer_id)
    )
    task = result.scalar_one_or_none()
    if not task:
        return False
    await db.delete(task)
    await db.commit()
    return True


def _task_to_dict(t: CaseTask) -> dict:
    return {
        "id": str(t.id),
        "case_id": str(t.case_id) if t.case_id else None,
        "title": t.title,
        "description": t.description,
        "due_date": t.due_date.isoformat() if t.due_date else None,
        "priority": t.priority,
        "status": t.status,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


# ── Documents ──

async def create_document(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID, data: dict) -> dict:
    doc = CaseDocument(case_id=case_id, lawyer_id=lawyer_id, **data)
    db.add(doc)
    await log_activity(db, case_id, lawyer_id, "document_added", f"Document: {data.get('title', '')}")
    await db.commit()
    await db.refresh(doc)
    return _doc_to_dict(doc)


async def list_documents(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID) -> list:
    result = await db.execute(
        select(CaseDocument).where(
            CaseDocument.case_id == case_id, CaseDocument.lawyer_id == lawyer_id,
        ).order_by(desc(CaseDocument.created_at))
    )
    return [_doc_to_dict(d) for d in result.scalars().all()]


async def delete_document(db: AsyncSession, lawyer_id: uuid.UUID, doc_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(CaseDocument).where(CaseDocument.id == doc_id, CaseDocument.lawyer_id == lawyer_id)
    )
    doc = result.scalar_one_or_none()
    if not doc:
        return False
    await db.delete(doc)
    await db.commit()
    return True


def _doc_to_dict(d: CaseDocument) -> dict:
    return {
        "id": str(d.id),
        "case_id": str(d.case_id),
        "doc_type": d.doc_type,
        "title": d.title,
        "description": d.description,
        "file_url": d.file_url,
        "content": d.content,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


# ═══════════════════════════════════════════
#  Time Entries & Invoices
# ═══════════════════════════════════════════

async def create_time_entry(db: AsyncSession, lawyer_id: uuid.UUID, data: dict) -> dict:
    entry = TimeEntry(lawyer_id=lawyer_id, **data)
    # Auto-compute amount
    if entry.hours and entry.rate:
        entry.amount = round(entry.hours * entry.rate, 2)
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return _time_entry_to_dict(entry)


async def list_time_entries(db: AsyncSession, lawyer_id: uuid.UUID, case_id: uuid.UUID = None) -> list:
    q = select(TimeEntry).where(TimeEntry.lawyer_id == lawyer_id)
    if case_id:
        q = q.where(TimeEntry.case_id == case_id)
    q = q.order_by(desc(TimeEntry.entry_date))
    result = await db.execute(q)
    return [_time_entry_to_dict(e) for e in result.scalars().all()]


def _time_entry_to_dict(e: TimeEntry) -> dict:
    return {
        "id": str(e.id),
        "case_id": str(e.case_id),
        "entry_date": e.entry_date.isoformat() if e.entry_date else None,
        "hours": e.hours,
        "minutes": e.minutes,
        "description": e.description,
        "activity_type": e.activity_type,
        "billable": e.billable,
        "rate": e.rate,
        "amount": e.amount,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


# ── Invoices (GST/TDS compliant) ──

def _get_financial_year(d: date = None) -> str:
    """Return Indian financial year string, e.g. '2025-26'."""
    d = d or date.today()
    if d.month >= 4:
        return f"{d.year}-{str(d.year + 1)[-2:]}"
    return f"{d.year - 1}-{str(d.year)[-2:]}"


async def generate_invoice_number(db: AsyncSession, invoice_type: str = "tax_invoice") -> str:
    """
    GST-compliant invoice numbering: NVP/2025-26/000001
    Proforma: PRO/2025-26/000001 | Credit note: CN/2025-26/000001 | Receipt: RCT/2025-26/000001
    """
    fy = _get_financial_year()
    prefix_map = {
        "tax_invoice": "NVP",
        "proforma": "PRO",
        "credit_note": "CN",
        "receipt": "RCT",
    }
    prefix = prefix_map.get(invoice_type, "NVP")
    pattern = f"{prefix}/{fy}/%"
    result = await db.execute(
        select(func.count()).where(Invoice.invoice_number.ilike(pattern))
    )
    count = (result.scalar() or 0) + 1
    return f"{prefix}/{fy}/{count:06d}"


def _compute_gst_split(subtotal: float, discount: float, discount_type: str,
                        tax_rate: float, is_igst: bool) -> dict:
    """Compute discount, GST split (CGST+SGST or IGST), and total."""
    if discount_type == "percent":
        discount_amount = round(subtotal * (discount / 100), 2)
    else:
        discount_amount = discount

    taxable = round(subtotal - discount_amount, 2)

    if is_igst:
        igst_rate = tax_rate
        igst_amount = round(taxable * (igst_rate / 100), 2)
        return {
            "discount": discount_amount,
            "cgst_rate": 0, "cgst_amount": 0,
            "sgst_rate": 0, "sgst_amount": 0,
            "igst_rate": igst_rate, "igst_amount": igst_amount,
            "tax_amount": igst_amount,
            "total": round(taxable + igst_amount, 2),
        }
    else:
        half = tax_rate / 2
        cgst = round(taxable * (half / 100), 2)
        sgst = round(taxable * (half / 100), 2)
        return {
            "discount": discount_amount,
            "cgst_rate": half, "cgst_amount": cgst,
            "sgst_rate": half, "sgst_amount": sgst,
            "igst_rate": 0, "igst_amount": 0,
            "tax_amount": round(cgst + sgst, 2),
            "total": round(taxable + cgst + sgst, 2),
        }


def _compute_tds(total: float, tds_applicable: bool, tds_rate: float) -> dict:
    """Compute TDS under Section 194J."""
    if not tds_applicable:
        return {"tds_amount": 0, "net_payable": total}
    tds = round(total * (tds_rate / 100), 2)
    return {"tds_amount": tds, "net_payable": round(total - tds, 2)}


async def create_invoice(db: AsyncSession, lawyer_id: uuid.UUID, data: dict) -> dict:
    inv_type = data.get("invoice_type", "tax_invoice")
    inv_number = await generate_invoice_number(db, inv_type)

    # Auto-fill supplier GSTIN from lawyer profile
    if "supplier_gstin" not in data or not data.get("supplier_gstin"):
        profile = await db.execute(
            select(LawyerProfile).where(LawyerProfile.user_id == lawyer_id)
        )
        lp = profile.scalar_one_or_none()
        if lp and lp.gst_number:
            data["supplier_gstin"] = lp.gst_number
            if lp.office_state and not data.get("place_of_supply"):
                # Will be used for IGST determination if not provided
                pass

    # Auto-fill recipient GSTIN from client
    client_id = data.get("client_id")
    if client_id and ("recipient_gstin" not in data or not data.get("recipient_gstin")):
        cresult = await db.execute(
            select(Client).where(Client.id == client_id)
        )
        cl = cresult.scalar_one_or_none()
        if cl and cl.gst_number:
            data["recipient_gstin"] = cl.gst_number

    # Financial year
    inv_date = data.get("invoice_date")
    if isinstance(inv_date, date):
        data["financial_year"] = _get_financial_year(inv_date)
    else:
        data["financial_year"] = _get_financial_year()

    invoice = Invoice(
        invoice_number=inv_number,
        lawyer_id=lawyer_id,
        **data,
    )

    # Compute subtotal from line items
    if invoice.items:
        invoice.subtotal = round(sum(item.get("amount", 0) for item in invoice.items), 2)

    # GST split
    gst = _compute_gst_split(
        invoice.subtotal or 0,
        invoice.discount or 0,
        invoice.discount_type or "flat",
        invoice.tax_rate or 18,
        invoice.is_igst or False,
    )
    invoice.discount = gst["discount"]
    invoice.cgst_rate = gst["cgst_rate"]
    invoice.cgst_amount = gst["cgst_amount"]
    invoice.sgst_rate = gst["sgst_rate"]
    invoice.sgst_amount = gst["sgst_amount"]
    invoice.igst_rate = gst["igst_rate"]
    invoice.igst_amount = gst["igst_amount"]
    invoice.tax_amount = gst["tax_amount"]
    invoice.total = gst["total"]

    # TDS
    tds = _compute_tds(
        invoice.total,
        invoice.tds_applicable or False,
        invoice.tds_rate or 10,
    )
    invoice.tds_amount = tds["tds_amount"]
    invoice.net_payable = tds["net_payable"]

    db.add(invoice)
    await db.commit()
    await db.refresh(invoice)
    return _invoice_to_dict(invoice)


async def get_invoice(db: AsyncSession, lawyer_id: uuid.UUID, invoice_id: uuid.UUID) -> Optional[dict]:
    """Get single invoice by ID."""
    result = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.lawyer_id == lawyer_id)
    )
    inv = result.scalar_one_or_none()
    if not inv:
        return None
    return _invoice_to_dict(inv)


async def list_invoices(
    db: AsyncSession,
    lawyer_id: uuid.UUID,
    client_id: uuid.UUID = None,
    case_id: uuid.UUID = None,
    status: str = None,
    invoice_type: str = None,
    financial_year: str = None,
) -> list:
    q = select(Invoice).where(Invoice.lawyer_id == lawyer_id)
    if client_id:
        q = q.where(Invoice.client_id == client_id)
    if case_id:
        q = q.where(Invoice.case_id == case_id)
    if status:
        q = q.where(Invoice.status == status)
    if invoice_type:
        q = q.where(Invoice.invoice_type == invoice_type)
    if financial_year:
        q = q.where(Invoice.financial_year == financial_year)
    q = q.order_by(desc(Invoice.created_at))
    result = await db.execute(q)
    return [_invoice_to_dict(i) for i in result.scalars().all()]


async def update_invoice(db: AsyncSession, lawyer_id: uuid.UUID, invoice_id: uuid.UUID, data: dict) -> Optional[dict]:
    result = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.lawyer_id == lawyer_id)
    )
    inv = result.scalar_one_or_none()
    if not inv:
        return None

    protected = {"id", "lawyer_id", "invoice_number", "created_at", "financial_year"}
    for k, v in data.items():
        if hasattr(inv, k) and k not in protected:
            setattr(inv, k, v)

    # Recompute subtotal if items changed
    if "items" in data and inv.items:
        inv.subtotal = round(sum(item.get("amount", 0) for item in inv.items), 2)

    # Recompute GST split
    gst = _compute_gst_split(
        inv.subtotal or 0,
        inv.discount or 0,
        inv.discount_type or "flat",
        inv.tax_rate or 18,
        inv.is_igst or False,
    )
    inv.discount = gst["discount"]
    inv.cgst_rate = gst["cgst_rate"]
    inv.cgst_amount = gst["cgst_amount"]
    inv.sgst_rate = gst["sgst_rate"]
    inv.sgst_amount = gst["sgst_amount"]
    inv.igst_rate = gst["igst_rate"]
    inv.igst_amount = gst["igst_amount"]
    inv.tax_amount = gst["tax_amount"]
    inv.total = gst["total"]

    # Recompute TDS
    tds = _compute_tds(inv.total, inv.tds_applicable or False, inv.tds_rate or 10)
    inv.tds_amount = tds["tds_amount"]
    inv.net_payable = tds["net_payable"]

    inv.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(inv)
    return _invoice_to_dict(inv)


async def delete_invoice(db: AsyncSession, lawyer_id: uuid.UUID, invoice_id: uuid.UUID) -> bool:
    """Delete a draft invoice. Only drafts are deletable."""
    result = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.lawyer_id == lawyer_id)
    )
    inv = result.scalar_one_or_none()
    if not inv:
        return False
    if inv.status not in ("draft", "cancelled"):
        return False
    await db.delete(inv)
    await db.commit()
    return True


async def get_billing_summary(db: AsyncSession, lawyer_id: uuid.UUID, financial_year: str = None) -> dict:
    """Aggregate billing metrics for the dashboard."""
    fy = financial_year or _get_financial_year()
    base = select(Invoice).where(
        Invoice.lawyer_id == lawyer_id,
        Invoice.financial_year == fy,
    )

    result = await db.execute(base)
    invoices = result.scalars().all()

    total_invoiced = sum(i.total or 0 for i in invoices)
    total_collected = sum(i.paid_amount or 0 for i in invoices)
    total_tds = sum(i.tds_amount or 0 for i in invoices)
    total_gst_collected = sum(i.tax_amount or 0 for i in invoices)

    status_counts = {}
    for i in invoices:
        status_counts[i.status] = status_counts.get(i.status, 0) + 1

    outstanding = total_invoiced - total_collected
    overdue_count = sum(1 for i in invoices if i.status == "overdue")

    return {
        "financial_year": fy,
        "total_invoiced": round(total_invoiced, 2),
        "total_collected": round(total_collected, 2),
        "outstanding": round(outstanding, 2),
        "total_tds_deducted": round(total_tds, 2),
        "total_gst_collected": round(total_gst_collected, 2),
        "invoice_count": len(invoices),
        "overdue_count": overdue_count,
        "status_breakdown": status_counts,
    }


async def generate_receipt(db: AsyncSession, lawyer_id: uuid.UUID, invoice_id: uuid.UUID, payment_data: dict) -> Optional[dict]:
    """
    Record payment against an invoice and generate a receipt number.
    payment_data: { paid_amount, payment_mode, payment_reference, paid_date }
    """
    result = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.lawyer_id == lawyer_id)
    )
    inv = result.scalar_one_or_none()
    if not inv:
        return None

    inv.paid_amount = (inv.paid_amount or 0) + payment_data.get("paid_amount", 0)
    inv.payment_mode = payment_data.get("payment_mode", inv.payment_mode)
    inv.payment_reference = payment_data.get("payment_reference", inv.payment_reference)

    paid_date = payment_data.get("paid_date")
    if paid_date:
        if isinstance(paid_date, str):
            try:
                paid_date = date.fromisoformat(paid_date)
            except ValueError:
                paid_date = date.today()
        inv.paid_date = paid_date
    else:
        inv.paid_date = date.today()

    # Update status based on payment
    if inv.paid_amount >= (inv.net_payable or inv.total or 0):
        inv.status = "paid"
    elif inv.paid_amount > 0:
        inv.status = "partially_paid"

    inv.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(inv)

    # Generate receipt number
    receipt_number = await generate_invoice_number(db, "receipt")

    return {
        "receipt_number": receipt_number,
        "invoice": _invoice_to_dict(inv),
        "payment": {
            "amount": payment_data.get("paid_amount", 0),
            "mode": inv.payment_mode,
            "reference": inv.payment_reference,
            "date": inv.paid_date.isoformat() if inv.paid_date else None,
        },
    }


def _invoice_to_dict(i: Invoice) -> dict:
    return {
        "id": str(i.id),
        "invoice_number": i.invoice_number,
        "invoice_type": i.invoice_type,
        "financial_year": i.financial_year,
        "case_id": str(i.case_id) if i.case_id else None,
        "client_id": str(i.client_id),
        "invoice_date": i.invoice_date.isoformat() if i.invoice_date else None,
        "due_date": i.due_date.isoformat() if i.due_date else None,

        # GST compliance
        "place_of_supply": i.place_of_supply,
        "sac_code": i.sac_code,
        "supplier_gstin": i.supplier_gstin,
        "recipient_gstin": i.recipient_gstin,
        "is_reverse_charge": i.is_reverse_charge,

        # Line items & amounts
        "items": i.items,
        "subtotal": i.subtotal,
        "discount": i.discount,
        "discount_type": i.discount_type,

        # GST split
        "tax_rate": i.tax_rate,
        "tax_amount": i.tax_amount,
        "cgst_rate": i.cgst_rate,
        "cgst_amount": i.cgst_amount,
        "sgst_rate": i.sgst_rate,
        "sgst_amount": i.sgst_amount,
        "igst_rate": i.igst_rate,
        "igst_amount": i.igst_amount,
        "is_igst": i.is_igst,

        # TDS
        "tds_applicable": i.tds_applicable,
        "tds_rate": i.tds_rate,
        "tds_amount": i.tds_amount,

        # Totals
        "total": i.total,
        "net_payable": i.net_payable,

        # Payment
        "notes": i.notes,
        "payment_terms": i.payment_terms,
        "status": i.status,
        "paid_amount": i.paid_amount,
        "paid_date": i.paid_date.isoformat() if i.paid_date else None,
        "payment_mode": i.payment_mode,
        "payment_reference": i.payment_reference,

        "created_at": i.created_at.isoformat() if i.created_at else None,
        "updated_at": i.updated_at.isoformat() if i.updated_at else None,
    }


# ═══════════════════════════════════════════
#  Activity Log
# ═══════════════════════════════════════════

async def get_case_activities(db: AsyncSession, case_id: uuid.UUID, limit: int = 50) -> list:
    result = await db.execute(
        select(CaseActivity)
        .where(CaseActivity.case_id == case_id)
        .order_by(desc(CaseActivity.created_at))
        .limit(limit)
    )
    return [
        {
            "id": str(a.id),
            "activity_type": a.activity_type,
            "description": a.description,
            "metadata": a.activity_metadata,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in result.scalars().all()
    ]


async def get_recent_activities(db: AsyncSession, lawyer_id: uuid.UUID, limit: int = 20) -> list:
    """Recent activities across all cases for the dashboard."""
    result = await db.execute(
        select(CaseActivity, Case.title, Case.case_number)
        .join(Case, Case.id == CaseActivity.case_id)
        .where(CaseActivity.lawyer_id == lawyer_id)
        .order_by(desc(CaseActivity.created_at))
        .limit(limit)
    )
    activities = []
    for a, case_title, case_number in result.fetchall():
        activities.append({
            "id": str(a.id),
            "case_id": str(a.case_id),
            "case_title": case_title,
            "case_number": case_number,
            "activity_type": a.activity_type,
            "description": a.description,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        })
    return activities
