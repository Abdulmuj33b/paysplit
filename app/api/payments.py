import hmac
import uuid
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_authenticated_user
from app.core.config import settings
from app.database.connection import get_db
from app.integrations.flutterwave import flutterwave
from app.models.payment import PaymentTransaction
from app.models.financial import LedgerAccount
from app.services.ledger import ensure_system_accounts, ensure_user_wallet, post_ledger_transaction
from app.models.user import User
from app.schemas.payment import CollectionRequest

router = APIRouter(prefix="/api/v1/payments", tags=["Payments"])


def collection_result(payment: PaymentTransaction):
    return {
        "reference": payment.reference,
        "amount_kobo": payment.amount_kobo,
        "currency": payment.currency,
        "status": payment.status,
        "provider": payment.provider,
        "purpose": payment.purpose,
        "transfer_instructions": payment.provider_response,
    }


@router.post("/collection", status_code=201)
async def initialize_collection(
    payload: CollectionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    if not user.is_active:
        raise HTTPException(403, "Account is inactive.")

    if payload.amount_kobo % 100 != 0:
        raise HTTPException(422, "Use a whole-naira amount.")

    existing = db.query(PaymentTransaction).filter_by(
        user_id=user.id,
        idempotency_key=payload.idempotency_key,
    ).first()

    if existing:
        if existing.amount_kobo != payload.amount_kobo or existing.purpose != payload.purpose:
            raise HTTPException(409, "Idempotency key reused with a different amount or purpose.")

        if existing.provider_response is not None:
            return collection_result(existing)

        raise HTTPException(
            409,
            detail={
                "message": "Payment request is awaiting reconciliation.",
                "reference": existing.reference,
                "status": existing.status,
            },
        )

    payment = PaymentTransaction(
        user_id=user.id,
        provider=settings.PAYMENT_PROVIDER,
        reference=f"PS-{uuid.uuid4().hex}",
        idempotency_key=payload.idempotency_key,
        amount_kobo=payload.amount_kobo,
        purpose=payload.purpose,
        currency="NGN",
        status="pending",
    )

    db.add(payment)

    try:
        db.commit()
        db.refresh(payment)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate payment request.")

    try:
        response = await flutterwave.initialize_collection(
            amount_kobo=payload.amount_kobo,
            email=user.email,
            reference=payment.reference,
            currency="NGN",
        )
    except HTTPException as exc:
        # Preserve the reference. A timeout does not prove that
        # Flutterwave failed to create the collection.
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Collection outcome is uncertain. Reconciliation is required.",
                "reference": payment.reference,
            },
        ) from exc

    authorization = (
        response.get("meta", {}).get("authorization", {})
        if isinstance(response.get("meta"), dict)
        else {}
    )

    required_fields = (
        "transfer_reference",
        "transfer_account",
        "transfer_bank",
        "transfer_amount",
    )

    if not isinstance(authorization, dict) or not all(
        authorization.get(field) for field in required_fields
    ):
        raise HTTPException(
            502,
            detail={
                "message": "Flutterwave returned incomplete transfer instructions.",
                "reference": payment.reference,
            },
        )

    payment.provider_response = {
        "transfer_reference": authorization["transfer_reference"],
        "account_number": authorization["transfer_account"],
        "bank_name": authorization["transfer_bank"],
        "transfer_amount": authorization["transfer_amount"],
        "expiration": authorization.get("account_expiration"),
        "note": authorization.get("transfer_note"),
        "mode": authorization.get("mode"),
    }

    db.commit()
    db.refresh(payment)

    return collection_result(payment)


@router.post("/collection/{reference}/verify")
async def verify_collection(
    reference: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    if not user.is_active:
        raise HTTPException(403, "Account is inactive.")

    payment = db.scalar(
        select(PaymentTransaction).where(
            PaymentTransaction.reference == reference,
            PaymentTransaction.user_id == user.id,
        )
    )

    if not payment:
        raise HTTPException(404, "Payment not found.")

    if payment.provider != "flutterwave":
        raise HTTPException(
            400,
            "This payment belongs to a different provider.",
        )

    if payment.status == "successful":
        return collection_result(payment)

    if payment.status == "failed":
        raise HTTPException(409, "This payment has already failed.")

    try:
        response = await flutterwave.verify_by_reference(reference)
    except HTTPException as exc:
        raise HTTPException(
            503,
            "Unable to verify payment with Flutterwave. Retry later.",
        ) from exc

    data = response.get("data")

    if not isinstance(data, dict):
        raise HTTPException(502, "Invalid Flutterwave verification response.")

    if data.get("tx_ref") != payment.reference:
        raise HTTPException(400, "Transaction reference mismatch.")

    if data.get("status") != "successful":
        raise HTTPException(
            409,
            detail={
                "message": "Flutterwave has not confirmed a successful payment.",
                "provider_status": data.get("status"),
            },
        )

    if data.get("currency") != payment.currency:
        raise HTTPException(400, "Payment currency mismatch.")

    try:
        received_kobo = Decimal(str(data["amount"])) * 100
    except (KeyError, InvalidOperation, TypeError, ValueError):
        raise HTTPException(502, "Invalid payment amount from provider.")

    if received_kobo != Decimal(payment.amount_kobo):
        raise HTTPException(400, "Payment amount mismatch.")

    provider_id = data.get("id")

    if provider_id is None or not str(provider_id).strip():
        raise HTTPException(502, "Flutterwave transaction ID is missing.")

    provider_transaction_id = str(provider_id)

    try:
        # Lock the payment so concurrent verification requests
        # cannot post the same payment twice.
        payment = db.scalar(
            select(PaymentTransaction)
            .where(PaymentTransaction.id == payment.id)
            .with_for_update()
        )

        if payment.status == "successful":
            db.rollback()
            return collection_result(payment)

        ensure_system_accounts(db)

        wallet = ensure_user_wallet(
            db,
            user_id=user.id,
            currency=payment.currency,
        )

        collection_account = db.scalar(
            select(LedgerAccount).where(
                LedgerAccount.account_code
                == "FLW_COLLECTION_CLEARING_NGN"
            )
        )

        if not collection_account:
            raise RuntimeError("Collection clearing account is missing.")

        ledger_transaction, created = post_ledger_transaction(
            db=db,
            reference=f"PAYIN:{payment.reference}",
            description=f"{payment.purpose.replace('_', ' ').title()} via Flutterwave: {payment.reference}",
            entries=[
                {
                    "account_id": collection_account.id,
                    "debit_kobo": payment.amount_kobo,
                    "credit_kobo": 0,
                },
                {
                    "account_id": wallet.ledger_account_id,
                    "debit_kobo": 0,
                    "credit_kobo": payment.amount_kobo,
                },
            ],
        )

        if not created:
            raise RuntimeError(
                "Ledger reference already exists. Manual reconciliation required."
            )

        payment.provider_transaction_id = provider_transaction_id
        payment.status = "successful"
        payment.provider_response = {
            **(payment.provider_response or {}),
            "verification": {
                "provider_transaction_id": provider_transaction_id,
                "status": data["status"],
                "amount": str(data["amount"]),
                "currency": data["currency"],
                "tx_ref": data["tx_ref"],
            },
        }

        db.commit()
        db.refresh(payment)

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409,
            "Payment or ledger transaction conflicts with an existing record.",
        ) from exc

    except Exception as exc:
        db.rollback()
        raise HTTPException(
            500,
            "Payment accounting failed. The payment remains available for reconciliation.",
        ) from exc

    return collection_result(payment)


@router.post("/webhook/flutterwave")
async def flutterwave_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    # Flutterwave V3 uses the verif-hash shared secret.
    secret_hash = settings.FLW_SECRET_HASH
    signature = request.headers.get("verif-hash", "")

    if not secret_hash or not signature:
        raise HTTPException(401, "Invalid webhook signature.")

    if not hmac.compare_digest(signature, secret_hash):
        raise HTTPException(401, "Invalid webhook signature.")

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid webhook payload.")

    if not isinstance(payload, dict):
        raise HTTPException(400, "Invalid webhook payload.")

    event = payload.get("event")
    data = payload.get("data")

    if event != "charge.completed" or not isinstance(data, dict):
        return {"received": True, "ignored": True}

    # Failed or pending notifications must never credit a wallet.
    # Leave the payment pending for a separate reconciliation check.
    if data.get("status") != "successful":
        return {"received": True, "ignored": True}

    reference = data.get("tx_ref")

    if not isinstance(reference, str) or not reference:
        return {"received": True, "ignored": True}

    payment = db.scalar(
        select(PaymentTransaction).where(
            PaymentTransaction.reference == reference
        )
    )

    if not payment:
        return {"received": True, "ignored": True}

    user = db.get(User, payment.user_id)

    if not user:
        raise HTTPException(500, "Payment owner could not be found.")

    # Never trust the webhook body as proof of payment.
    # Reuse the existing API verification and ledger-posting flow.
    return await verify_collection(
        reference=reference,
        db=db,
        user=user,
    )
