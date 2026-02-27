"""
Support Ticket Service Layer
"""
import uuid
from datetime import datetime
from typing import Optional, List
from sqlalchemy import select, func, or_, and_, desc, asc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.support_models import SupportTicket, TicketMessage


# ═══════════════════════════════════════════
#  Ticket Number Generator
# ═══════════════════════════════════════════

async def generate_ticket_number(db: AsyncSession) -> str:
    """Generate unique ticket number like TKT-000001"""
    result = await db.execute(
        select(func.count()).select_from(SupportTicket)
    )
    count = result.scalar() or 0
    return f"TKT-{(count + 1):06d}"


# ═══════════════════════════════════════════
#  User Operations
# ═══════════════════════════════════════════

async def create_ticket(
    db: AsyncSession,
    user_id: uuid.UUID,
    data: dict
) -> dict:
    """Create a new support ticket"""
    ticket_number = await generate_ticket_number(db)
    
    ticket = SupportTicket(
        ticket_number=ticket_number,
        user_id=user_id,
        type=data.get("type", "feedback"),
        subject=data["subject"],
        description=data["description"],
        status="open",
        priority="medium",
        extra_data=data.get("metadata", {}),
    )
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)
    
    return await _ticket_to_dict(db, ticket)


async def get_user_tickets(
    db: AsyncSession,
    user_id: uuid.UUID,
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """Get all tickets for a user"""
    q = select(SupportTicket).where(SupportTicket.user_id == user_id)
    
    if status:
        q = q.where(SupportTicket.status == status)
    
    # Count total
    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar() or 0
    
    # Get paginated results
    q = q.order_by(desc(SupportTicket.updated_at))
    q = q.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(q)
    tickets = result.scalars().all()
    
    return {
        "items": [await _ticket_to_dict(db, t) for t in tickets],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def get_ticket(
    db: AsyncSession,
    ticket_id: uuid.UUID,
    user_id: Optional[uuid.UUID] = None,
) -> Optional[dict]:
    """Get a single ticket with messages"""
    q = select(SupportTicket).where(SupportTicket.id == ticket_id)
    
    # If user_id provided, ensure they own the ticket (for non-admin access)
    if user_id:
        q = q.where(SupportTicket.user_id == user_id)
    
    q = q.options(selectinload(SupportTicket.messages))
    result = await db.execute(q)
    ticket = result.scalar_one_or_none()
    
    if not ticket:
        return None
    
    return await _ticket_to_dict(db, ticket, include_messages=True)


async def add_user_message(
    db: AsyncSession,
    ticket_id: uuid.UUID,
    user_id: uuid.UUID,
    message_text: str,
) -> Optional[dict]:
    """User adds a message to their ticket (only if chat is unlocked)"""
    # Get ticket and verify ownership and chat status
    result = await db.execute(
        select(SupportTicket).where(
            SupportTicket.id == ticket_id,
            SupportTicket.user_id == user_id,
        )
    )
    ticket = result.scalar_one_or_none()
    
    if not ticket:
        return None
    
    # Check if chat is unlocked
    if not ticket.chat_unlocked:
        return {"error": "Chat is locked. Please wait for admin response."}
    
    # Check if ticket is closed
    if ticket.status in ("resolved", "closed"):
        return {"error": "Cannot reply to a closed ticket."}
    
    # Create message
    msg = TicketMessage(
        ticket_id=ticket_id,
        sender_id=user_id,
        is_admin=False,
        message=message_text,
    )
    db.add(msg)
    
    # Update ticket status if needed
    if ticket.status == "awaiting_user":
        ticket.status = "in_progress"
    ticket.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(msg)
    
    return _message_to_dict(msg)


# ═══════════════════════════════════════════
#  Admin Operations
# ═══════════════════════════════════════════

async def get_all_tickets(
    db: AsyncSession,
    status: Optional[str] = None,
    type: Optional[str] = None,
    priority: Optional[str] = None,
    search: Optional[str] = None,
    assigned_to: Optional[uuid.UUID] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """Admin: Get all tickets with filters"""
    q = select(SupportTicket)
    
    if status:
        q = q.where(SupportTicket.status == status)
    if type:
        q = q.where(SupportTicket.type == type)
    if priority:
        q = q.where(SupportTicket.priority == priority)
    if assigned_to:
        q = q.where(SupportTicket.assigned_to == assigned_to)
    if search:
        search_term = f"%{search}%"
        q = q.where(
            or_(
                SupportTicket.ticket_number.ilike(search_term),
                SupportTicket.subject.ilike(search_term),
                SupportTicket.description.ilike(search_term),
            )
        )
    
    # Count total
    count_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(count_q)).scalar() or 0
    
    # Get paginated results (newest first, but prioritize by priority)
    q = q.order_by(
        asc(SupportTicket.status == "resolved"),
        asc(SupportTicket.status == "closed"),
        desc(SupportTicket.priority == "urgent"),
        desc(SupportTicket.priority == "high"),
        desc(SupportTicket.updated_at),
    )
    q = q.offset((page - 1) * page_size).limit(page_size)
    
    result = await db.execute(q)
    tickets = result.scalars().all()
    
    return {
        "items": [await _ticket_to_dict(db, t) for t in tickets],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def get_ticket_stats(db: AsyncSession) -> dict:
    """Admin: Get ticket statistics"""
    # Total by status
    result = await db.execute(
        select(SupportTicket.status, func.count(SupportTicket.id))
        .group_by(SupportTicket.status)
    )
    by_status = {row[0]: row[1] for row in result.all()}
    
    # Total by type
    result = await db.execute(
        select(SupportTicket.type, func.count(SupportTicket.id))
        .group_by(SupportTicket.type)
    )
    by_type = {row[0]: row[1] for row in result.all()}
    
    # Total by priority
    result = await db.execute(
        select(SupportTicket.priority, func.count(SupportTicket.id))
        .group_by(SupportTicket.priority)
    )
    by_priority = {row[0]: row[1] for row in result.all()}
    
    # Unread messages count (messages from users that admins haven't read)
    result = await db.execute(
        select(func.count())
        .select_from(TicketMessage)
        .where(TicketMessage.is_admin == False, TicketMessage.is_read == False)
    )
    unread_messages = result.scalar() or 0
    
    return {
        "by_status": by_status,
        "by_type": by_type,
        "by_priority": by_priority,
        "total": sum(by_status.values()),
        "open": by_status.get("open", 0) + by_status.get("in_progress", 0) + by_status.get("awaiting_user", 0),
        "unread_messages": unread_messages,
    }


async def update_ticket(
    db: AsyncSession,
    ticket_id: uuid.UUID,
    data: dict,
) -> Optional[dict]:
    """Admin: Update ticket details"""
    result = await db.execute(
        select(SupportTicket).where(SupportTicket.id == ticket_id)
    )
    ticket = result.scalar_one_or_none()
    
    if not ticket:
        return None
    
    allowed_fields = ["status", "priority", "assigned_to", "tags", "resolution_notes"]
    for key in allowed_fields:
        if key in data:
            setattr(ticket, key, data[key])
    
    # If status is resolved/closed, set resolved_at
    if data.get("status") in ("resolved", "closed") and not ticket.resolved_at:
        ticket.resolved_at = datetime.utcnow()
        ticket.resolved_by = data.get("admin_id")
    
    ticket.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(ticket)
    
    return await _ticket_to_dict(db, ticket)


async def add_admin_message(
    db: AsyncSession,
    ticket_id: uuid.UUID,
    admin_id: uuid.UUID,
    message_text: str,
    is_internal: bool = False,
) -> Optional[dict]:
    """Admin adds a message to a ticket"""
    result = await db.execute(
        select(SupportTicket).where(SupportTicket.id == ticket_id)
    )
    ticket = result.scalar_one_or_none()
    
    if not ticket:
        return None
    
    # Create message
    msg = TicketMessage(
        ticket_id=ticket_id,
        sender_id=admin_id,
        is_admin=True,
        message=message_text,
        is_internal=is_internal,
    )
    db.add(msg)
    
    # Unlock chat for user (first admin response unlocks)
    if not ticket.chat_unlocked and not is_internal:
        ticket.chat_unlocked = True
    
    # Update ticket status
    if not is_internal:
        if ticket.status == "open":
            ticket.status = "in_progress"
        elif ticket.status == "in_progress":
            ticket.status = "awaiting_user"
    
    ticket.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(msg)
    
    return _message_to_dict(msg)


async def mark_messages_read(
    db: AsyncSession,
    ticket_id: uuid.UUID,
    is_admin: bool,
) -> int:
    """Mark messages as read"""
    result = await db.execute(
        select(TicketMessage).where(
            TicketMessage.ticket_id == ticket_id,
            TicketMessage.is_admin != is_admin,  # Mark opposite party's messages as read
            TicketMessage.is_read == False,
        )
    )
    messages = result.scalars().all()
    
    count = 0
    for msg in messages:
        msg.is_read = True
        msg.read_at = datetime.utcnow()
        count += 1
    
    await db.commit()
    return count


async def delete_ticket(
    db: AsyncSession,
    ticket_id: uuid.UUID,
) -> bool:
    """Admin: Delete a ticket"""
    result = await db.execute(
        select(SupportTicket).where(SupportTicket.id == ticket_id)
    )
    ticket = result.scalar_one_or_none()
    
    if not ticket:
        return False
    
    await db.delete(ticket)
    await db.commit()
    return True


# ═══════════════════════════════════════════
#  Helper Functions
# ═══════════════════════════════════════════

async def _ticket_to_dict(
    db: AsyncSession,
    ticket: SupportTicket,
    include_messages: bool = False,
) -> dict:
    """Convert ticket to dictionary"""
    # Get user info
    from ..models.rti_models import User
    user_result = await db.execute(
        select(User).where(User.id == ticket.user_id)
    )
    user = user_result.scalar_one_or_none()
    
    # Get assignee info if exists
    assignee = None
    if ticket.assigned_to:
        assignee_result = await db.execute(
            select(User).where(User.id == ticket.assigned_to)
        )
        assignee = assignee_result.scalar_one_or_none()
    
    # Count unread messages
    unread_result = await db.execute(
        select(func.count())
        .select_from(TicketMessage)
        .where(
            TicketMessage.ticket_id == ticket.id,
            TicketMessage.is_read == False,
        )
    )
    unread_count = unread_result.scalar() or 0
    
    result = {
        "id": str(ticket.id),
        "ticket_number": ticket.ticket_number,
        "user_id": str(ticket.user_id),
        "user_name": user.full_name if user else None,
        "user_email": user.email if user else None,
        "type": ticket.type,
        "subject": ticket.subject,
        "description": ticket.description,
        "status": ticket.status,
        "priority": ticket.priority,
        "assigned_to": str(ticket.assigned_to) if ticket.assigned_to else None,
        "assignee_name": assignee.full_name if assignee else None,
        "chat_unlocked": ticket.chat_unlocked,
        "tags": ticket.tags or [],
        "metadata": ticket.extra_data or {},
        "resolution_notes": ticket.resolution_notes,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
        "unread_count": unread_count,
    }
    
    if include_messages:
        # Get messages with sender info
        msg_result = await db.execute(
            select(TicketMessage)
            .where(TicketMessage.ticket_id == ticket.id)
            .order_by(TicketMessage.created_at)
        )
        messages = msg_result.scalars().all()
        
        # Get all sender names in one query
        sender_ids = list(set(m.sender_id for m in messages))
        if sender_ids:
            senders_result = await db.execute(
                select(User).where(User.id.in_(sender_ids))
            )
            senders = {u.id: u.full_name for u in senders_result.scalars().all()}
        else:
            senders = {}
        
        result["messages"] = [_message_to_dict(m, senders.get(m.sender_id)) for m in messages]
    
    return result


def _message_to_dict(msg: TicketMessage, sender_name: str = None) -> dict:
    """Convert message to dictionary"""
    return {
        "id": str(msg.id),
        "ticket_id": str(msg.ticket_id),
        "sender_id": str(msg.sender_id),
        "sender_name": sender_name or "Unknown",
        "is_admin": msg.is_admin,
        "message": msg.message,
        "attachments": msg.attachments or [],
        "is_read": msg.is_read,
        "is_internal": msg.is_internal,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }
