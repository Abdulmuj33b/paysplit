import httpx

from fastapi import HTTPException

from app.core.config import settings


class SupabaseAuth:
    def __init__(self):
        self.base_url = settings.SUPABASE_URL.rstrip("/")
        self.api_key = settings.SUPABASE_ANON_KEY

    def headers(self, access_token: str | None = None):
        headers = {
            "apikey": self.api_key,
            "Content-Type": "application/json",
        }

        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"

        return headers

    async def register(self, email: str, password: str):
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"{self.base_url}/auth/v1/signup",
                headers=self.headers(),
                json={
                    "email": email,
                    "password": password,
                },
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=400,
                detail="Registration failed. Check your details and try again.",
            )

        return response.json()

    async def login(self, email: str, password: str):
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"{self.base_url}/auth/v1/token?grant_type=password",
                headers=self.headers(),
                json={
                    "email": email,
                    "password": password,
                },
            )

        if response.status_code >= 400:
            try:
                error_data = response.json()
            except ValueError:
                error_data = {}

            provider_message = (
                error_data.get("msg")
                or error_data.get("message")
                or error_data.get("error_description")
                or error_data.get("error")
                or "Unknown provider error"
            )

            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Supabase rejected the login.",
                    "provider_status": response.status_code,
                    "provider_message": provider_message,
                },
            )

        return response.json()

    async def refresh(self, refresh_token: str):
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"{self.base_url}/auth/v1/token?grant_type=refresh_token",
                headers=self.headers(),
                json={"refresh_token": refresh_token},
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired refresh token.",
            )

        return response.json()

    async def get_user(self, access_token: str):
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                f"{self.base_url}/auth/v1/user",
                headers=self.headers(access_token),
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired access token.",
            )

        return response.json()

    async def request_password_reset(self, email: str):
        redirect_url = settings.RESET_REDIRECT_URL

        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"{self.base_url}/auth/v1/recover",
                params={"redirect_to": redirect_url},
                headers=self.headers(),
                json={"email": email},
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=400,
                detail="Unable to process password reset request.",
            )

        return response.json() if response.content else {}

    async def update_password(
        self,
        access_token: str,
        new_password: str,
    ):
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.put(
                f"{self.base_url}/auth/v1/user",
                headers=self.headers(access_token),
                json={"password": new_password},
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=400,
                detail="Password update failed. The recovery session may be invalid or expired.",
            )

        return response.json()

supabase_auth = SupabaseAuth()
