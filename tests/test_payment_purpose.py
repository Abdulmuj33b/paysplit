import pytest
from pydantic import ValidationError
from app.schemas.payment import CollectionRequest

def test_default_purpose_is_salary():
    payload = CollectionRequest(
        amount_kobo=100000,
        idempotency_key="test-key-12345678",
    )
    assert payload.purpose == "salary"

def test_wallet_funding_purpose_is_accepted():
    payload = CollectionRequest(
        amount_kobo=100000,
        idempotency_key="test-key-12345678",
        purpose="wallet_funding",
    )
    assert payload.purpose == "wallet_funding"

def test_invalid_purpose_is_rejected():
    with pytest.raises(ValidationError):
        CollectionRequest(
            amount_kobo=100000,
            idempotency_key="test-key-12345678",
            purpose="shopping",
        )
