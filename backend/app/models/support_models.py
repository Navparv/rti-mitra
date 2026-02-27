"""
Support Ticket & Feedback System Models
"""
import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Text, DateTime, Boolean, ForeignKey, Enum as SQLEnum
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
import enum

from .database import Base


class TicketType(str, enum.Enum):
    FEEDBACK = "feedback"
    FEATURE_REQUEST = "feature_request"
    ENHANCEMENT = "enhancement"
    BUG_REPORT = "bug_report"
    ASSISTANCE = "assistance"


class TicketStatus(str, enum.Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    AWAITING_USER = "awaiting_user"
    RESOLVED = "resolved"
    CLOSED = "closed"


class TicketPriority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class SupportTicket(Base):
    """
    Support tickets for feedback, feature requests, bug reports, etc.
    """
    __tablename__ = "support_tickets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_number = Column(String(20), unique=True, nullable=False)  # e.g., TKT-000001
    
    # Ticket creator
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Ticket details
    type = Column(String(30), nullable=False, default="feedback")  # feedback, feature_request, enhancement, bug_report, assistance
    subject = Column(String(300), nullable=False)
    description = Column(Text, nullable=False)
    
    # Status & Priority
    status = Column(String(20), nullable=False, default="open")  # open, in_progress, awaiting_user, resolved, closed
    priority = Column(String(20), nullable=True, default="medium")  # low, medium, high, urgent (set by admin)
    
    # Assignment
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)  # Admin assigned to handle
    
    # Chat control
    chat_unlocked = Column(Boolean, default=False)  # User can only reply after admin responds first
    
    # Metadata
    tags = Column(JSONB, default=list)  # e.g., ["ui", "payment", "rti"]
    extra_data = Column("metadata", JSONB, default=dict)  # Additional data like browser info, page URL, etc.
    
    # Resolution
    resolution_notes = Column(Text, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", foreign_keys=[user_id], backref="support_tickets")
    assignee = relationship("User", foreign_keys=[assigned_to])
    resolver = relationship("User", foreign_keys=[resolved_by])
    messages = relationship("TicketMessage", back_populates="ticket", cascade="all, delete-orphan", order_by="TicketMessage.created_at")


class TicketMessage(Base):
    """
    Messages in a support ticket thread (chat).
    """
    __tablename__ = "ticket_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id = Column(UUID(as_uuid=True), ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False)
    
    # Sender
    sender_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    is_admin = Column(Boolean, default=False)  # True if sent by admin
    
    # Message content
    message = Column(Text, nullable=False)
    attachments = Column(JSONB, default=list)  # URLs to attachments if any
    
    # Read status
    is_read = Column(Boolean, default=False)
    read_at = Column(DateTime, nullable=True)
    
    # Internal note (only visible to admins)
    is_internal = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    ticket = relationship("SupportTicket", back_populates="messages")
    sender = relationship("User")
