
import os
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.engine import URL
from dotenv import load_dotenv

load_dotenv()


def get_db_connection() -> Engine:
    """Create and return a MySQL database engine."""

    user = os.getenv("DB_USER", "root")
    password = os.getenv("DB_PASSWORD", "")
    host = os.getenv("DB_HOST", "localhost")
    port = int(os.getenv("DB_PORT", "3306"))
    database = os.getenv("DB_NAME", "novamart_etl_db")

    connection_url = URL.create(
        drivername="mysql+pymysql",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database
    )

    engine = create_engine(
        connection_url,
        pool_pre_ping=True,
        pool_recycle=3600
    )

    return engine


def test_connection(engine: Engine) -> bool:
    """Check whether the MySQL database connection works."""

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        print("MySQL connection successful!")
        return True

    except Exception as error:
        print(f"MySQL connection failed: {error}")
        return False


if __name__ == "__main__":
    engine = get_db_connection()
    test_connection(engine)
    engine.dispose()
