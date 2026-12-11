import pytest
from sqlalchemy.orm import Session

from app.database.connection import engine


@pytest.fixture
def db():
    connection = engine.connect()
    outer_transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        outer_transaction.rollback()
        connection.close()
