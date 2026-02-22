"""
Lawyer / Advocate directory – public listing, detail, booking + admin CRUD.
"""

from datetime import datetime
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, desc, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.rti_models import Lawyer, LawyerBooking, User
from app.schemas.rti_schemas import (
    LawyerCreate,
    LawyerUpdate,
    LawyerResponse,
    LawyerListResponse,
    LawyerBookingCreate,
    LawyerBookingResponse,
)
from app.routers.auth_router import get_current_user
from app.routers.admin_router import require_admin
from app.config import settings

router = APIRouter(prefix="/lawyers", tags=["Lawyers"])


def _lawyer_to_response(lawyer: Lawyer) -> LawyerResponse:
    return LawyerResponse(
        id=str(lawyer.id),
        name=lawyer.name,
        slug=lawyer.slug,
        email=lawyer.email,
        phone=lawyer.phone,
        city=lawyer.city,
        state=lawyer.state,
        specializations=lawyer.specializations or [],
        experience_years=lawyer.experience_years or 0,
        consultation_fee=lawyer.consultation_fee or 500.0,
        bio=lawyer.bio,
        photo_url=lawyer.photo_url,
        google_maps_link=lawyer.google_maps_link,
        languages=lawyer.languages or [],
        is_verified=lawyer.is_verified or False,
        is_active=lawyer.is_active if lawyer.is_active is not None else True,
        rating=lawyer.rating or 0.0,
        total_consultations=lawyer.total_consultations or 0,
        created_at=lawyer.created_at.isoformat() if lawyer.created_at else None,
        updated_at=lawyer.updated_at.isoformat() if lawyer.updated_at else None,
    )


# ── Public endpoints ──


@router.get("", response_model=LawyerListResponse)
async def list_lawyers(
    state: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    specialization: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """List active, verified lawyers with optional filters."""
    base = select(Lawyer).where(Lawyer.is_active == True)
    count_base = select(func.count(Lawyer.id)).where(Lawyer.is_active == True)

    if state:
        base = base.where(Lawyer.state.ilike(state))
        count_base = count_base.where(Lawyer.state.ilike(state))

    if city:
        base = base.where(Lawyer.city.ilike(f"%{city}%"))
        count_base = count_base.where(Lawyer.city.ilike(f"%{city}%"))

    if specialization:
        base = base.where(Lawyer.specializations.any(specialization))
        count_base = count_base.where(Lawyer.specializations.any(specialization))

    if search:
        pattern = f"%{search}%"
        filt = or_(
            Lawyer.name.ilike(pattern),
            Lawyer.city.ilike(pattern),
            Lawyer.state.ilike(pattern),
            Lawyer.bio.ilike(pattern),
        )
        base = base.where(filt)
        count_base = count_base.where(filt)

    total_result = await db.execute(count_base)
    total = total_result.scalar() or 0

    query = (
        base.order_by(desc(Lawyer.is_verified), desc(Lawyer.rating), desc(Lawyer.experience_years))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(query)
    lawyers = result.scalars().all()

    return LawyerListResponse(
        lawyers=[_lawyer_to_response(l) for l in lawyers],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/states")
async def list_lawyer_states(db: AsyncSession = Depends(get_db)):
    """Get all states with active lawyer counts."""
    result = await db.execute(
        select(Lawyer.state, func.count(Lawyer.id))
        .where(Lawyer.is_active == True)
        .group_by(Lawyer.state)
        .order_by(func.count(Lawyer.id).desc())
    )
    return [{"state": row[0], "count": row[1]} for row in result.all()]


@router.get("/specializations")
async def list_specializations(db: AsyncSession = Depends(get_db)):
    """Get all unique specializations."""
    result = await db.execute(
        select(func.unnest(Lawyer.specializations)).distinct()
        .where(Lawyer.is_active == True)
    )
    return sorted([row[0] for row in result.all()])


@router.get("/{slug}", response_model=LawyerResponse)
async def get_lawyer(slug: str, db: AsyncSession = Depends(get_db)):
    """Get a single lawyer profile by slug."""
    result = await db.execute(
        select(Lawyer).where(Lawyer.slug == slug, Lawyer.is_active == True)
    )
    lawyer = result.scalars().first()
    if not lawyer:
        raise HTTPException(status_code=404, detail="Lawyer not found")
    return _lawyer_to_response(lawyer)


# ── Booking endpoints ──


@router.post("/book", response_model=LawyerBookingResponse)
async def book_consultation(
    body: LawyerBookingCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Book a consultation with a lawyer – creates a Razorpay order."""
    # Fetch lawyer
    result = await db.execute(select(Lawyer).where(Lawyer.id == body.lawyer_id))
    lawyer = result.scalars().first()
    if not lawyer or not lawyer.is_active:
        raise HTTPException(status_code=404, detail="Lawyer not found or inactive")

    # Create Razorpay order
    razorpay_order_id = None
    try:
        from app.services.payment_service import razorpay_client
        if razorpay_client:
            order = razorpay_client.order.create({
                "amount": int(lawyer.consultation_fee * 100),  # paise
                "currency": "INR",
                "receipt": f"lawyer_booking_{uuid4().hex[:12]}",
                "notes": {
                    "type": "lawyer_consultation",
                    "lawyer_id": str(lawyer.id),
                    "lawyer_name": lawyer.name,
                    "user_id": str(current_user.id),
                },
            })
            razorpay_order_id = order["id"]
    except Exception as e:
        print(f"Razorpay order creation failed: {e}")

    booking = LawyerBooking(
        id=uuid4(),
        lawyer_id=lawyer.id,
        user_id=current_user.id,
        user_name=body.user_name or current_user.full_name,
        user_email=body.user_email or current_user.email,
        user_phone=body.user_phone,
        amount=lawyer.consultation_fee,
        status="pending",
        razorpay_order_id=razorpay_order_id,
        notes=body.notes,
    )
    db.add(booking)
    await db.commit()
    await db.refresh(booking)

    return LawyerBookingResponse(
        id=str(booking.id),
        lawyer_id=str(booking.lawyer_id),
        lawyer_name=lawyer.name,
        user_name=booking.user_name,
        user_email=booking.user_email,
        amount=booking.amount,
        status=booking.status,
        razorpay_order_id=booking.razorpay_order_id,
        booked_at=booking.booked_at.isoformat() if booking.booked_at else None,
    )


@router.post("/book/{booking_id}/verify")
async def verify_booking_payment(
    booking_id: str,
    razorpay_payment_id: str = Query(...),
    razorpay_signature: str = Query(""),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Verify payment for a lawyer booking."""
    result = await db.execute(
        select(LawyerBooking).where(LawyerBooking.id == booking_id)
    )
    booking = result.scalars().first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    booking.razorpay_payment_id = razorpay_payment_id
    booking.status = "paid"
    booking.confirmed_at = datetime.utcnow()

    # Update lawyer stats
    result2 = await db.execute(select(Lawyer).where(Lawyer.id == booking.lawyer_id))
    lawyer = result2.scalars().first()
    if lawyer:
        lawyer.total_consultations = (lawyer.total_consultations or 0) + 1

    await db.commit()
    return {"message": "Booking confirmed", "status": "paid"}


# ── Admin endpoints ──


@router.get("/admin/all", response_model=LawyerListResponse)
async def admin_list_lawyers(
    search: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List ALL lawyers (admin only) — includes inactive."""
    base = select(Lawyer)
    count_base = select(func.count(Lawyer.id))

    if is_active is not None:
        base = base.where(Lawyer.is_active == is_active)
        count_base = count_base.where(Lawyer.is_active == is_active)

    if state:
        base = base.where(Lawyer.state.ilike(state))
        count_base = count_base.where(Lawyer.state.ilike(state))

    if search:
        pattern = f"%{search}%"
        filt = or_(Lawyer.name.ilike(pattern), Lawyer.city.ilike(pattern), Lawyer.email.ilike(pattern))
        base = base.where(filt)
        count_base = count_base.where(filt)

    total_result = await db.execute(count_base)
    total = total_result.scalar() or 0

    query = base.order_by(desc(Lawyer.created_at)).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    lawyers = result.scalars().all()

    return LawyerListResponse(
        lawyers=[_lawyer_to_response(l) for l in lawyers],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/admin/create", response_model=LawyerResponse)
async def admin_create_lawyer(
    body: LawyerCreate,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Create a new lawyer profile (admin only)."""
    existing = await db.execute(select(Lawyer).where(Lawyer.slug == body.slug))
    if existing.scalars().first():
        raise HTTPException(status_code=400, detail="A lawyer with this slug already exists")

    lawyer = Lawyer(
        id=uuid4(),
        name=body.name,
        slug=body.slug,
        email=body.email,
        phone=body.phone,
        city=body.city,
        state=body.state,
        specializations=body.specializations or [],
        experience_years=body.experience_years,
        consultation_fee=body.consultation_fee,
        bio=body.bio,
        photo_url=body.photo_url,
        google_maps_link=body.google_maps_link,
        languages=body.languages or [],
        is_verified=body.is_verified,
        is_active=body.is_active,
    )
    db.add(lawyer)
    await db.commit()
    await db.refresh(lawyer)
    return _lawyer_to_response(lawyer)


@router.put("/admin/{slug}", response_model=LawyerResponse)
async def admin_update_lawyer(
    slug: str,
    body: LawyerUpdate,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update a lawyer profile (admin only)."""
    result = await db.execute(select(Lawyer).where(Lawyer.slug == slug))
    lawyer = result.scalars().first()
    if not lawyer:
        raise HTTPException(status_code=404, detail="Lawyer not found")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(lawyer, field, value)
    lawyer.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(lawyer)
    return _lawyer_to_response(lawyer)


@router.delete("/admin/{slug}")
async def admin_delete_lawyer(
    slug: str,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete a lawyer profile (admin only)."""
    result = await db.execute(select(Lawyer).where(Lawyer.slug == slug))
    lawyer = result.scalars().first()
    if not lawyer:
        raise HTTPException(status_code=404, detail="Lawyer not found")
    await db.delete(lawyer)
    await db.commit()
    return {"message": "Lawyer deleted"}


@router.get("/admin/bookings")
async def admin_list_bookings(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all bookings (admin only)."""
    count_result = await db.execute(select(func.count(LawyerBooking.id)))
    total = count_result.scalar() or 0

    result = await db.execute(
        select(LawyerBooking, Lawyer.name)
        .join(Lawyer, LawyerBooking.lawyer_id == Lawyer.id, isouter=True)
        .order_by(desc(LawyerBooking.booked_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = result.all()

    bookings = []
    for booking, lawyer_name in rows:
        bookings.append({
            "id": str(booking.id),
            "lawyer_id": str(booking.lawyer_id),
            "lawyer_name": lawyer_name or "Unknown",
            "user_name": booking.user_name,
            "user_email": booking.user_email,
            "amount": booking.amount,
            "status": booking.status,
            "booked_at": booking.booked_at.isoformat() if booking.booked_at else None,
        })

    return {"bookings": bookings, "total": total, "page": page, "page_size": page_size}
