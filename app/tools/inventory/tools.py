from sqlalchemy import text
from app.database import erp_engine

# Quantity below which a non-negative stock record counts as "low".
LOW_STOCK_THRESHOLD = 10


def get_low_stock_items(
    threshold: float = LOW_STOCK_THRESHOLD,
    limit: int = 20,
    exclude_negative: bool = False
):
    """Return stock rows below the threshold."""

    if limit < 1 or limit > 100:
        raise ValueError("limit must be between 1 and 100")

    query = text("""
        SELECT
            s.type,
            s.item_id,
            COALESCE(so.name, rm.name,
                     CONCAT('Unknown item (id ', s.item_id, ')')) AS item_name,
            s.size,
            s.qty_available,
            s.in_transit_qty
        FROM stocks s
        LEFT JOIN soles so ON s.type = 'sole' AND so.id = s.item_id
        LEFT JOIN raw_materials rm ON s.type = 'material' AND rm.id = s.item_id
        WHERE s.deleted_at IS NULL
          AND s.qty_available < :threshold
          AND (
              :exclude_negative = 0
              OR s.qty_available >= 0
          )
        ORDER BY s.qty_available ASC
        LIMIT :limit
    """)

    with erp_engine.connect() as conn:
        rows = conn.execute(
            query,
            {
                "threshold": threshold,
                "limit": limit,
                "exclude_negative": exclude_negative
            }
        ).mappings().all()

    items = []

    for row in rows:
        qty = float(row["qty_available"])
        incoming = float(row["in_transit_qty"] or 0)

        items.append({
            "type": row["type"],
            "item": row["item_name"],
            "size": row["size"],
            "qty_available": qty,
            "in_transit": incoming,
            "net_after_incoming": qty + incoming,
            "status": "negative_balance" if qty < 0 else "low",
        })

    return items


def get_remaining_shortages(limit: int = 100):
    """Return items whose balance is still negative after incoming stock."""

    if limit < 1 or limit > 500:
        raise ValueError("limit must be between 1 and 500")

    query = text("""
        SELECT
            s.type,
            s.item_id,
            COALESCE(
                so.name,
                rm.name,
                CONCAT('Unknown item (id ', s.item_id, ')')
            ) AS item_name,
            s.size,
            s.qty_available,
            s.in_transit_qty,
            (s.qty_available + COALESCE(s.in_transit_qty, 0))
                AS net_after_incoming
        FROM stocks s
        LEFT JOIN soles so
            ON s.type = 'sole' AND so.id = s.item_id
        LEFT JOIN raw_materials rm
            ON s.type = 'material' AND rm.id = s.item_id
        WHERE s.deleted_at IS NULL
          AND (
              s.qty_available + COALESCE(s.in_transit_qty, 0)
          ) < 0
        ORDER BY net_after_incoming ASC
        LIMIT :limit
    """)

    with erp_engine.connect() as conn:
        rows = conn.execute(
            query,
            {"limit": limit}
        ).mappings().all()

    return [
        {
            "type": row["type"],
            "item": row["item_name"],
            "size": row["size"],
            "qty_available": float(row["qty_available"]),
            "in_transit": float(row["in_transit_qty"] or 0),
            "net_after_incoming": float(row["net_after_incoming"]),
            "status": "negative_after_incoming"
        }
        for row in rows
    ]


def get_stock_summary():
    """Return an overall summary of inventory status."""

    query = text("""
        SELECT
            COUNT(*) AS total_records,
            SUM(CASE
                WHEN qty_available < 0 THEN 1
                ELSE 0
            END) AS negative_balance_records,
            SUM(CASE
                WHEN qty_available >= 0 AND qty_available < :low THEN 1
                ELSE 0
            END) AS low_stock_records,
            SUM(CASE
                WHEN qty_available >= :low THEN 1
                ELSE 0
            END) AS sufficient_stock_records,
            SUM(CASE
                WHEN qty_available < 0 THEN ABS(qty_available)
                ELSE 0
            END) AS total_negative_quantity
        FROM stocks
        WHERE deleted_at IS NULL
    """)

    with erp_engine.connect() as conn:
        row = conn.execute(
            query, {"low": LOW_STOCK_THRESHOLD}
        ).mappings().one()

    return {
        "low_stock_threshold": LOW_STOCK_THRESHOLD,
        "total_records": int(row["total_records"] or 0),
        "negative_balance_records": int(
            row["negative_balance_records"] or 0
        ),
        "low_stock_records": int(row["low_stock_records"] or 0),
        "sufficient_stock_records": int(
            row["sufficient_stock_records"] or 0
        ),
        "total_negative_quantity": float(
            row["total_negative_quantity"] or 0
        )
    }


def get_stock_by_type():
    """Return inventory statistics grouped by stock type."""

    query = text("""
        SELECT
            type,
            COUNT(*) AS total_records,
            SUM(CASE
                WHEN qty_available < 0 THEN 1
                ELSE 0
            END) AS negative_balance_records,
            SUM(CASE
                WHEN qty_available >= 0 AND qty_available < :low THEN 1
                ELSE 0
            END) AS low_stock_records,
            SUM(CASE
                WHEN qty_available >= :low THEN 1
                ELSE 0
            END) AS sufficient_stock_records,
            SUM(CASE
                WHEN qty_available < 0 THEN ABS(qty_available)
                ELSE 0
            END) AS total_negative_quantity
        FROM stocks
        WHERE deleted_at IS NULL
        GROUP BY type
        ORDER BY type
    """)

    with erp_engine.connect() as conn:
        rows = conn.execute(
            query, {"low": LOW_STOCK_THRESHOLD}
        ).mappings().all()

    return [
        {
            "type": row["type"],
            "low_stock_threshold": LOW_STOCK_THRESHOLD,
            "total_records": int(row["total_records"] or 0),
            "negative_balance_records": int(
                row["negative_balance_records"] or 0
            ),
            "low_stock_records": int(row["low_stock_records"] or 0),
            "sufficient_stock_records": int(
                row["sufficient_stock_records"] or 0
            ),
            "total_negative_quantity": float(
                row["total_negative_quantity"] or 0
            )
        }
        for row in rows
    ]