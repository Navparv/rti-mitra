"""
Navparv — Donation Router

Handles donation payments via Razorpay.
Donations are separate from service payments — they support the platform’s mission.
Supports both authenticated and anonymous donations.
"""

import hmac
import hashlib
import uuid
import logging
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from app.config import settings
from app.models.database import get_db
from app.models.rti_models import Donation, DonationStatus, User
from app.routers.auth_router import get_current_user, get_optional_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/donations", tags=["Donations"])

MIN_DONATION_INR = 10  # ₹10 minimum
MAX_DONATION_INR = 100_000  # ₹1,00,000 max


# ── Schemas ──

class DonationCreateRequest(BaseModel):
    amount: float = Field(..., ge=10, le=100000, description="Donation amount in INR (₹10 – ₹1,00,000)")
    donor_name: Optional[str] = Field(None, max_length=255)
    donor_email: Optional[str] = Field(None, max_length=255)
    donor_message: Optional[str] = Field(None, max_length=1000)
    is_anonymous: bool = False


class DonationOrderResponse(BaseModel):
    razorpay_order_id: str
    amount_paise: int
    currency: str = "INR"
    key_id: str
    donation_id: str


class DonationVerifyRequest(BaseModel):
    donation_id: str
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


# ── Helper: Get optional current user (no 401 if unauthenticated) ──

async def get_optional_user_dep(db: AsyncSession = Depends(get_db)):
    """Returns None if no valid auth token is present."""
    # This is handled by get_optional_user from auth_router
    return None


# ── Endpoints ──

@router.post("/create-order", response_model=DonationOrderResponse)
async def create_donation_order(
    req: DonationCreateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_optional_user),
):
    """
    Create a Razorpay order for a donation.
    Authentication is optional — anonymous donations are welcome.
    """
    if req.amount < MIN_DONATION_INR:
        raise HTTPException(status_code=400, detail=f"Minimum donation is ₹{MIN_DONATION_INR}")
    if req.amount > MAX_DONATION_INR:
        raise HTTPException(status_code=400, detail=f"Maximum donation is ₹{MAX_DONATION_INR:,.0f}")

    amount_paise = int(req.amount * 100)
    donation_id = uuid.uuid4()

    try:
        # Create Razorpay order
        client = None
        try:
            import razorpay
            if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
                client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
        except Exception:
            pass

        if client:
            order = client.order.create({
                "amount": amount_paise,
                "currency": "INR",
                "receipt": f"don_{donation_id.hex[:16]}",
                "notes": {
                    "type": "donation",
                    "donation_id": str(donation_id),
                    "donor_name": req.donor_name or "Anonymous",
                    "amount_inr": str(req.amount),
                },
            })
            order_id = order["id"]
        else:
            # Dev mode mock
            order_id = f"order_donate_mock_{uuid.uuid4().hex[:10]}"

        # Save donation record
        donation = Donation(
            id=donation_id,
            user_id=user.id if user else None,
            donor_name=req.donor_name or (user.full_name if user else None),
            donor_email=req.donor_email or (user.email if user else None),
            donor_message=req.donor_message,
            is_anonymous=req.is_anonymous,
            amount=req.amount,
            currency="INR",
            status=DonationStatus.PENDING,
            razorpay_order_id=order_id,
        )
        db.add(donation)
        await db.commit()

        logger.info(f"Donation order created: ₹{req.amount} by {req.donor_name or 'Anonymous'} (order={order_id})")

        return DonationOrderResponse(
            razorpay_order_id=order_id,
            amount_paise=amount_paise,
            currency="INR",
            key_id=settings.RAZORPAY_KEY_ID or "rzp_test_mock",
            donation_id=str(donation_id),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Donation order creation failed: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to create donation order: {str(e)}")


@router.post("/verify")
async def verify_donation(
    req: DonationVerifyRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Verify a donation payment after Razorpay checkout.
    No authentication required (anonymous donations).
    """
    try:
        # Find the donation record
        result = await db.execute(
            select(Donation).where(
                Donation.id == uuid.UUID(req.donation_id),
                Donation.razorpay_order_id == req.razorpay_order_id,
            )
        )
        donation = result.scalar_one_or_none()
        if not donation:
            raise HTTPException(status_code=404, detail="Donation record not found")

        if donation.status == DonationStatus.SUCCESS:
            return {
                "success": True,
                "message": "Donation already recorded. Thank you!",
                "amount": donation.amount,
            }

        # Verify Razorpay signature
        if settings.RAZORPAY_KEY_SECRET:
            message = f"{req.razorpay_order_id}|{req.razorpay_payment_id}"
            expected = hmac.new(
                settings.RAZORPAY_KEY_SECRET.encode(),
                message.encode(),
                hashlib.sha256,
            ).hexdigest()
            if expected != req.razorpay_signature:
                donation.status = DonationStatus.FAILED
                await db.commit()
                raise HTTPException(status_code=400, detail="Payment signature verification failed")

        # Mark as success
        donation.razorpay_payment_id = req.razorpay_payment_id
        donation.razorpay_signature = req.razorpay_signature
        donation.status = DonationStatus.SUCCESS
        donation.updated_at = datetime.utcnow()
        await db.commit()

        logger.info(f"Donation verified: ₹{donation.amount} from {donation.donor_name or 'Anonymous'} (payment={req.razorpay_payment_id})")

        return {
            "success": True,
            "message": f"Thank you for your generous donation of ₹{donation.amount:.0f}! Your support keeps {settings.PRODUCT_NAME} running.",
            "amount": donation.amount,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Donation verification failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Donation verification failed")


@router.get("/stats")
async def get_donation_stats(
    db: AsyncSession = Depends(get_db),
):
    """
    Public donation statistics — total raised, donor count, etc.
    Does NOT expose individual donor information.
    """
    # Total amount raised
    total_result = await db.execute(
        select(func.coalesce(func.sum(Donation.amount), 0)).where(
            Donation.status == DonationStatus.SUCCESS
        )
    )
    total_raised = float(total_result.scalar() or 0)

    # Total donor count
    count_result = await db.execute(
        select(func.count(Donation.id)).where(
            Donation.status == DonationStatus.SUCCESS
        )
    )
    total_donors = int(count_result.scalar() or 0)

    # Recent public donations (non-anonymous, last 10)
    recent_result = await db.execute(
        select(Donation).where(
            Donation.status == DonationStatus.SUCCESS,
            Donation.is_anonymous == False,
        ).order_by(desc(Donation.created_at)).limit(10)
    )
    recent_donations = recent_result.scalars().all()

    supporters = []
    for d in recent_donations:
        supporters.append({
            "name": d.donor_name or "Supporter",
            "amount": d.amount,
            "message": d.donor_message,
            "date": d.created_at.isoformat() if d.created_at else None,
        })

    return {
        "total_raised_inr": total_raised,
        "total_donors": total_donors,
        "recent_supporters": supporters,
        "goal_inr": 50000,  # fundraising goal — can make this configurable later
        "goal_description": "Server & AI infrastructure costs for 2026",
    }


@router.get("/my-donations")
async def get_my_donations(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100),
):
    """Get the current user's donation history."""
    result = await db.execute(
        select(Donation).where(
            Donation.user_id == user.id,
            Donation.status == DonationStatus.SUCCESS,
        ).order_by(desc(Donation.created_at)).limit(limit)
    )
    donations = result.scalars().all()

    return {
        "donations": [
            {
                "id": str(d.id),
                "amount": d.amount,
                "message": d.donor_message,
                "date": d.created_at.isoformat() if d.created_at else None,
                "razorpay_payment_id": d.razorpay_payment_id,
            }
            for d in donations
        ],
        "total_donated": sum(d.amount for d in donations),
    }
