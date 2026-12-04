
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import text

from app.database import erp_engine


def _json_safe(value):
    if isinstance(value, Decimal):
        return float(value)

    if isinstance(value, (date, datetime)):
        return value.isoformat()

    if isinstance(value, dict):
        return {key: _json_safe(val) for key, val in value.items()}

    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]

    return value


def _safe_limit(limit):
    return max(1, min(int(limit), 500))


def get_salary_advance_summary():
    """
    Read-only summary of salary advances.
    Outstanding amount is calculated from amount - used_amount.
    """

    query = text("""
        SELECT
            COUNT(*) AS total_advances,
            COALESCE(SUM(amount), 0) AS total_advance_amount,
            COALESCE(SUM(used_amount), 0) AS total_recorded_used_amount,
            COALESCE(SUM(amount - used_amount), 0) AS total_recorded_balance,
            SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END)
                AS pending_count,
            SUM(CASE WHEN status = 'Partially Paid' THEN 1 ELSE 0 END)
                AS partially_paid_count,
            SUM(CASE WHEN status = 'Paid' THEN 1 ELSE 0 END)
                AS paid_count
        FROM salary_advances
    """)

    with erp_engine.connect() as connection:
        row = connection.execute(query).mappings().one()

    return _json_safe({
        "summary": dict(row),
        "important_note": (
            "Recorded used amounts come from salary_advances.used_amount. "
            "They are not independently verified against the "
            "salary_advance_deductions ledger."
        )
    })


def query_salary_advances(
    employee_name=None,
    employee_identifier=None,
    status=None,
    date_from=None,
    date_to=None,
    sort_order="desc",
    limit=50
):
    """
    Search salary advances by employee, status and date.
    Read-only. Does not modify salary advances or payroll.
    """

    limit = _safe_limit(limit)

    sort_order = (
        "ASC" if str(sort_order).lower() == "asc" else "DESC"
    )

    conditions = []
    params = {"limit": limit}

    if employee_name:
        conditions.append("e.name LIKE :employee_name")
        params["employee_name"] = f"%{employee_name.strip()}%"

    if employee_identifier:
        conditions.append("e.employee_id = :employee_identifier")
        params["employee_identifier"] = employee_identifier.strip()

    if status:
        conditions.append("sa.status = :status")
        params["status"] = status.strip()

    if date_from:
        conditions.append("sa.date >= :date_from")
        params["date_from"] = date_from

    if date_to:
        conditions.append("sa.date <= :date_to")
        params["date_to"] = date_to

    where_clause = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    query = text(f"""
        SELECT
            sa.id AS advance_id,
            sa.employee_id,
            e.name AS employee_name,
            e.employee_id AS employee_code,
            e.currency,
            sa.amount,
            sa.used_amount,
            (sa.amount - sa.used_amount) AS recorded_balance,
            sa.status,
            sa.date AS advance_date,
            sa.created_at
        FROM salary_advances sa
        LEFT JOIN employees e
            ON e.id = sa.employee_id
        {where_clause}
        ORDER BY sa.date {sort_order}, sa.id {sort_order}
        LIMIT :limit
    """)

    with erp_engine.connect() as connection:
        rows = connection.execute(query, params).mappings().all()

    return _json_safe({
        "filters": {
            "employee_name": employee_name,
            "employee_identifier": employee_identifier,
            "status": status,
            "date_from": date_from,
            "date_to": date_to,
            "sort_order": sort_order.lower(),
            "limit": limit
        },
        "returned_records": len(rows),
        "advances": [dict(row) for row in rows],
        "important_note": (
            "Recorded balance is amount minus used_amount. "
            "Deduction ledger verification is separate."
        )
    })


def get_salary_advance_deduction_exceptions(limit=100):
    """
    Identify differences between recorded used_amount and
    actual deduction ledger totals.
    Does not modify any records.
    """

    limit = _safe_limit(limit)

    query = text("""
        SELECT
            sa.id AS advance_id,
            sa.employee_id,
            e.name AS employee_name,
            sa.amount AS advance_amount,
            sa.used_amount AS recorded_used_amount,
            COALESCE(d.total_deductions, 0) AS ledger_deduction_amount,
            (
                sa.used_amount - COALESCE(d.total_deductions, 0)
            ) AS difference,
            sa.status,
            sa.date AS advance_date
        FROM salary_advances sa
        LEFT JOIN employees e
            ON e.id = sa.employee_id
        LEFT JOIN (
            SELECT
                salary_advance_id,
                SUM(amount) AS total_deductions
            FROM salary_advance_deductions
            GROUP BY salary_advance_id
        ) d
            ON d.salary_advance_id = sa.id
        WHERE
            sa.used_amount <> COALESCE(d.total_deductions, 0)
        ORDER BY ABS(
            sa.used_amount - COALESCE(d.total_deductions, 0)
        ) DESC
        LIMIT :limit
    """)

    with erp_engine.connect() as connection:
        rows = connection.execute(
            query,
            {"limit": limit}
        ).mappings().all()

    return _json_safe({
        "returned_exceptions": len(rows),
        "exceptions": [dict(row) for row in rows],
        "important_note": (
            "Differences are review flags, not proof of incorrect "
            "payments or missing deductions."
        )
    })
