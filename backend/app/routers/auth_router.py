"""
RTI Mitra — Authentication API Router
Handles Google Sign-In, token refresh, user profile, and logout.
"""

import logging
import traceback
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends, Header, BackgroundTasks
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.services.auth_service import (
    verify_google_token,
    get_or_create_user,
    create_access_token,
    verify_access_token,
    get_current_user_from_token,
    create_email_otp,
    verify_email_otp,
    get_or_create_email_user,
)
from app.services.welcome_email_service import send_otp_email, send_welcome_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])
security = HTTPBearer(auto_error=False)


# ── Schemas ──

class GoogleLoginRequest(BaseModel):
    credential: str  # Google ID token from frontend


class PasswordLoginRequest(BaseModel):
    username: str
    password: str


class SendOtpRequest(BaseModel):
    email: str
    full_name: Optional[str] = None
    purpose: str = "login"  # "login" or "signup"


class VerifyOtpRequest(BaseModel):
    email: str
    otp_code: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict


class UserProfile(BaseModel):
    id: str
    full_name: str
    email: Optional[str]
    phone: Optional[str]
    picture_url: Optional[str]
    state: Optional[str]
    district: Optional[str]
    auth_provider: str
    created_at: str
    credit_balance: float = 0.0
    drafts_generated: int = 0
    has_signature: bool = False


# ── Dependencies ──

async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
):
    """
    FastAPI dependency — extracts and verifies the JWT from the Authorization header.
    Returns the User object or raises 401.
    """
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")

    user = await get_current_user_from_token(credentials.credentials, db)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return user


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
):
    """
    FastAPI dependency — returns User if authenticated, None otherwise.
    Does NOT raise 401 — useful for endpoints that work with or without auth.
    """
    if not credentials:
        return None
    return await get_current_user_from_token(credentials.credentials, db)


# ── Endpoints ──

@router.post("/google", response_model=AuthResponse)
async def google_login(
    request: GoogleLoginRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Authenticate with Google Sign-In.

    Flow:
    1. Frontend sends Google ID token (credential)
    2. Backend verifies token with Google servers
    3. Creates or updates user in DB
    4. Issues our own JWT access token

    The returned JWT should be stored in localStorage/cookie by the frontend
    and sent as `Authorization: Bearer <token>` on subsequent requests.
    """
    try:
        # Step 1: Verify Google token
        google_user = await verify_google_token(request.credential)
        logger.info(f"Google auth: {google_user.email} ({google_user.full_name})")

        # Step 2: Create or update user in DB
        user, is_new = await get_or_create_user(db, google_user)
        await db.commit()

        # Step 2b: Send welcome email for new users
        if is_new:
            background_tasks.add_task(send_welcome_email, user.email, user.full_name)

        # Step 3: Issue our JWT
        access_token = create_access_token(user)

        return AuthResponse(
            access_token=access_token,
            user={
                "id": str(user.id),
                "full_name": user.full_name,
                "email": user.email,
                "picture_url": user.picture_url,
                "auth_provider": user.auth_provider or "google",
                "is_admin": bool(getattr(user, "is_admin", False)),
            },
        )

    except ValueError as e:
        logger.warning(f"Google auth failed: {e}")
        raise HTTPException(status_code=401, detail=str(e))
    except Exception as e:
        logger.error(f"Google auth error: {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail="Authentication failed. Please try again.")


# ── Temporary password login for Razorpay inspection ──
TEMP_TEST_CREDENTIALS = {
    "testuser": "P@$$73min",
    "admin": "P@$$73min",
}


@router.post("/password-login", response_model=AuthResponse)
async def password_login(
    request: PasswordLoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Temporary password-based login for Razorpay inspection.
    Accepts hardcoded test credentials and returns a JWT.
    """
    from app.services.auth_service import get_or_create_test_user

    if request.username not in TEMP_TEST_CREDENTIALS:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    if request.password != TEMP_TEST_CREDENTIALS[request.username]:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    user = await get_or_create_test_user(db, request.username)
    await db.commit()

    access_token = create_access_token(user)

    return AuthResponse(
        access_token=access_token,
        user={
            "id": str(user.id),
            "full_name": user.full_name,
            "email": user.email,
            "picture_url": user.picture_url,
            "auth_provider": user.auth_provider or "local",
            "is_admin": bool(getattr(user, "is_admin", False)),
        },
    )


# ── Email OTP Authentication ──


@router.post("/send-otp")
async def send_otp(
    request: SendOtpRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Send a 6-digit OTP to the user's email for login or signup.

    - For signup: requires `full_name`
    - For login: email only
    - Rate limited: cannot request new OTP if an unexpired one exists (within last 60s)
    """
    email = request.email.lower().strip()

    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address")

    # Rate limit: check if there's a very recent OTP (within 60 seconds)
    from app.models.rti_models import EmailOTP
    from sqlalchemy import select as sa_select

    recent = await db.execute(
        sa_select(EmailOTP)
        .where(
            EmailOTP.email == email,
            EmailOTP.is_used == False,
            EmailOTP.created_at > datetime.utcnow() - timedelta(seconds=60),
        )
        .order_by(EmailOTP.created_at.desc())
    )
    if recent.scalar_one_or_none():
        raise HTTPException(
            status_code=429,
            detail="Please wait 60 seconds before requesting a new OTP",
        )

    # For signup, require name
    if request.purpose == "signup" and not request.full_name:
        raise HTTPException(status_code=400, detail="Full name is required for signup")

    # Create OTP
    otp = await create_email_otp(
        db,
        email=email,
        purpose=request.purpose,
        full_name=request.full_name,
    )
    await db.commit()

    # Send OTP email in background
    background_tasks.add_task(send_otp_email, email, otp.otp_code, request.purpose)

    return {"message": "OTP sent successfully", "email": email}


@router.post("/verify-otp", response_model=AuthResponse)
async def verify_otp_endpoint(
    request: VerifyOtpRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Verify an OTP and authenticate the user.

    - If email user exists: login
    - If email user is new: create account and send welcome email
    - Returns JWT token + user data (same format as Google auth)
    """
    email = request.email.lower().strip()

    otp = await verify_email_otp(db, email, request.otp_code)
    if not otp:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired OTP. Please try again.",
        )

    # Get or create user
    user, is_new = await get_or_create_email_user(
        db,
        email=email,
        full_name=otp.full_name,
    )
    await db.commit()

    # Welcome email for new users
    if is_new:
        background_tasks.add_task(send_welcome_email, user.email, user.full_name)

    # Issue JWT
    access_token = create_access_token(user)

    return AuthResponse(
        access_token=access_token,
        user={
            "id": str(user.id),
            "full_name": user.full_name,
            "email": user.email,
            "picture_url": user.picture_url,
            "auth_provider": user.auth_provider or "email",
            "is_admin": bool(getattr(user, "is_admin", False)),
        },
    )


@router.get("/me", response_model=UserProfile)
async def get_profile(user=Depends(get_current_user)):
    """
    Get the current authenticated user's profile.
    Requires `Authorization: Bearer <token>` header.
    """
    return UserProfile(
        id=str(user.id),
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        picture_url=user.picture_url,
        state=user.state,
        district=user.district,
        auth_provider=user.auth_provider or "local",
        created_at=user.created_at.isoformat() if user.created_at else "",
        credit_balance=float(user.credit_balance or 0),
        drafts_generated=int(user.drafts_generated or 0),
        has_signature=bool(user.signature_data),
    )


@router.post("/verify")
async def verify_token(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """
    Verify if a JWT token is still valid.
    Returns the decoded payload if valid, 401 if expired/invalid.
    """
    try:
        payload = verify_access_token(credentials.credentials)
        return {
            "valid": True,
            "user_id": payload.get("sub"),
            "email": payload.get("email"),
            "name": payload.get("name"),
            "picture": payload.get("picture"),
            "expires_at": payload.get("exp"),
        }
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.post("/logout")
async def logout():
    """
    Logout endpoint — frontend should clear the stored token.
    Since JWTs are stateless, we don't invalidate server-side in the MVP.
    In production, maintain a token blacklist in Redis.
    """
    return {"message": "Logged out successfully. Please clear the token on the client."}


# ── Signature Management ──

class SignatureRequest(BaseModel):
    signature_data: str  # base64 PNG data URI, e.g. "data:image/png;base64,..."


@router.post("/signature")
async def save_signature(
    request: SignatureRequest,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save user's signature (base64 PNG data URI) to their profile."""
    from app.models.rti_models import User
    from sqlalchemy import select as sa_select

    # Validate it's a data URI
    if not request.signature_data.startswith("data:image/"):
        raise HTTPException(status_code=400, detail="Invalid signature format. Must be a data:image/* URI.")

    # Size check (~500KB max for a signature image)
    if len(request.signature_data) > 500_000:
        raise HTTPException(status_code=400, detail="Signature image too large. Maximum 500KB.")

    result = await db.execute(sa_select(User).where(User.id == user.id))
    db_user = result.scalar_one()
    db_user.signature_data = request.signature_data
    await db.commit()

    return {"message": "Signature saved successfully", "has_signature": True}


@router.get("/signature")
async def get_signature(user=Depends(get_current_user)):
    """Retrieve user's saved signature."""
    return {
        "has_signature": bool(user.signature_data),
        "signature_data": user.signature_data,
    }


@router.delete("/signature")
async def delete_signature(
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete user's saved signature."""
    from app.models.rti_models import User
    from sqlalchemy import select as sa_select

    result = await db.execute(sa_select(User).where(User.id == user.id))
    db_user = result.scalar_one()
    db_user.signature_data = None
    await db.commit()

    return {"message": "Signature deleted", "has_signature": False}
