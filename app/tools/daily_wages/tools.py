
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


def get_daily_wage_summary():
    """
    Read-only summary of daily wage payments.
    Daily wages are independent of worker payroll and batch calculations.
    """

    query = text("""
        SELECT
            COUNT(*) AS total_records,
            COUNT(DISTINCT worker_id) AS unique_worker_ids,
            COUNT(DISTINCT wage_date) AS active_wage_days,
            COALESCE(SUM(amount), 0) AS total_wages,

            COALESCE(SUM(
                CASE WHEN payment_mode = 'cash'
                THEN amount ELSE 0 END
            ), 0) AS cash_total,

            COALESCE(SUM(
                CASE WHEN payment_mode = 'upi'
                THEN amount ELSE 0 END
            ), 0) AS upi_total,

            COALESCE(SUM(
                CASE WHEN payment_mode = 'bank'
                THEN amount ELSE 0 END
            ), 0) AS bank_total,

            SUM(CASE WHEN amount < 0 THEN 1 ELSE 0 END)
                AS negative_amount_records,

            MIN(wage_date) AS first_wage_date,
            MAX(wage_date) AS latest_wage_date

        FROM daily_wages
    """)

    with erp_engine.connect() as connection:
        row = connection.execute(query).mappings().one()

    

    summary = dict(row)

    total_wages = float(summary["total_wages"] or 0)
    active_days = int(summary["active_wage_days"] or 0)
    total_records = int(summary["total_records"] or 0)

    summary["average_per_active_day"] = (
        round(total_wages / active_days, 2)
        if active_days else 0
    )

    summary["average_per_record"] = (
        round(total_wages / total_records, 2)
        if total_records else 0
    )

    return _json_safe({
        "summary": summary,
        "important_note": (
            "Daily wages are independent manual payments. "
            "They are not worker payroll, salary advances, "
            "or batch-linked payments. Worker names are unavailable "
            "because the workers table has no matching records."
        )
    })


def query_daily_wages(
    worker_id=None,
    date_from=None,
    date_to=None,
    payment_mode=None,
    sort_order="desc",
    limit=50
):
    """
    Search daily wage records by worker ID, date and payment mode.
    Does not join to payroll or batch tables.
    """

    limit = _safe_limit(limit)

    sort_order = (
        "ASC" if str(sort_order).lower() == "asc" else "DESC"
    )

    conditions = []
    params = {"limit": limit}

    if worker_id is not None:
        params["worker_id"] = int(worker_id)
        conditions.append("worker_id = :worker_id")

    if date_from:
        conditions.append("wage_date >= :date_from")
        params["date_from"] = date_from

    if date_to:
        conditions.append("wage_date <= :date_to")
        params["date_to"] = date_to

    if payment_mode:
        payment_mode = payment_mode.strip().lower()

        if payment_mode not in ("cash", "upi", "bank"):
            raise ValueError(
                "payment_mode must be cash, upi, or bank"
            )

        conditions.append("payment_mode = :payment_mode")
        params["payment_mode"] = payment_mode

    where_clause = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    query = text(f"""
        SELECT
            id AS daily_wage_id,
            worker_id,
            wage_date,
            amount,
            payment_mode,
            remarks,
            created_at
        FROM daily_wages
        {where_clause}
        ORDER BY wage_date {sort_order}, id {sort_order}
        LIMIT :limit
    """)

    with erp_engine.connect() as connection:
        rows = connection.execute(
            query,
            params
        ).mappings().all()

    return _json_safe({
        "filters": {
            "worker_id": worker_id,
            "date_from": date_from,
            "date_to": date_to,
            "payment_mode": payment_mode,
            "sort_order": sort_order.lower(),
            "limit": limit
        },
        "returned_records": len(rows),
        "daily_wages": [dict(row) for row in rows],
        "important_note": (
            "Worker IDs are displayed as stored. "
            "Worker names cannot currently be resolved."
        )
    })


def get_daily_wage_duplicate_candidates(limit=100):
    """
    Identify possible duplicate daily wage entries.
    Same worker, same date and same amount.
    These are review candidates, not confirmed duplicates.
    """

    limit = _safe_limit(limit)

    query = text("""
        SELECT
            worker_id,
            wage_date,
            amount,
            COUNT(*) AS matching_records,
            GROUP_CONCAT(id ORDER BY id) AS daily_wage_ids,
            GROUP_CONCAT(
                payment_mode ORDER BY id
            ) AS payment_modes,
            MIN(created_at) AS first_created_at,
            MAX(created_at) AS last_created_at
        FROM daily_wages
        GROUP BY worker_id, wage_date, amount
        HAVING COUNT(*) > 1
        ORDER BY matching_records DESC, wage_date DESC
        LIMIT :limit
    """)

    with erp_engine.connect() as connection:
        rows = connection.execute(
            query,
            {"limit": limit}
        ).mappings().all()

    return _json_safe({
        "returned_candidates": len(rows),
        "candidates": [dict(row) for row in rows],
        "important_note": (
            "Matching worker ID, date and amount indicate possible "
            "duplicates only. Verify remarks and payment evidence "
            "before treating any record as a duplicate."
        )
    })
