from typing import Any

import httpx
from fastapi import HTTPException

from app.core.config import settings
from app.integrations.payment_provider import PaymentProvider


class FlutterwaveProvider(PaymentProvider):
    def __init__(self):
        self.base_url = settings.FLW_BASE_URL.rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {settings.FLW_SECRET_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def _request(self, method: str, path: str, **kwargs):
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.request(
                    method,
                    f"{self.base_url}{path}",
                    headers=self.headers,
                    **kwargs,
                )
                response.raise_for_status()
                result = response.json()

        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=502,
                detail="Payment provider rejected the request.",
            ) from exc

        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=503,
                detail="Payment provider is temporarily unavailable.",
            ) from exc

        if not isinstance(result, dict) or result.get("status") != "success":
            raise HTTPException(
                status_code=502,
                detail="Payment provider returned an unsuccessful response.",
            )

        return result

    async def initialize_collection(
        self,
        amount_kobo: int,
        email: str,
        reference: str,
        currency: str = "NGN",
    ) -> dict[str, Any]:

        if amount_kobo <= 0:
            raise HTTPException(422, "Amount must be positive.")

        if amount_kobo % 100 != 0:
            raise HTTPException(
                422,
                "Flutterwave NGN bank-transfer charges require whole-naira amounts.",
            )

        if currency != "NGN":
            raise HTTPException(422, "Only NGN collection is supported.")

        payload = {
            "tx_ref": reference,
            "amount": amount_kobo // 100,
            "currency": currency,
            "email": email,
            "fullname": email.split("@")[0],
            "is_permanent": False,
        }

        return await self._request(
            "POST",
            "/charges?type=bank_transfer",
            json=payload,
        )

    async def verify_payment(self, transaction_id: str) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/transactions/{transaction_id}/verify",
        )

    async def verify_by_reference(self, reference: str) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/transactions/verify_by_reference",
            params={"tx_ref": reference},
        )

    async def create_transfer(
        self,
        amount_kobo: int,
        account_bank: str,
        account_number: str,
        reference: str,
        narration: str,
    ) -> dict[str, Any]:

        if amount_kobo <= 0 or amount_kobo % 100 != 0:
            raise HTTPException(
                422,
                "Transfer amount must be a positive whole-naira amount.",
            )

        payload = {
            "account_bank": account_bank,
            "account_number": account_number,
            "amount": amount_kobo // 100,
            "currency": "NGN",
            "reference": reference,
            "narration": narration,
            "debit_currency": "NGN",
        }

        return await self._request(
            "POST",
            "/transfers",
            json=payload,
        )


    async def verify_transfer(self, transfer_id: str) -> dict[str, Any]:
        if not transfer_id or not transfer_id.isdigit():
            raise HTTPException(422, "Invalid Flutterwave transfer ID.")

        return await self._request(
            "GET",
            f"/transfers/{transfer_id}",
        )

    async def find_transfer_by_reference(
        self,
        reference: str,
    ) -> dict[str, Any]:
        if not reference:
            raise HTTPException(422, "Transfer reference is required.")

        return await self._request(
            "GET",
            "/transfers",
            params={"reference": reference},
        )


flutterwave = FlutterwaveProvider()
