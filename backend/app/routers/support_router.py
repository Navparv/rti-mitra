"""
Support Ticket Router - User and Admin endpoints
"""
import uuid as _uuid
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from ..models.database import get_db
from .auth_router import get_current_user
from .admin_router import require_admin
from ..services import support_service as svc

logger = logging.getLogger(__name__)


router = APIRouter(prefix="/support", tags=["Support"])


# ═══════════════════════════════════════════
#  Pydantic Schemas
# ═══════════════════════════════════════════

class TicketCreate(BaseModel):
    type: str = Field(default="feedback", description="feedback, feature_request, enhancement, bug_report, assistance")
    subject: str = Field(..., min_length=3, max_length=300)
    description: str = Field(..., min_length=5)
    metadata: Optional[dict] = None


class TicketUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_to: Optional[str] = None
    tags: Optional[list] = None
    resolution_notes: Optional[str] = None


class MessageCreate(BaseModel):
    message: str = Field(..., min_length=1)


class AdminMessageCreate(BaseModel):
    message: str = Field(..., min_length=1)
    is_internal: bool = False


# ═══════════════════════════════════════════
#  User Endpoints
# ═══════════════════════════════════════════

@router.post("/tickets")
async def create_ticket(
    body: TicketCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Create a new support ticket"""
    return await svc.create_ticket(db, user.id, body.model_dump())


@router.get("/tickets")
async def list_my_tickets(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """List all my support tickets"""
    return await svc.get_user_tickets(db, user.id, status, page, page_size)


@router.get("/tickets/{ticket_id}")
async def get_my_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Get a specific ticket with messages"""
    result = await svc.get_ticket(db, _uuid.UUID(ticket_id), user.id)
    if not result:
        raise HTTPException(404, "Ticket not found")
    
    # Mark admin messages as read
    await svc.mark_messages_read(db, _uuid.UUID(ticket_id), is_admin=False)
    
    # Filter out internal messages for users
    if "messages" in result:
        result["messages"] = [m for m in result["messages"] if not m.get("is_internal")]
    
    return result


@router.post("/tickets/{ticket_id}/messages")
async def add_message_to_ticket(
    ticket_id: str,
    body: MessageCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Add a message to my ticket (only if chat is unlocked)"""
    result = await svc.add_user_message(
        db, _uuid.UUID(ticket_id), user.id, body.message
    )
    if not result:
        raise HTTPException(404, "Ticket not found")
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


# ═══════════════════════════════════════════
#  Admin Endpoints
# ═══════════════════════════════════════════

@router.get("/admin/stats")
async def get_ticket_stats(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Get ticket statistics"""
    return await svc.get_ticket_stats(db)


@router.get("/admin/tickets")
async def list_all_tickets(
    status: Optional[str] = None,
    type: Optional[str] = None,
    priority: Optional[str] = None,
    search: Optional[str] = None,
    assigned_to: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Admin: List all tickets with filters"""
    assigned_uuid = _uuid.UUID(assigned_to) if assigned_to else None
    return await svc.get_all_tickets(
        db, status, type, priority, search, assigned_uuid, page, page_size
    )


@router.get("/admin/tickets/{ticket_id}")
async def admin_get_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Admin: Get a specific ticket with all messages (including internal)"""
    result = await svc.get_ticket(db, _uuid.UUID(ticket_id))
    if not result:
        raise HTTPException(404, "Ticket not found")
    
    # Mark user messages as read by admin
    await svc.mark_messages_read(db, _uuid.UUID(ticket_id), is_admin=True)
    
    return result


@router.put("/admin/tickets/{ticket_id}")
async def admin_update_ticket(
    ticket_id: str,
    body: TicketUpdate,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Admin: Update ticket details"""
    data = body.model_dump(exclude_none=True)
    data["admin_id"] = admin.id
    
    # Convert assigned_to string to UUID if provided
    if "assigned_to" in data and data["assigned_to"]:
        data["assigned_to"] = _uuid.UUID(data["assigned_to"])
    
    result = await svc.update_ticket(db, _uuid.UUID(ticket_id), data)
    if not result:
        raise HTTPException(404, "Ticket not found")
    return result


@router.post("/admin/tickets/{ticket_id}/messages")
async def admin_add_message(
    ticket_id: str,
    body: AdminMessageCreate,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Admin: Add a message to a ticket"""
    result = await svc.add_admin_message(
        db, _uuid.UUID(ticket_id), admin.id, body.message, body.is_internal
    )
    if not result:
        raise HTTPException(404, "Ticket not found")
    return result


@router.delete("/admin/tickets/{ticket_id}")
async def admin_delete_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Admin: Delete a ticket"""
    success = await svc.delete_ticket(db, _uuid.UUID(ticket_id))
    if not success:
        raise HTTPException(404, "Ticket not found")
    return {"message": "Ticket deleted"}
