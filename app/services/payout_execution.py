from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.payout import BeneficiaryPayout
from app.models.salary_cycle import SalaryCycle
from app.models.kyc import KYCProfile
from app.models.financial import LedgerAccount
from app.services.ledger import post_ledger_transaction
from app.integrations.flutterwave import flutterwave


def _provider_data(response):
    if not isinstance(response, dict):
        raise ValueError("Invalid Flutterwave response.")

    data = response.get("data")
    if not isinstance(data, dict):
        raise ValueError("Flutterwave response has no transfer data.")

    return data


async def submit_payout(
    db: Session,
    payout_id,
) -> dict:
    """
    Submit one pending beneficiary payout.

    The payout is committed as processing before the external request.
    An uncertain request must be reconciled, never blindly resubmitted.
    """

    payout = db.scalar(
        select(BeneficiaryPayout)
        .where(BeneficiaryPayout.id == payout_id)
        .with_for_update()
    )

    if not payout:
        raise ValueError("Payout not found.")

    if payout.status != "pending":
        raise ValueError(
            f"Payout cannot be submitted from status: {payout.status}"
        )

    cycle = db.get(SalaryCycle, payout.salary_cycle_id)

    if not cycle:
        raise ValueError("Salary cycle not found.")

    kyc = db.scalar(
        select(KYCProfile).where(
            KYCProfile.user_id == cycle.user_id
        )
    )

    if not kyc or kyc.verification_status != "verified":
        raise ValueError("Verified KYC is required for disbursement.")

    if payout.provider != "flutterwave":
        raise ValueError("Unsupported payout provider.")

    payout.status = "processing"
    db.commit()

    try:
        response = await flutterwave.create_transfer(
            amount_kobo=payout.amount_kobo,
            account_bank=payout.bank_code,
            account_number=payout.account_number,
            reference=payout.reference,
            narration=f"PaySplit salary allocation {payout.reference}",
        )

        data = _provider_data(response)

        transfer_id = data.get("id")
        if transfer_id is None:
            raise ValueError(
                "Flutterwave response did not contain a transfer ID. "
                "Payout requires reconciliation."
            )

        payout = db.scalar(
            select(BeneficiaryPayout)
            .where(BeneficiaryPayout.id == payout_id)
            .with_for_update()
        )

        payout.provider_transaction_id = str(transfer_id)
        payout.provider_response = response
        db.commit()

        return {
            "payout_id": str(payout.id),
            "reference": payout.reference,
            "status": payout.status,
            "provider_transaction_id": payout.provider_transaction_id,
            "message": "Transfer submitted. Awaiting provider verification.",
        }

    except Exception:
        db.rollback()
        raise


async def reconcile_payout(
    db: Session,
    payout_id,
) -> dict:
    """Verify a submitted transfer and settle its ledger obligation."""

    payout = db.scalar(
        select(BeneficiaryPayout)
        .where(BeneficiaryPayout.id == payout_id)
        .with_for_update()
    )

    if not payout:
        raise ValueError("Payout not found.")

    if payout.status == "successful":
        return {
            "payout_id": str(payout.id),
            "status": "successful",
            "already_reconciled": True,
        }

    if payout.status != "processing":
        raise ValueError(
            f"Payout cannot be reconciled from status: {payout.status}"
        )

    if not payout.provider_transaction_id:
        lookup = await flutterwave.find_transfer_by_reference(
            payout.reference
        )

        if not isinstance(lookup, dict) or lookup.get("status") != "success":
            raise ValueError("Flutterwave reference lookup was unsuccessful.")

        transfers = lookup.get("data")
        if not isinstance(transfers, list):
            raise ValueError("Unexpected Flutterwave transfer-list response.")

        matches = [
            item for item in transfers
            if isinstance(item, dict)
            and item.get("reference") == payout.reference
        ]

        if not matches:
            return {
                "payout_id": str(payout.id),
                "status": "processing",
                "reconciliation": "transfer_not_found_yet",
                "message": "No matching transfer found. Do not resubmit.",
            }

        if len(matches) != 1:
            raise ValueError(
                "Multiple transfers match this payout reference. "
                "Manual reconciliation required."
            )

        recovered = matches[0]

        expected = {
            "amount": payout.amount_kobo // 100,
            "currency": "NGN",
            "account_number": payout.account_number,
            "bank_code": payout.bank_code,
        }

        for field, expected_value in expected.items():
            if str(recovered.get(field)) != str(expected_value):
                raise ValueError(
                    f"Recovered transfer {field} does not match payout."
                )

        transfer_id = recovered.get("id")
        if transfer_id is None or not str(transfer_id).isdigit():
            raise ValueError("Recovered transfer has an invalid ID.")

        payout.provider_transaction_id = str(transfer_id)
        payout.provider_response = lookup
        db.commit()

    transfer_id = payout.provider_transaction_id
    db.commit()

    response = await flutterwave.verify_transfer(transfer_id)
    data = _provider_data(response)

    provider_status = str(data.get("status", "")).upper()

    if provider_status not in {"SUCCESSFUL", "FAILED"}:
        payout.provider_response = response
        db.commit()

        return {
            "payout_id": str(payout.id),
            "status": "processing",
            "provider_status": provider_status or "UNKNOWN",
        }

    # Validate the individual provider response before trusting
    # either terminal status or changing the ledger.
    expected_fields = {
        "reference": payout.reference,
        "currency": "NGN",
        "account_number": payout.account_number,
        "bank_code": payout.bank_code,
        "id": payout.provider_transaction_id,
    }

    for field, expected_value in expected_fields.items():
        actual_value = data.get(field)

        if str(actual_value) != str(expected_value):
            raise ValueError(
                f"Verified transfer {field} does not match payout."
            )

    from decimal import Decimal, InvalidOperation

    try:
        verified_amount = Decimal(str(data.get("amount")))
        expected_amount = Decimal(payout.amount_kobo // 100)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Verified transfer has an invalid amount.")

    if verified_amount != expected_amount:
        raise ValueError("Verified transfer amount does not match payout.")

    payout = db.scalar(
        select(BeneficiaryPayout)
        .where(BeneficiaryPayout.id == payout_id)
        .with_for_update()
    )

    payout.provider_response = response

    if provider_status == "FAILED":
        payout.status = "failed"
        db.commit()

        return {
            "payout_id": str(payout.id),
            "status": "failed",
        }

    payable = db.scalar(
        select(LedgerAccount).where(
            LedgerAccount.account_code
            == "BENEFICIARY_PAYOUT_PAYABLE_NGN"
        )
    )

    collection_clearing = db.scalar(
        select(LedgerAccount).where(
            LedgerAccount.account_code
            == "FLW_COLLECTION_CLEARING_NGN"
        )
    )

    if not payable or not collection_clearing:
        raise ValueError("Required payout ledger accounts are missing.")

    transaction, created = post_ledger_transaction(
        db,
        reference=f"PAYOUT-SETTLEMENT:{payout.id}",
        description=f"Confirmed beneficiary payout {payout.reference}",
        entries=[
            {
                "account_id": payable.id,
                "debit_kobo": payout.amount_kobo,
                "credit_kobo": 0,
            },
            {
                "account_id": collection_clearing.id,
                "debit_kobo": 0,
                "credit_kobo": payout.amount_kobo,
            },
        ],
    )

    if not created:
        raise ValueError(
            "Settlement reference already exists. "
            "Manual reconciliation required."
        )

    payout.status = "successful"
    db.commit()

    return {
        "payout_id": str(payout.id),
        "status": "successful",
        "ledger_reference": transaction.reference,
        "already_reconciled": False,
    }
