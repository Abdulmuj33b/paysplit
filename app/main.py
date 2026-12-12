from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from app.api.auth import router as auth_router
from app.api.beneficiaries import router as beneficiaries_router
from app.api.split_rules import router as split_rules_router
from app.api.kyc import router as kyc_router
from app.api.payments import router as payments_router
from app.api.wallets import router as wallets_router
from app.api.wallet_transactions import router as wallet_transactions_router
from app.api.salary_cycles import router as salary_cycles_router
from app.api.payouts import router as payouts_router

from app.core.config import settings
from app.database.connection import get_db


app = FastAPI(
    title="PaySplit API",
    description="Automated salary allocation and payment management API",
    version="0.1.0"
)

app.include_router(auth_router)
app.include_router(beneficiaries_router)
app.include_router(split_rules_router)
app.include_router(kyc_router)
app.include_router(payments_router)
app.include_router(wallets_router)
app.include_router(wallet_transactions_router)
app.include_router(salary_cycles_router)
app.include_router(payouts_router)
@app.get("/")
def root():
    return {
        "message": "Welcome to PaySplit API",
        "status": "running",
        "version": "0.1.0"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "paysplit-api"
    }


@app.get("/health/database")
def database_health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
            "service": settings.APP_NAME
        }

    except SQLAlchemyError:
        return {
            "status": "unhealthy",
            "database": "disconnected"
        }
