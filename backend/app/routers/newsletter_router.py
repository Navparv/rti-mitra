"""
Newsletter subscription router — public endpoint for email capture.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.database import get_db
from app.models.rti_models import NewsletterSubscriber
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


class NewsletterSubscribeRequest(BaseModel):
    email: EmailStr
    name: Optional[str] = Field(None, max_length=200)
    source: Optional[str] = Field("footer", max_length=50)


class NewsletterUnsubscribeRequest(BaseModel):
    email: EmailStr


@router.post("/newsletter/subscribe")
async def subscribe_newsletter(payload: NewsletterSubscribeRequest, db: AsyncSession = Depends(get_db)):
    """Subscribe an email to the newsletter."""
    # Check if already subscribed
    result = await db.execute(
        select(NewsletterSubscriber).where(NewsletterSubscriber.email == payload.email)
    )
    existing = result.scalar_one_or_none()

    if existing:
        if existing.is_active:
            return {"status": "ok", "message": "Already subscribed"}
        # Reactivate
        existing.is_active = True
        existing.unsubscribed_at = None
        existing.source = payload.source or "footer"
        if payload.name:
            existing.name = payload.name
        await db.commit()
        logger.info("newsletter re-subscribed: %s", payload.email)
        return {"status": "ok", "message": "Welcome back! Subscription reactivated."}

    subscriber = NewsletterSubscriber(
        email=payload.email,
        name=payload.name,
        source=payload.source or "footer",
    )
    db.add(subscriber)
    await db.commit()
    logger.info("newsletter new subscriber: %s", payload.email)
    return {"status": "ok", "message": "Successfully subscribed to RTI Mitra newsletter!"}


@router.post("/newsletter/unsubscribe")
async def unsubscribe_newsletter(payload: NewsletterUnsubscribeRequest, db: AsyncSession = Depends(get_db)):
    """Unsubscribe an email from the newsletter."""
    from datetime import datetime

    result = await db.execute(
        select(NewsletterSubscriber).where(NewsletterSubscriber.email == payload.email)
    )
    existing = result.scalar_one_or_none()

    if not existing:
        raise HTTPException(status_code=404, detail="Email not found")

    existing.is_active = False
    existing.unsubscribed_at = datetime.utcnow()
    await db.commit()
    logger.info("newsletter unsubscribed: %s", payload.email)
    return {"status": "ok", "message": "Successfully unsubscribed"}
