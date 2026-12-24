
import os
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.engine import URL
from dotenv import load_dotenv

load_dotenv()


def _required_environment_value(name: str) -> str:
    """Read a required database setting without exposing its value."""
    value = os.getenv(name)
    if value is None or not value.strip():
        raise RuntimeError(f"Required database environment variable {name} is not set.")
    return value.strip()


def get_db_connection() -> Engine:
    """Create a MySQL engine from explicitly supplied environment settings.

    DB_USER, DB_PASSWORD, DB_HOST, and DB_NAME are mandatory. DB_PORT may be
    omitted and then uses the standard MySQL port.
    """
    user = _required_environment_value("DB_USER")
    password = _required_environment_value("DB_PASSWORD")
    host = _required_environment_value("DB_HOST")
    database = _required_environment_value("DB_NAME")
    raw_port = os.getenv("DB_PORT", "3306")
    try:
        port = int(raw_port)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("DB_PORT must be a valid integer.") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("DB_PORT must be between 1 and 65535.")

    connection_url = URL.create(
        drivername="mysql+pymysql",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database,
    )
    return create_engine(
        connection_url,
        pool_pre_ping=True,
        pool_recycle=3600,
    )


def test_connection(engine: Engine) -> bool:
    """Check whether the MySQL database connection works."""

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        print("MySQL connection successful!")
        return True

    except Exception as error:
        print(f"MySQL connection failed ({type(error).__name__}).")
        return False


if __name__ == "__main__":
    engine = get_db_connection()
    test_connection(engine)
    engine.dispose()
