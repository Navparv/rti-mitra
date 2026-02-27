"""
RTI Mitra — Payment API Router
Razorpay order creation, payment verification, and webhook handler.
Saves payment records to database.
"""

import hmac
import hashlib
import uuid
import logging
from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.models.database import get_db
from app.models.rti_models import Payment, RTIApplication, PaymentStatus, ServiceTier, ApplicationStatus, User
from app.schemas.rti_schemas import (
    CreateOrderRequest,
    CreateOrderResponse,
    VerifyPaymentRequest,
    PaymentResponse,
    ServiceTierEnum,
)
from app.services.payment_service import (
    create_payment_order,
    verify_payment,
)
from app.services.fee_service import get_all_fees, get_full_service_price_paise
from app.services.token_service import add_credits, MIN_TOPUP_INR
from app.services.notification_service import notify_payment_confirmed
from app.routers.auth_router import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/payments", tags=["Payments"])


@router.post("/create-order", response_model=CreateOrderResponse)
async def create_order(
    request: CreateOrderRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Create a Razorpay payment order for the selected service tier.
    Saves a pending Payment record to database.
    """
    try:
        # Get price from DB-backed fee config
        amount = await get_full_service_price_paise(db)
        order = await create_payment_order(request, amount_paise=amount)

        # Save payment record to DB
        tier_map = {
            ServiceTierEnum.DIGITAL: ServiceTier.DIGITAL,
            ServiceTierEnum.FULL_SERVICE: ServiceTier.FULL_SERVICE,
            ServiceTierEnum.ENTERPRISE: ServiceTier.ENTERPRISE,
        }

        # Find the application if it exists
        app_id = None
        if request.application_id:
            result = await db.execute(
                select(RTIApplication).where(
                    RTIApplication.application_number == request.application_id,
                    RTIApplication.user_id == user.id,
                )
            )
            app = result.scalar_one_or_none()
            if app:
                app_id = app.id
                app.status = ApplicationStatus.PAYMENT_PENDING
                await db.flush()

        payment = Payment(
            id=uuid.uuid4(),
            user_id=user.id,
            application_id=app_id,
            amount=amount / 100,
            currency="INR",
            service_tier=tier_map.get(request.service_tier, ServiceTier.DIGITAL),
            status=PaymentStatus.PENDING,
            razorpay_order_id=order.razorpay_order_id,
        )
        db.add(payment)
        await db.commit()

        return order
    except Exception as e:
        logger.error(f"Failed to create payment order: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create payment order: {type(e).__name__}: {str(e)}",
        )


@router.post("/verify", response_model=PaymentResponse)
async def verify_payment_endpoint(
    request: VerifyPaymentRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Verify a Razorpay payment after the user completes checkout.
    Updates payment record in DB.
    """
    try:
        result = await verify_payment(request)

        # Update payment record in DB
        db_result = await db.execute(
            select(Payment).where(
                Payment.razorpay_order_id == request.razorpay_order_id,
                Payment.user_id == user.id,
            )
        )
        payment = db_result.scalar_one_or_none()

        if payment:
            payment.razorpay_payment_id = request.razorpay_payment_id
            payment.razorpay_signature = request.razorpay_signature
            payment.status = PaymentStatus.SUCCESS if result.success else PaymentStatus.FAILED

            # Update application status
            if payment.application_id and result.success:
                app_result = await db.execute(
                    select(RTIApplication).where(RTIApplication.id == payment.application_id)
                )
                app = app_result.scalar_one_or_none()
                if app:
                    app.status = ApplicationStatus.PAID

            await db.commit()

        if result.success and user.email:
            try:
                phone = getattr(user, "phone", None)
                if phone:
                    await notify_payment_confirmed(
                        phone=phone,
                        app_number=request.application_id,
                        tier="Full Service",
                    )
            except Exception as notif_err:
                logger.warning(f"Payment notification failed (non-fatal): {notif_err}")

        return result
    except Exception as e:
        logger.error(f"Payment verification failed: {e}")
        raise HTTPException(
            status_code=500,
            detail="Payment verification failed. Please try again.",
        )


@router.get("/pricing")
async def get_pricing(
    db: AsyncSession = Depends(get_db),
):
    """Get pricing information — reads all fees from the database."""
    fees = await get_all_fees(db)
    full_service_inr = fees.get("tier.full_service", 150.0)
    enterprise_inr = fees.get("tier.enterprise", 1499.0)

    return {
        "full_service": {
            "amount_inr": full_service_inr,
            "amount_paise": int(full_service_inr * 100),
            "label": "Print & Post",
            "description": "Team review + Print + ₹10 Court Fee Stamp + Registered Post (2 copies: PIO + You) + Tracking",
            "includes": [
                "Team reviews and corrects your draft",
                "Professional printing (2 copies)",
                "₹10 court fee stamp included",
                "One copy sent to PIO via registered post",
                "One copy sent to you for your records",
                "India Post tracking ID provided",
            ],
        },
        "enterprise": {
            "amount_inr": enterprise_inr,
            "amount_paise": int(enterprise_inr * 100),
            "label": "Enterprise / NGO",
            "description": "Subscription dashboard for bulk tracking (monthly)",
        },
        "platform_fees": {
            "draft_generation": fees.get("platform.draft_generation", 5.0),
            "pio_ai_search": fees.get("platform.pio_ai_search", 2.0),
            "pdf_generation": fees.get("platform.pdf_generation", 0.0),
        },
        "physical_fees": {
            "printing": fees.get("physical.printing", 15.0),
            "court_fee_stamp": fees.get("physical.court_fee_stamp", 10.0),
            "registered_post": fees.get("physical.registered_post", 50.0),
            "packaging": fees.get("physical.packaging", 5.0),
        },
        "system": {
            "min_topup_inr": fees.get("system.min_topup_inr", 20.0),
            "gateway_fee_percent": fees.get("system.gateway_fee_percent", 2.0),
            "min_draft_balance": fees.get("system.min_draft_balance", 10.0),
        },
        "currency": "INR",
        "payment_methods": ["UPI", "Razorpay", "PhonePe", "Google Pay", "Credit/Debit Card"],
    }


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Razorpay webhook handler for async payment events.
    Verifies webhook signature before processing.
    """
    # Verify webhook signature
    body = await request.body()
    received_signature = request.headers.get("X-Razorpay-Signature", "")

    if settings.RAZORPAY_KEY_SECRET and received_signature:
        expected_signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode(),
            body,
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(expected_signature, received_signature):
            logger.warning("Invalid webhook signature — rejecting")
            raise HTTPException(status_code=400, detail="Invalid webhook signature")

    payload = await request.json()
    event = payload.get("event", "")

    if event == "payment.captured":
        payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
        order_id = payment_entity.get("order_id")

        if order_id:
            result = await db.execute(
                select(Payment).where(Payment.razorpay_order_id == order_id)
            )
            payment = result.scalar_one_or_none()
            if payment:
                payment.status = PaymentStatus.SUCCESS
                payment.razorpay_payment_id = payment_entity.get("id")

                if payment.application_id:
                    app_result = await db.execute(
                        select(RTIApplication).where(RTIApplication.id == payment.application_id)
                    )
                    app = app_result.scalar_one_or_none()
                    if app:
                        app.status = ApplicationStatus.PAID

                await db.commit()
                logger.info(f"Webhook: Payment {order_id} captured successfully")

        return {"status": "processed", "event": event}

    elif event == "payment.failed":
        payment_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
        order_id = payment_entity.get("order_id")

        if order_id:
            result = await db.execute(
                select(Payment).where(Payment.razorpay_order_id == order_id)
            )
            payment = result.scalar_one_or_none()
            if payment:
                payment.status = PaymentStatus.FAILED
                await db.commit()

        return {"status": "processed", "event": event}

    elif event == "refund.created":
        return {"status": "processed", "event": event}

    return {"status": "ignored", "event": event}


# ═══════════════════════════════════════════
#  Credit Top-Up Flow
# ═══════════════════════════════════════════

class CreditTopupRequest(BaseModel):
    amount: float = Field(..., ge=20, description="Amount in INR (minimum ₹20)")


class CreditTopupOrderResponse(BaseModel):
    razorpay_order_id: str
    amount_paise: int
    currency: str = "INR"
    key_id: str


class CreditVerifyRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    amount: float


@router.post("/credits/create-order", response_model=CreditTopupOrderResponse)
async def create_credit_order(
    req: CreditTopupRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Create a Razorpay order for credit top-up.
    Minimum amount: ₹20.
    """
    if req.amount < MIN_TOPUP_INR:
        raise HTTPException(status_code=400, detail=f"Minimum top-up amount is ₹{MIN_TOPUP_INR}")

    amount_paise = int(req.amount * 100)

    try:
        client = None
        try:
            import razorpay
            if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
                client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
        except Exception as e:
            logger.warning(f"Razorpay client initialization failed — running in dev mode with mock orders: {e}")
            pass

        if client:
            order = client.order.create({
                "amount": amount_paise,
                "currency": "INR",
                "receipt": f"cr_{str(user.id).replace('-','')[:12]}_{uuid.uuid4().hex[:8]}",
                "notes": {
                    "user_id": str(user.id),
                    "type": "credit_topup",
                    "amount_inr": str(req.amount),
                },
            })
            order_id = order["id"]
        else:
            # Dev mode mock
            order_id = f"order_credit_mock_{uuid.uuid4().hex[:12]}"

        # Save payment record
        payment = Payment(
            id=uuid.uuid4(),
            user_id=user.id,
            application_id=None,
            amount=req.amount,
            currency="INR",
            service_tier=ServiceTier.DIGITAL,  # reuse enum, not relevant for credits
            status=PaymentStatus.PENDING,
            razorpay_order_id=order_id,
        )
        db.add(payment)
        await db.commit()

        return CreditTopupOrderResponse(
            razorpay_order_id=order_id,
            amount_paise=amount_paise,
            currency="INR",
            key_id=settings.RAZORPAY_KEY_ID or "rzp_test_mock",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Credit order creation failed: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to create credit order: {type(e).__name__}: {str(e)}")


@router.post("/credits/verify")
async def verify_credit_payment(
    req: CreditVerifyRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Verify a credit top-up payment and add credits to user balance.
    """
    try:
        # Verify signature
        if settings.RAZORPAY_KEY_SECRET:
            message = f"{req.razorpay_order_id}|{req.razorpay_payment_id}"
            expected = hmac.new(
                settings.RAZORPAY_KEY_SECRET.encode(),
                message.encode(),
                hashlib.sha256,
            ).hexdigest()
            logger.info(f"Credit verify: order={req.razorpay_order_id} payment={req.razorpay_payment_id} sig_match={expected == req.razorpay_signature}")
            if expected != req.razorpay_signature:
                raise HTTPException(status_code=400, detail="Payment signature verification failed")

        # Update payment record
        result = await db.execute(
            select(Payment).where(
                Payment.razorpay_order_id == req.razorpay_order_id,
                Payment.user_id == user.id,
            )
        )
        payment = result.scalar_one_or_none()
        if not payment:
            raise HTTPException(status_code=404, detail="Payment record not found")

        if payment.status == PaymentStatus.SUCCESS:
            return {"success": True, "message": "Credits already added", "balance": float(user.credit_balance or 0)}

        payment.razorpay_payment_id = req.razorpay_payment_id
        payment.razorpay_signature = req.razorpay_signature
        payment.status = PaymentStatus.SUCCESS

        # Add credits to user balance
        # Refresh user from DB to get latest balance
        user_result = await db.execute(select(User).where(User.id == user.id))
        db_user = user_result.scalar_one()

        tx = await add_credits(
            db, db_user,
            amount=req.amount,
            razorpay_payment_id=req.razorpay_payment_id,
            description=f"Credit top-up ₹{req.amount:.2f}",
        )
        await db.commit()

        return {
            "success": True,
            "message": f"₹{req.amount:.2f} credits added successfully",
            "balance": tx.balance_after,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Credit verification failed: {e}")
        raise HTTPException(status_code=500, detail="Credit verification failed.")
