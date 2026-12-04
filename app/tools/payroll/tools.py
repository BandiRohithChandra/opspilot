
from sqlalchemy import text
from app.database import erp_engine
from decimal import Decimal
from datetime import date, datetime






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
    """Keep audit result limits within a safe range."""
    return max(1, min(int(limit), 500))


def get_worker_payroll_summary():
    """
    Read-only summary of payroll ledger entries.
    Separates batch-linked and employee-level payments.
    """

    status_query = text("""
        SELECT
            status,
            COUNT(*) AS total_records,
            SUM(amount) AS total_amount,
            SUM(CASE WHEN amount > 0 THEN 1 ELSE 0 END) AS payment_entries,
            SUM(CASE WHEN amount < 0 THEN 1 ELSE 0 END) AS reversal_entries
        FROM worker_payrolls
        GROUP BY status
        ORDER BY status
    """)

    type_query = text("""
        SELECT
            CASE
                WHEN batch_id IS NULL THEN 'employee_level'
                ELSE 'batch_linked'
            END AS payment_type,
            status,
            COUNT(*) AS entries,
            SUM(amount) AS net_amount
        FROM worker_payrolls
        GROUP BY payment_type, status
        ORDER BY payment_type, status
    """)

    with erp_engine.connect() as conn:
        statuses = [
            dict(row)
            for row in conn.execute(status_query).mappings().all()
        ]

        payment_types = [
            dict(row)
            for row in conn.execute(type_query).mappings().all()
        ]

    return _json_safe({
    "total_records": sum(row["total_records"] for row in statuses),
    "total_amount": sum(
        float(row["total_amount"] or 0)
        for row in statuses
    ),
    "statuses": statuses,
    "payment_types": payment_types,
})


def get_employee_level_payments(limit=100):
    """
    Reports payroll entries without batch references.

    These payments must not be arbitrarily allocated to batches.
    """

    limit = _safe_limit(limit)

    summary_query = text("""
        SELECT
            COUNT(*) AS total_entries,
            COALESCE(SUM(amount), 0) AS net_amount,
            COUNT(DISTINCT employee_id) AS employee_count
        FROM worker_payrolls
        WHERE batch_id IS NULL
    """)

    detail_query = text("""
        SELECT
            employee_id,
            COUNT(*) AS entries,
            SUM(amount) AS net_amount,
            SUM(CASE WHEN amount > 0 THEN 1 ELSE 0 END)
                AS payment_entries,
            SUM(CASE WHEN amount < 0 THEN 1 ELSE 0 END)
                AS reversal_entries,
            MIN(payment_date) AS first_payment,
            MAX(payment_date) AS last_payment
        FROM worker_payrolls
        WHERE batch_id IS NULL
        GROUP BY employee_id
        ORDER BY net_amount DESC
        LIMIT :limit
    """)

    with erp_engine.connect() as conn:
        summary = dict(
            conn.execute(summary_query).mappings().one()
        )

        employees = [
            dict(row)
            for row in conn.execute(
                detail_query, {"limit": limit}
            ).mappings().all()
        ]

    return _json_safe({
    "summary": summary,
    "employees": employees,
    "limit": limit,
    "allocation_note": (
        "Employee-level payments have no batch reference. "
        "They are not allocated to individual assignments."
    ),
})



def get_batch_linked_reconciliation_exceptions(limit=50):
    """
    Reconciles assignment allocations against completed earnings
    and batch-linked ledger entries.

    employee_batch.paid_amount:
        Authoritative assignment-level allocation.

    worker_payrolls:
        Authoritative payment ledger.

    Employee-level entries with NULL batch_id are context only.
    They are never allocated to individual batches.
    """

    limit = _safe_limit(limit)

    query = text("""
        SELECT
            eb.employee_id,
            eb.batch_id,
            eb.process_id,

            eb.quantity,
            eb.completed_qty,

            eb.labor_rate AS assigned_rate,
            pp.labor_rate AS process_rate,

            COALESCE(
                NULLIF(pp.labor_rate, 0),
                NULLIF(eb.labor_rate, 0),
                0
            ) AS effective_rate,

            (
                COALESCE(eb.completed_qty, 0)
                * COALESCE(
                    NULLIF(pp.labor_rate, 0),
                    NULLIF(eb.labor_rate, 0),
                    0
                )
            ) AS expected_earned,

            COALESCE(eb.paid_amount, 0) AS assignment_paid,

            COALESCE(w.net_paid, 0) AS batch_linked_net_paid,
            COALESCE(w.ledger_entries, 0) AS ledger_entries,

            COALESCE(e.employee_level_net, 0)
                AS employee_level_net_paid,

            COALESCE(e.employee_level_entries, 0)
                AS employee_level_entries,

            eb.labor_status,
            COALESCE(b.status, 'unknown') AS batch_status

        FROM employee_batch eb

        LEFT JOIN production_processes pp
            ON pp.batch_id = eb.batch_id
            AND pp.process_id = eb.process_id

        LEFT JOIN (
            SELECT
                employee_id,
                batch_id,
                SUM(amount) AS net_paid,
                COUNT(*) AS ledger_entries
            FROM worker_payrolls
            WHERE batch_id IS NOT NULL
            GROUP BY employee_id, batch_id
        ) w
            ON w.employee_id = eb.employee_id
            AND w.batch_id = eb.batch_id

        LEFT JOIN (
            SELECT
                employee_id,
                SUM(amount) AS employee_level_net,
                COUNT(*) AS employee_level_entries
            FROM worker_payrolls
            WHERE batch_id IS NULL
            GROUP BY employee_id
        ) e
            ON e.employee_id = eb.employee_id

        LEFT JOIN batches b
            ON b.id = eb.batch_id

        ORDER BY eb.batch_id DESC, eb.employee_id
    """)

    with erp_engine.connect() as conn:
        rows = conn.execute(query).mappings().all()

    exceptions = []

    for row in rows:
        item = dict(row)
        flags = []

        quantity = float(item["quantity"] or 0)
        completed = float(item["completed_qty"] or 0)
        expected = float(item["expected_earned"] or 0)

        assignment_paid = float(item["assignment_paid"] or 0)
        ledger_paid = float(item["batch_linked_net_paid"] or 0)

        allocation_difference = assignment_paid - ledger_paid

        # Production quantity validation
        if completed > quantity:
            flags.append("quantity_exceeded")

        if completed < 0:
            flags.append("negative_completed_quantity")

        if quantity < 0:
            flags.append("negative_assigned_quantity")

        # Completed-quantity earnings validation
        if assignment_paid > expected + 0.01:
            flags.append("assignment_paid_above_completed_earnings")

        if assignment_paid + 0.01 < expected:
            flags.append("completed_earnings_balance_due")

        # Compare the authoritative assignment allocation
        # against the independently recorded batch-linked ledger.
        if abs(allocation_difference) > 0.01:
            allocation_status = "not_independently_verified"
            flags.append("allocation_not_verified")
        else:
            allocation_status = "matches_batch_linked_ledger"

        item["allocation_difference"] = allocation_difference
        item["allocation_status"] = allocation_status

        item["employee_level_payments_are_context_only"] = (
            float(item["employee_level_net_paid"] or 0) != 0
        )

        if flags:
            item["exception_flags"] = flags
            item["requires_review"] = True
            exceptions.append(item)

    total_exceptions = len(exceptions)
    returned_exceptions = exceptions[:limit]

    return _json_safe({
    "total_assignments_checked": len(rows),
    "total_exceptions": total_exceptions,
    "returned_count": len(returned_exceptions),
    "limit": limit,
    "truncated": total_exceptions > limit,
    "exceptions": returned_exceptions,
    "interpretation": (
        "employee_batch.paid_amount is the authoritative "
        "assignment allocation. worker_payrolls is the "
        "authoritative payment ledger. Employee-level payments "
        "with NULL batch_id are not allocated to batches. "
        "Allocation differences require review and do not "
        "automatically establish missing payments or overpayments."
    ),
})



def get_payroll_quantity_exceptions(limit=100):
    """
    Detects production quantity and labour-status inconsistencies.
    """

    limit = _safe_limit(limit)

    query = text("""
        SELECT
            eb.employee_id,
            eb.batch_id,
            eb.process_id,
            eb.quantity,
            eb.completed_qty,
            eb.paid_amount,
            eb.labor_status,
            b.status AS batch_status

        FROM employee_batch eb

        LEFT JOIN batches b
            ON b.id = eb.batch_id

        WHERE
            eb.completed_qty > eb.quantity
            OR eb.completed_qty < 0
            OR eb.quantity < 0
            OR (
                eb.labor_status = 'completed'
                AND COALESCE(eb.completed_qty, 0) = 0
            )

        ORDER BY eb.batch_id DESC
        LIMIT :limit
    """)

    with erp_engine.connect() as conn:
        rows = [
            dict(row)
            for row in conn.execute(
                query, {"limit": limit}
            ).mappings().all()
        ]

    for item in rows:
        flags = []

        if item["completed_qty"] > item["quantity"]:
            flags.append("quantity_exceeded")

        if item["completed_qty"] < 0:
            flags.append("negative_completed_quantity")

        if item["quantity"] < 0:
            flags.append("negative_assigned_quantity")

        if (
            item["labor_status"] == "completed"
            and (item["completed_qty"] or 0) == 0
        ):
            flags.append("completed_status_zero_output")

        item["exception_flags"] = flags

    return _json_safe({
    "count": len(rows),
    "limit": limit,
    "exceptions": rows,
})


def get_payroll_reconciliation_exceptions(limit=50):
    """
    Backward-compatible entry point for the payroll audit.

    Returns assignment reconciliation candidates.
    """

    return get_batch_linked_reconciliation_exceptions(limit)

def query_worker_payroll(
    date_preset="all",
    date_from=None,
    date_to=None,
    employee_name=None,
    employee_identifier=None,
    status=None,
    batch_id=None,
    sort_order="desc",
    limit=20
):
    """
    Flexible, read-only worker payroll transaction query.

    Supports date periods, worker names, employee IDs,
    payment statuses, batch IDs and transaction ordering.
    """

    limit = _safe_limit(limit)

    allowed_periods = {
        "all",
        "today",
        "yesterday",
        "this_week",
        "this_month",
        "last_7_days",
        "last_month"
    }

    if date_preset not in allowed_periods:
        date_preset = "all"

    sort_order = "ASC" if str(sort_order).lower() == "asc" else "DESC"

    conditions = []
    params = {"limit": limit}

    # Date filters
    if date_from:
        conditions.append("wp.payment_date >= :date_from")
        params["date_from"] = date_from

    if date_to:
        conditions.append("wp.payment_date <= :date_to")
        params["date_to"] = date_to

    if not date_from and not date_to:
        period_conditions = {
            "today": "wp.payment_date = CURDATE()",
            "yesterday": "wp.payment_date = CURDATE() - INTERVAL 1 DAY",
            "this_week": (
                "YEARWEEK(wp.payment_date, 1) = YEARWEEK(CURDATE(), 1)"
            ),
            "this_month": (
                "YEAR(wp.payment_date) = YEAR(CURDATE()) "
                "AND MONTH(wp.payment_date) = MONTH(CURDATE())"
            ),
            "last_7_days": (
                "wp.payment_date >= CURDATE() - INTERVAL 6 DAY "
                "AND wp.payment_date <= CURDATE()"
            ),
            "last_month": (
                "wp.payment_date >= "
                "DATE_FORMAT(CURDATE() - INTERVAL 1 MONTH, '%Y-%m-01') "
                "AND wp.payment_date < "
                "DATE_FORMAT(CURDATE(), '%Y-%m-01')"
            )
        }

        if date_preset in period_conditions:
            conditions.append(period_conditions[date_preset])

    # Worker name filter
    if employee_name:
        conditions.append("e.name LIKE :employee_name")
        params["employee_name"] = f"%{employee_name.strip()}%"

    # Employee database ID or employee code
    if employee_identifier:
        conditions.append(
            "(CAST(e.id AS CHAR) = :employee_identifier "
            "OR e.employee_id = :employee_identifier)"
        )
        params["employee_identifier"] = str(employee_identifier).strip()

    # Payment ledger status
    if status:
        conditions.append("LOWER(wp.status) = :status")
        params["status"] = status.strip().lower()

    # Production batch
    if batch_id is not None:
        conditions.append("wp.batch_id = :batch_id")
        params["batch_id"] = int(batch_id)

    where_clause = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    summary_query = text(f"""
        SELECT
            COUNT(*) AS total_records,
            COALESCE(SUM(wp.amount), 0) AS total_amount
        FROM worker_payrolls wp
        LEFT JOIN employees e ON e.id = wp.employee_id
        {where_clause}
    """)

    transaction_query = text(f"""
        SELECT
            wp.id AS payment_id,
            wp.employee_id,
            e.name AS worker_name,
            e.employee_id AS employee_code,
            e.currency,
            e.payment_method,
            wp.amount,
            wp.tax_rate,
            wp.tax_amount,
            wp.total_amount,
            wp.payment_date,
            wp.status,
            wp.batch_id,
            wp.process_id,
            wp.disbursed_at,
            wp.created_at
        FROM worker_payrolls wp
        LEFT JOIN employees e ON e.id = wp.employee_id
        {where_clause}
        ORDER BY wp.payment_date {sort_order}, wp.id {sort_order}
        LIMIT :limit
    """)

    with erp_engine.connect() as conn:
        summary = dict(
            conn.execute(summary_query, params).mappings().one()
        )

        transactions = [
            dict(row)
            for row in conn.execute(
                transaction_query, params
            ).mappings().all()
        ]

    return _json_safe({
        "filters": {
            "date_preset": date_preset,
            "date_from": date_from,
            "date_to": date_to,
            "employee_name": employee_name,
            "employee_identifier": employee_identifier,
            "status": status,
            "batch_id": batch_id,
            "sort_order": sort_order
        },
        "total_matching_records": summary["total_records"],
        "total_matching_amount": summary["total_amount"],
        "returned_records": len(transactions),
        "limit": limit,
        "transactions": transactions,
        "important_note": (
            "These are payroll ledger records, not independently "
            "verified bank disbursements. A pending ledger status "
            "does not by itself establish outstanding worker salary. "
            "Reversal entries must be interpreted separately."
        )
    })
