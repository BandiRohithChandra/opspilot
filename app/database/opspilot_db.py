import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

load_dotenv()


def create_db_engine(prefix):
    connection_url = URL.create(
        drivername="mysql+pymysql",
        username=os.getenv(f"{prefix}_DB_USER"),
        password=os.getenv(f"{prefix}_DB_PASSWORD"),
        host=os.getenv(f"{prefix}_DB_HOST"),
        port=int(os.getenv(f"{prefix}_DB_PORT", "3306")),
        database=os.getenv(f"{prefix}_DB_NAME"),
        query={"charset": "utf8mb4"},
    )

    return create_engine(
        connection_url,
        pool_pre_ping=True,
        pool_recycle=3600,
    )


# OpsPilot database: chat history and application data
opspilot_engine = create_db_engine("OPS")