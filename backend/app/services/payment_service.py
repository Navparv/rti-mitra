"""
RTI Mitra — Payment Service (Razorpay Integration)
Handles order creation, payment verification, and webhook processing.

Pricing is loaded from the fee_config DB table via fee_service.
"""

import hmac
import hashlib
from typing import Optional
from app.config import settings
from app.schemas.rti_schemas import (
    CreateOrderRequest,
    CreateOrderResponse,
    VerifyPaymentRequest,
    PaymentResponse,
    ServiceTierEnum,
)


def _get_razorpay_client():
    """Lazy-load Razorpay client."""
    try:
        import razorpay
        return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    except Exception:
        return None


async def create_payment_order(request: CreateOrderRequest, amount_paise: int = 15000) -> CreateOrderResponse:
    """
    Create a Razorpay order. The amount_paise should be passed from the caller
    (loaded from fee_config via fee_service).
    """
    client = _get_razorpay_client()
    if client and settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
        # Production: Create real Razorpay order
        order = client.order.create({
            "amount": amount_paise,
            "currency": "INR",
            "receipt": f"rti_{request.application_id}",
            "notes": {
                "application_id": request.application_id,
                "service_tier": request.service_tier.value,
            },
        })
        return CreateOrderResponse(
            razorpay_order_id=order["id"],
            amount=amount_paise,
            currency="INR",
            key_id=settings.RAZORPAY_KEY_ID,
        )
    else:
        # Dev mode: Mock order
        import uuid
        return CreateOrderResponse(
            razorpay_order_id=f"order_mock_{uuid.uuid4().hex[:12]}",
            amount=amount_paise,
            currency="INR",
            key_id=settings.RAZORPAY_KEY_ID or "rzp_test_mock",
        )


async def verify_payment(request: VerifyPaymentRequest) -> PaymentResponse:
    """
    Verify Razorpay payment signature.
    In dev mode, always returns success.
    """
    if not settings.RAZORPAY_KEY_SECRET:
        # Dev mode: Accept all
        return PaymentResponse(
            success=True,
            message="Payment verified (dev mode)",
            application_number=request.application_id,
        )

    # Production: Verify HMAC signature
    message = f"{request.razorpay_order_id}|{request.razorpay_payment_id}"
    expected_signature = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()

    if expected_signature == request.razorpay_signature:
        return PaymentResponse(
            success=True,
            message="Payment verified successfully",
            application_number=request.application_id,
        )
    else:
        return PaymentResponse(
            success=False,
            message="Payment verification failed — signature mismatch",
        )
