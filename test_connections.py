
from sqlalchemy import text
from app.database import erp_engine, opspilot_engine


def test_connection(name, engine, expected_database):
    try:
        with engine.connect() as connection:
            database = connection.execute(
                text("SELECT DATABASE()")
            ).scalar()

            if database != expected_database:
                print(f"❌ {name}: Connected to unexpected database: {database}")
                return

            print(f"✅ {name}: Connected to {database}")

    except Exception as error:
        print(f"❌ {name}: {error}")


test_connection("ERP", erp_engine, "marix-pilot")
test_connection("OpsPilot", opspilot_engine, "opspilot")
