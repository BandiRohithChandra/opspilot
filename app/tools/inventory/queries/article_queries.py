from sqlalchemy import text
from app.database import erp_engine
import json

def search_articles(
    search=None,
    category=None,
    color=None,
    size=None,
    limit=20,
):
    query = """
        SELECT
            p.id,
            p.name,
            p.sku,
            p.category,
            p.article_subtype,
            p.description,
            p.hsn_code,
            p.price,
            p.total_quantity,
            p.low_stock_threshold,
            p.variations
        FROM products p
        WHERE 1 = 1
    """

    params = {"limit": limit}

    if search:
        query += """
            AND (
                p.name LIKE :search
                OR p.sku LIKE :search
            )
        """
        params["search"] = f"%{search}%"

    if category:
        query += " AND p.category = :category"
        params["category"] = category

    if color:
        query += """
            AND JSON_SEARCH(
                p.variations,
                'one',
                :color,
                NULL,
                '$[*].color'
            ) IS NOT NULL
        """
        params["color"] = color

    if size:
        query += """
            AND JSON_SEARCH(
                p.variations,
                'one',
                :size,
                NULL,
                '$[*].sizes[*]'
            ) IS NOT NULL
        """
        params["size"] = size

    query += " ORDER BY p.name ASC LIMIT :limit"

    with erp_engine.connect() as conn:
        result = conn.execute(text(query), params)

        return [dict(row._mapping) for row in result]



def get_article_by_id(article_id):
    query = """
        SELECT
            p.id,
            p.name,
            p.sku,
            p.category,
            p.article_subtype,
            p.description,
            p.hsn_code,
            p.price,
            p.unit_price,
            p.tax_rate,
            p.tax_amount,
            p.total_amount,
            p.total_price,
            p.production_cost,
            p.profit,
            p.commission,
            p.low_stock_threshold,
            p.total_quantity,
            p.variations,
            p.image,
            p.sole_name,
            p.sole_info,
            p.created_at,
            p.updated_at
        FROM products p
        WHERE p.id = :article_id
        LIMIT 1
    """

    with erp_engine.connect() as conn:
        result = conn.execute(
            text(query),
            {"article_id": article_id}
        ).mappings().first()

        return dict(result) if result else None



def get_article_soles(article_id):
    query = """
        SELECT
            so.id,
            so.product_id,
            so.name,
            so.color,
            so.sole_type,
            so.quantity,
            so.qty_per_unit,
            so.price,
            so.available_qty,
            so.sizes_qty,
            so.pairs_per_sheet_qty
        FROM soles so
        WHERE so.product_id = :article_id
        ORDER BY so.color, so.name
    """

    with erp_engine.connect() as conn:
        result = conn.execute(
            text(query),
            {"article_id": article_id}
        )

        return [dict(row) for row in result.mappings()]


def get_article_details_service(article_id):
    article = get_article_by_id(article_id)

    if not article:
        return None

    variations = article.get("variations")

    if isinstance(variations, str):
        try:
            article["variations"] = json.loads(variations)
        except json.JSONDecodeError:
            article["variations"] = []

    article["soles"] = get_article_soles(article_id)

    return article


def get_article_raw_materials(article_id):
    query = """
        SELECT
            arm.id AS relationship_id,
            arm.article_id,
            arm.raw_material_id,
            arm.quantity_used,
            rm.name,
            rm.color,
            rm.unit,
            rm.quantity,
            rm.price,
            rm.type
        FROM article_raw_material arm
        LEFT JOIN raw_materials rm
            ON rm.id = arm.raw_material_id
        WHERE arm.article_id = :article_id
        ORDER BY rm.name
    """

    with erp_engine.connect() as conn:
        result = conn.execute(
            text(query),
            {"article_id": article_id}
        )

        return [dict(row) for row in result.mappings()]


def get_article_processes(article_id):
    query = """
        SELECT
            pp.id,
            pp.product_id,
            pp.process_id,
            p.name AS process_name,
            pp.labor_rate,
            pp.process_order,
            pp.quantity,
            p.sequence,
            p.status AS default_status
        FROM product_processes pp
        INNER JOIN processes p
            ON p.id = pp.process_id
        WHERE pp.product_id = :article_id
        ORDER BY pp.process_order, p.sequence, p.id
    """

    with erp_engine.connect() as conn:
        result = conn.execute(
            text(query),
            {"article_id": article_id}
        )

        return [dict(row) for row in result.mappings()]


def get_article_production_history(article_id, limit=50):
    query = """
        SELECT
            b.id AS batch_id,
            b.batch_no,
            b.name AS batch_name,
            b.quantity AS batch_quantity,
            b.status AS batch_status,
            b.stock_deducted,
            b.start_date,
            b.end_date,
            b.created_at,

            COUNT(eb.id) AS employee_assignments,
            COUNT(DISTINCT eb.process_id) AS processes_involved,

            SUM(eb.quantity) AS total_assigned_quantity,
            SUM(eb.completed_qty) AS total_completed_quantity

        FROM batches b
        LEFT JOIN employee_batch eb
            ON eb.batch_id = b.id

        WHERE b.product_id = :article_id

        GROUP BY
            b.id,
            b.batch_no,
            b.name,
            b.quantity,
            b.status,
            b.stock_deducted,
            b.start_date,
            b.end_date,
            b.created_at

        ORDER BY b.created_at DESC
        LIMIT :limit
    """

    with erp_engine.connect() as conn:
        result = conn.execute(
            text(query),
            {
                "article_id": article_id,
                "limit": max(1, min(int(limit), 100)),
            }
        )

        return [dict(row) for row in result.mappings()]
    

def get_batch_employee_details(batch_id):
    query = """
        SELECT
            eb.id AS assignment_id,
            eb.batch_id,
            eb.employee_id,
            e.name AS employee_name,
            eb.process_id,
            p.name AS process_name,
            eb.quantity AS assigned_quantity,
            eb.completed_qty,
            eb.labor_rate,
            eb.labor_status
        FROM employee_batch eb
        LEFT JOIN employees e
            ON e.id = eb.employee_id
        LEFT JOIN processes p
            ON p.id = eb.process_id
        WHERE eb.batch_id = :batch_id
        ORDER BY p.sequence, p.id, e.name
    """

    with erp_engine.connect() as conn:
        result = conn.execute(
            text(query),
            {"batch_id": batch_id}
        )

        return [dict(row) for row in result.mappings()]

def get_batch_production_anomalies(batch_id):
    query = """
        SELECT
            eb.id AS assignment_id,
            e.name AS employee_name,
            p.name AS process_name,
            eb.quantity AS assigned_quantity,
            eb.completed_qty,
            eb.completed_qty - eb.quantity AS excess_quantity,
            eb.labor_rate,
            eb.labor_status
        FROM employee_batch eb
        LEFT JOIN employees e ON e.id = eb.employee_id
        LEFT JOIN processes p ON p.id = eb.process_id
        WHERE eb.batch_id = :batch_id
          AND (
              eb.completed_qty > eb.quantity
              OR eb.completed_qty < 0
              OR eb.quantity < 0
          )
        ORDER BY e.name
    """

    with erp_engine.connect() as conn:
        result = conn.execute(
            text(query),
            {"batch_id": batch_id}
        )

        return [dict(row) for row in result.mappings()]


def get_batch_process_summary(batch_id):
    query = """
        SELECT
            eb.process_id,
            p.name AS process_name,
            COUNT(eb.id) AS employee_assignments,
            SUM(eb.quantity) AS total_assigned_quantity,
            SUM(eb.completed_qty) AS total_completed_quantity,
            SUM(
                CASE
                    WHEN eb.labor_status = 'completed' THEN 1
                    ELSE 0
                END
            ) AS completed_assignments,
            SUM(
                CASE
                    WHEN eb.labor_status = 'pending' THEN 1
                    ELSE 0
                END
            ) AS pending_assignments
        FROM employee_batch eb
        LEFT JOIN processes p
            ON p.id = eb.process_id
        WHERE eb.batch_id = :batch_id
        GROUP BY eb.process_id, p.name
        ORDER BY eb.process_id
    """

    with erp_engine.connect() as conn:
        result = conn.execute(
            text(query),
            {"batch_id": batch_id}
        )

        return [dict(row) for row in result.mappings()]

def get_batch_details(batch_id):
    query = """
        SELECT
            b.id AS batch_id,
            b.batch_no,
            b.name AS batch_name,
            b.product_id AS article_id,
            p.sku AS article_sku,
            b.quantity AS batch_quantity,
            b.status AS batch_status,
            b.priority,
            b.start_date,
            b.end_date,
            b.created_at
        FROM batches b
        LEFT JOIN products p
            ON p.id = b.product_id
        WHERE b.id = :batch_id
        LIMIT 1
    """

    with erp_engine.connect() as conn:
        result = conn.execute(
            text(query),
            {"batch_id": batch_id}
        ).mappings().first()

        return dict(result) if result else None