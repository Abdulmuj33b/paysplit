from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.integrations.supabase import supabase_auth
from app.models.user import User
from app.schemas.auth import RegisterRequest, LoginRequest

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
security = HTTPBearer(auto_error=False)


def sync_user(db: Session, auth_user: dict):
    auth_subject = str(auth_user["id"])
    email = auth_user.get("email")

    if not email:
        raise HTTPException(status_code=400, detail="User email is unavailable.")

    user = db.query(User).filter(
        User.auth_subject == auth_subject
    ).first()

    if not user:
        user = User(
            auth_subject=auth_subject,
            email=email,
            is_active=True
        )
        db.add(user)
    else:
        user.email = email

    db.commit()
    db.refresh(user)
    return user


@router.post("/register")
async def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db)
):
    result = await supabase_auth.register(
        payload.email,
        payload.password
    )

    auth_user = result.get("user") or result

    if auth_user.get("id") and auth_user.get("email"):
        sync_user(db, auth_user)

    return {
        "message": "Registration submitted successfully.",
        "email_confirmation_required": not bool(
            result.get("access_token")
        ),
        "user": {
            "id": auth_user.get("id"),
            "email": auth_user.get("email")
        }
    }


@router.post("/login")
async def login(
    payload: LoginRequest,
    db: Session = Depends(get_db)
):
    result = await supabase_auth.login(
        payload.email,
        payload.password
    )

    auth_user = result.get("user")

    if auth_user:
        sync_user(db, auth_user)

    return result


@router.get("/me")
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    if not credentials:
        raise HTTPException(
            status_code=401,
            detail="Authentication required."
        )

    auth_user = await supabase_auth.get_user(
        credentials.credentials
    )

    user = sync_user(db, auth_user)

    return {
        "id": str(user.id),
        "email": user.email,
        "is_active": user.is_active
    }
