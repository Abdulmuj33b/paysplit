# PaySplit API

**Automated Salary Allocation and Payment Management System**

PaySplit is a backend API designed to help users automatically distribute incoming salary payments into savings and beneficiary transfers using configurable allocation rules.

## Project Overview

PaySplit receives salary payments into a dedicated collection account and allocates the funds according to user-defined rules.

### Planned Features

- User authentication and session management
- Identity verification (KYC)
- Wallet and beneficiary management
- Fixed and percentage-based salary allocation rules
- Automated salary-cycle execution
- Manual allocation triggers
- Payment processing through provider sandbox integrations
- Transaction history and financial statements
- Double-entry financial ledger
- Idempotent payment processing and reconciliation

## Technology Stack

- Python
- FastAPI
- PostgreSQL
- SQLAlchemy
- Alembic
- Docker
- Pydantic

## Project Structure

```text
paysplit/
├── alembic/
│   └── versions/
├── app/
│   ├── api/
│   ├── core/
│   ├── database/
│   ├── integrations/
│   ├── models/
│   ├── scheduler/
│   ├── schemas/
│   └── services/
├── tests/
├── .env.example
├── .gitignore
├── alembic.ini
├── docker-compose.yml
└── README.md
```

## Local Development Setup

### 1. Clone the repository

```bash
git clone YOUR_REPOSITORY_URL
cd paysplit
```

### 2. Create a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

Update `.env` with your local PostgreSQL credentials.

### 5. Start PostgreSQL

```bash
docker compose up -d
```

### 6. Apply database migrations

```bash
alembic upgrade head
```

### 7. Start the API

```bash
uvicorn app.main:app --reload --port 8001
```

## API Documentation

Once the API is running:

- Swagger UI: `http://localhost:8001/docs`
- ReDoc: `http://localhost:8001/redoc`
- Health check: `http://localhost:8001/health`

## Financial Data Integrity

Financial amounts are represented as integer kobo to avoid floating-point precision errors.

The ledger is designed around double-entry accounting principles. Transaction posting will enforce debit-credit balancing and idempotency.

## Development Status

**Current stage:** Core database foundation.

Completed:
- FastAPI application foundation
- PostgreSQL development database
- SQLAlchemy database connection
- Initial user and financial models
- Alembic migration for core financial tables

Planned:
- Authentication
- KYC integration
- Wallet and beneficiary APIs
- Allocation engine
- Payment provider integrations
- Reconciliation and scheduling
- Automated tests and deployment

## Security

Never commit `.env` files, API keys, passwords, private keys, or provider credentials.

All payment integrations will use provider sandbox environments during development and assessment.

## License

To be determined.
