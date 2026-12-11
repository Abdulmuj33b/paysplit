from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.integrations.supabase import supabase_auth
from app.api.auth import sync_user

security = HTTPBearer(auto_error=False)


async def get_authenticated_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    if not credentials:
        raise HTTPException(
            status_code=401,
            detail="Authentication required."
        )

    auth_user = await supabase_auth.get_user(credentials.credentials)
    return sync_user(db, auth_user)
