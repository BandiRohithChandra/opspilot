
from sqlalchemy import text
from app.database import erp_engine
from decimal import Decimal
from datetime import date, datetime


def json_safe(value):
    if isinstance(value, Decimal):
        return float(value)

    if isinstance(value, (date, datetime)):
        return value.isoformat()

    if isinstance(value, dict):
        return {key: json_safe(val) for key, val in value.items()}

    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]

    return value


def get_erp_business_overview():

    queries = {
        "inventory": """
            SELECT
                COUNT(*) AS total_stock_items,
                SUM(CASE WHEN qty_available < 0 THEN 1 ELSE 0 END)
                    AS negative_stock_items,
                SUM(CASE WHEN qty_available = 0 THEN 1 ELSE 0 END)
                    AS zero_stock_items
            FROM stocks
            WHERE deleted_at IS NULL
        """,

        "salary_advances": """
            SELECT
                COUNT(*) AS total_records,
                COALESCE(SUM(amount), 0) AS total_advance_amount,
                COALESCE(SUM(used_amount), 0) AS total_used_amount,
                COALESCE(SUM(amount - used_amount), 0)
                    AS recorded_balance
            FROM salary_advances
        """,

        "daily_wages": """
            SELECT
                COUNT(*) AS total_records,
                COUNT(DISTINCT wage_date) AS active_payment_days,
                COALESCE(SUM(amount), 0) AS total_amount,
                COALESCE(AVG(amount), 0) AS average_per_record,
                MIN(wage_date) AS first_wage_date,
                MAX(wage_date) AS latest_wage_date
            FROM daily_wages
        """
    }

    # Payroll: use the same amount field and grouping
    # as get_worker_payroll_summary().

    payroll_status_query = text("""
        SELECT
            status,
            COUNT(*) AS total_records,
            COALESCE(SUM(amount), 0) AS net_amount,
            SUM(CASE WHEN amount > 0 THEN 1 ELSE 0 END)
                AS payment_entries,
            SUM(CASE WHEN amount < 0 THEN 1 ELSE 0 END)
                AS reversal_entries,
            SUM(CASE WHEN amount = 0 THEN 1 ELSE 0 END)
                AS zero_amount_entries,
            SUM(CASE WHEN disbursed_at IS NOT NULL THEN 1 ELSE 0 END)
                AS disbursed_records,

            SUM(CASE WHEN disbursed_at IS NULL THEN 1 ELSE 0 END)
                AS records_without_disbursement_date
        FROM worker_payrolls
        GROUP BY status
        ORDER BY status
    """)

    payroll_type_query = text("""
        SELECT
            CASE
                WHEN batch_id IS NULL THEN 'employee_level'
                ELSE 'batch_linked'
            END AS payment_type,
            status,
            COUNT(*) AS entries,
            COALESCE(SUM(amount), 0) AS net_amount,
            SUM(CASE WHEN amount > 0 THEN 1 ELSE 0 END)
                AS payment_entries,
            SUM(CASE WHEN amount < 0 THEN 1 ELSE 0 END)
                AS reversal_entries,
            SUM(CASE WHEN amount = 0 THEN 1 ELSE 0 END)
                AS zero_amount_entries,
            SUM(CASE WHEN disbursed_at IS NOT NULL THEN 1 ELSE 0 END)
                AS disbursed_records,

            SUM(CASE WHEN disbursed_at IS NULL THEN 1 ELSE 0 END)
                AS records_without_disbursement_date
        FROM worker_payrolls
        GROUP BY payment_type, status
        ORDER BY payment_type, status
    """)

    overview = {}

    with erp_engine.connect() as connection:

        # Other module summaries
        for module, query in queries.items():
            result = connection.execute(
                text(query)
            ).mappings().first()

            overview[module] = dict(result) if result else {}

        # Payroll status breakdown
        statuses = [
            dict(row)
            for row in connection.execute(
                payroll_status_query
            ).mappings().all()
        ]

        # Payroll batch-linked / employee-level breakdown
        payment_types = [
            dict(row)
            for row in connection.execute(
                payroll_type_query
            ).mappings().all()
        ]

    # Calculate payroll totals from the grouped database results
    total_records = sum(
        int(row["total_records"]) for row in statuses
    )

    total_amount = sum(
        (row["net_amount"] or Decimal("0"))
        for row in statuses
    )

    type_records = sum(
        int(row["entries"]) for row in payment_types
    )

    type_amount = sum(
        (row["net_amount"] or Decimal("0"))
        for row in payment_types
    )

    overview["payroll"] = {
        "total_records": total_records,
        "total_net_amount": total_amount,
        "statuses": statuses,
        "payment_types": payment_types,
        "reconciliation": {
            "record_counts_match": total_records == type_records,
            "net_amounts_match": total_amount == type_amount,
            "record_count_difference": total_records - type_records,
            "amount_difference": total_amount - type_amount
        }
    }

    # Daily wage calculations
    daily = overview["daily_wages"]

    total_wages = float(daily.get("total_amount") or 0)
    active_days = int(daily.get("active_payment_days") or 0)

    daily["average_per_active_day"] = (
        round(total_wages / active_days, 2)
        if active_days else 0
    )

    return json_safe(overview)
