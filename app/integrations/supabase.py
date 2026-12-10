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
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password.",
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


supabase_auth = SupabaseAuth()
