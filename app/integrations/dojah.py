import httpx

from fastapi import HTTPException

from app.core.config import settings


class DojahClient:
    def __init__(self):
        self.base_url = settings.DOJAH_BASE_URL.rstrip("/")

    def headers(self):
        return {
            "AppId": settings.DOJAH_APP_ID,
            "Authorization": settings.DOJAH_SECRET_KEY,
            "Content-Type": "application/json",
        }

    async def verify_nin(self, nin: str):
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self.base_url}/api/v1/kyc/nin",
                headers=self.headers(),
                params={"nin": nin},
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=502,
                detail="Identity verification provider rejected the request."
            )

        return response.json()

    async def verify_bvn(self, bvn: str):
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self.base_url}/api/v1/kyc/bvn",
                headers=self.headers(),
                params={"bvn": bvn},
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=502,
                detail="Identity verification provider rejected the request."
            )

        return response.json()


dojah = DojahClient()
