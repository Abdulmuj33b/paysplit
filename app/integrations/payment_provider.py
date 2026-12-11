from abc import ABC, abstractmethod
from typing import Any


class PaymentProvider(ABC):
    """Provider-independent contract for payment operations."""

    @abstractmethod
    async def initialize_collection(
        self,
        amount_kobo: int,
        email: str,
        reference: str,
        currency: str = "NGN",
    ) -> dict[str, Any]:
        pass

    @abstractmethod
    async def verify_payment(self, transaction_id: str) -> dict[str, Any]:
        pass

    @abstractmethod
    async def create_transfer(
        self,
        amount_kobo: int,
        account_bank: str,
        account_number: str,
        reference: str,
        narration: str,
    ) -> dict[str, Any]:
        pass

    @abstractmethod
    async def verify_transfer(self, transfer_id: str) -> dict[str, Any]:
        """Retrieve the authoritative status of a bank transfer."""
        pass
