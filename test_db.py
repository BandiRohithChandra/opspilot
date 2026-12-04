from sqlalchemy import text
from app.database import erp_engine

query = text("""
    SELECT
        s.type,
        s.item_id,
        COUNT(*) AS stock_records
    FROM stocks s
    LEFT JOIN soles so
        ON s.type = 'sole' AND so.id = s.item_id
    LEFT JOIN raw_materials rm
        ON s.type = 'material' AND rm.id = s.item_id
    WHERE s.deleted_at IS NULL
      AND (
          (s.type = 'sole' AND so.id IS NULL)
          OR
          (s.type = 'material' AND rm.id IS NULL)
      )
    GROUP BY s.type, s.item_id
    ORDER BY s.type, s.item_id
""")

with erp_engine.connect() as conn:
    for row in conn.execute(query).mappings():
        print(dict(row))