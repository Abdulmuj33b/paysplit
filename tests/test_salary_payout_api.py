from fastapi.testclient import TestClient

from app.main import app
from app.api.dependencies import get_authenticated_user
from app.database.connection import get_db
from app.models.payout import BeneficiaryPayout
from app.models.salary_cycle import SalaryCycle
from app.services.salary_execution import execute_salary_split
from test_salary_execution import prepare_salary


def test_salary_and_payout_endpoints_enforce_ownership(db):
    owner, payment, _ = prepare_salary(db, with_beneficiary=True)
    cycle_result = execute_salary_split(db, owner.id, payment.id)

    cycle = db.get(SalaryCycle, cycle_result["cycle_id"])
    payout = db.query(BeneficiaryPayout).filter_by(
        salary_cycle_id=cycle.id
    ).one()

    other_user, _, _ = prepare_salary(db)

    def override_db():
        yield db

    current_user = {"user": owner}

    def override_auth():
        return current_user["user"]

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_authenticated_user] = override_auth

    try:
        with TestClient(app) as client:
            # Owner can access their own records.
            assert client.get(
                f"/api/v1/salary-cycles/{cycle.id}"
            ).status_code == 200

            own_payout = client.get(
                f"/api/v1/payouts/{payout.id}"
            )
            assert own_payout.status_code == 200
            assert own_payout.json()["account_number_last4"] == "0000"
            assert "account_number" not in own_payout.json()

            # Owner sees only their own records.
            assert len(
                client.get("/api/v1/salary-cycles/").json()
            ) == 1
            assert len(
                client.get("/api/v1/payouts/").json()
            ) == 1

            # Another user cannot access or act on these records.
            current_user["user"] = other_user

            assert client.get(
                f"/api/v1/salary-cycles/{cycle.id}"
            ).status_code == 404

            assert client.get(
                f"/api/v1/payouts/{payout.id}"
            ).status_code == 404

            assert client.post(
                f"/api/v1/payouts/{payout.id}/submit"
            ).status_code == 404

            assert client.post(
                f"/api/v1/payouts/{payout.id}/reconcile"
            ).status_code == 404

            assert client.get(
                "/api/v1/payouts/"
            ).json() == []

    finally:
        app.dependency_overrides.clear()


def test_provider_timeout_prevents_duplicate_submission(db, monkeypatch):
    import asyncio

    import pytest
    from sqlalchemy import select

    from app.models.payout import BeneficiaryPayout
    from app.services.payout_execution import submit_payout
    from app.services.salary_execution import execute_salary_split
    from app.integrations.flutterwave import flutterwave
    from test_salary_execution import prepare_salary

    user, payment, _ = prepare_salary(db, with_beneficiary=True)
    execute_salary_split(db, user.id, payment.id)

    payout = db.scalar(select(BeneficiaryPayout))
    calls = {"count": 0}

    async def fake_transfer(**kwargs):
        calls["count"] += 1
        raise TimeoutError("Simulated provider timeout")

    monkeypatch.setattr(flutterwave, "create_transfer", fake_transfer)

    with pytest.raises(TimeoutError):
        asyncio.run(submit_payout(db, payout.id))

    db.refresh(payout)
    assert payout.status == "processing"

    with pytest.raises(ValueError, match="cannot be submitted"):
        asyncio.run(submit_payout(db, payout.id))

    assert calls["count"] == 1
