from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.integrations.supabase import supabase_auth
from app.models.user import User
from app.services.ledger import ensure_user_wallet
from app.schemas.auth import (
    RegisterRequest,
    LoginRequest,
    RefreshRequest,
    PasswordResetRequest,
    PasswordUpdateRequest,
)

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

    db.flush()

    ensure_user_wallet(
        db,
        user_id=user.id,
        currency="NGN",
    )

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

@router.post("/refresh")
async def refresh_session(
    payload: RefreshRequest,
    db: Session = Depends(get_db)
):
    result = await supabase_auth.refresh(payload.refresh_token)

    auth_user = result.get("user")

    if auth_user:
        sync_user(db, auth_user)

    return {
        "access_token": result.get("access_token"),
        "refresh_token": result.get("refresh_token"),
        "token_type": result.get("token_type"),
        "expires_in": result.get("expires_in"),
        "user": {
            "id": auth_user.get("id"),
            "email": auth_user.get("email")
        } if auth_user else None
    }

@router.post("/password-reset")
async def password_reset(payload: PasswordResetRequest):
    await supabase_auth.request_password_reset(payload.email)

    return {
        "message": (
            "If an account exists for this email, "
            "password reset instructions will be sent."
        )
    }

@router.post("/password-reset/confirm")
async def confirm_password_reset(payload: PasswordUpdateRequest):
    await supabase_auth.update_password(
        payload.access_token,
        payload.new_password
    )

    return {
        "message": "Password updated successfully. You can now sign in."
    }


@router.get("/reset-password/callback", response_class=HTMLResponse)
async def password_reset_callback():
    return HTMLResponse("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>PaySplit | Reset Password</title>
    <style>
        body { font-family: Arial, sans-serif; background: #f4f7f5;
               display: grid; place-items: center; min-height: 100vh; margin: 0; }
        main { background: white; padding: 32px; border-radius: 12px;
               width: min(360px, 85%); box-shadow: 0 4px 20px #0001; }
        h2 { color: #146c43; }
        input, button { box-sizing: border-box; width: 100%; padding: 12px;
                        margin-top: 12px; border-radius: 6px; }
        input { border: 1px solid #ccc; }
        button { border: 0; background: #146c43; color: white; cursor: pointer; }
        #message { margin-top: 16px; overflow-wrap: anywhere; }
    </style>
</head>
<body>
<main>
    <h2>Reset your PaySplit password</h2>
    <p>Enter your new password below.</p>
    <form id="reset-form">
        <input id="password" type="password" minlength="8"
               autocomplete="new-password" placeholder="New password" required>
        <input id="confirm" type="password" minlength="8"
               autocomplete="new-password" placeholder="Confirm new password" required>
        <button type="submit">Update password</button>
    </form>
    <p id="message" role="status"></p>
</main>
<script>
    const params = new URLSearchParams(window.location.hash.substring(1));
    const accessToken = params.get("access_token");
    const recoveryType = params.get("type");
    const message = document.getElementById("message");
    const form = document.getElementById("reset-form");

    if (params.get("error")) {
        message.textContent = "This recovery link is invalid or expired. Request a new one.";
        form.hidden = true;
    } else if (!accessToken || recoveryType !== "recovery") {
        message.textContent = "Recovery session missing or invalid. Request a new reset link.";
        form.hidden = true;
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const password = document.getElementById("password").value;
        const confirm = document.getElementById("confirm").value;

        if (password !== confirm) {
            message.textContent = "The passwords do not match.";
            return;
        }

        message.textContent = "Updating password...";

        try {
            const response = await fetch("/api/v1/auth/password-reset/confirm", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    access_token: accessToken,
                    new_password: password
                })
            });

            const result = await response.json();

            if (!response.ok) {
                throw new Error(result.detail || "Password update failed.");
            }

            form.hidden = true;
            message.textContent = "Password updated. You can now sign in.";
            history.replaceState(null, "", window.location.pathname);
        } catch (error) {
            message.textContent = error.message;
        }
    });
</script>
</body>
</html>
    """)
