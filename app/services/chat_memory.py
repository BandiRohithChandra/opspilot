
from sqlalchemy import text
from app.database import opspilot_engine


def create_chat_session(session_id):
    """Create a new chat session if it does not exist."""
    query = text("""
        INSERT INTO chat_sessions (session_id)
        VALUES (:session_id)
        ON DUPLICATE KEY UPDATE session_id = session_id
    """)

    with opspilot_engine.begin() as conn:
        conn.execute(query, {"session_id": session_id})


def update_chat_title(session_id, title):
    """Update the title of a chat session."""

    query = text("""
        UPDATE chat_sessions
        SET title = :title
        WHERE session_id = :session_id
    """)

    with opspilot_engine.begin() as conn:
        result = conn.execute(query, {
            "session_id": session_id,
            "title": title
        })

    return result.rowcount > 0


def update_missing_chat_titles():
    """Generate titles from the first user message of old sessions."""

    query = text("""
        UPDATE chat_sessions cs
        SET cs.title = (
            SELECT LEFT(TRIM(cm.message), 60)
            FROM chat_messages cm
            WHERE cm.session_id = cs.session_id
              AND cm.role = 'user'
            ORDER BY cm.id ASC
            LIMIT 1
        )
        WHERE cs.title = 'New Chat'
          AND EXISTS (
              SELECT 1
              FROM chat_messages cm
              WHERE cm.session_id = cs.session_id
                AND cm.role = 'user'
          )
    """)

    with opspilot_engine.begin() as conn:
        result = conn.execute(query)

    return result.rowcount


def save_chat_message(session_id, role, message):
    """Save a message and update session activity time."""

    insert_query = text("""
        INSERT INTO chat_messages (session_id, role, message)
        VALUES (:session_id, :role, :message)
    """)

    update_query = text("""
        UPDATE chat_sessions
        SET updated_at = CURRENT_TIMESTAMP
        WHERE session_id = :session_id
    """)

    with opspilot_engine.begin() as conn:
        conn.execute(insert_query, {
            "session_id": session_id,
            "role": role,
            "message": message
        })

        conn.execute(update_query, {
            "session_id": session_id
        })



def get_chat_history(session_id):
    """Retrieve conversation history in chronological order."""
    query = text("""
        SELECT role, message, created_at
        FROM chat_messages
        WHERE session_id = :session_id
        ORDER BY id ASC
    """)

    with opspilot_engine.connect() as conn:
        rows = conn.execute(
            query,
            {"session_id": session_id}
        ).mappings().all()

    return [
        {
            "role": row["role"],
            "message": row["message"],
            "created_at": row["created_at"]
        }
        for row in rows
    ]


def get_all_chat_sessions(
    page=1,
    page_size=10,
    search=None,
    sort_by="updated_at",
    sort_order="DESC",
    date_from=None,
    date_to=None
):
    """Retrieve filtered, paginated and sorted chat sessions."""

    offset = (page - 1) * page_size

    allowed_sort_columns = {
        "updated_at": "cs.updated_at",
        "created_at": "cs.created_at",
        "title": "cs.title"
    }

    sort_column = allowed_sort_columns.get(sort_by, "cs.updated_at")
    sort_direction = "ASC" if sort_order.upper() == "ASC" else "DESC"

    query = text(f"""
        SELECT
            cs.session_id,
            cs.title,
            cs.created_at,
            cs.updated_at,
            COUNT(cm.id) AS message_count
        FROM chat_sessions cs
        LEFT JOIN chat_messages cm
            ON cm.session_id = cs.session_id
        WHERE
            (:search IS NULL OR cs.title LIKE :search)
            AND (:date_from IS NULL OR cs.created_at >= :date_from)
            AND (
                :date_to IS NULL
                OR cs.created_at < DATE_ADD(:date_to, INTERVAL 1 DAY)
            )
        GROUP BY
            cs.session_id,
            cs.title,
            cs.created_at,
            cs.updated_at
        ORDER BY {sort_column} {sort_direction}
        LIMIT :page_size
        OFFSET :offset
    """)

    with opspilot_engine.connect() as conn:
        rows = conn.execute(
            query,
            {
                "page_size": page_size,
                "offset": offset,
                "search": f"%{search}%" if search else None,
                "date_from": date_from,
                "date_to": date_to
            }
        ).mappings().all()

    return [dict(row) for row in rows]



def get_chat_session_details(session_id):
    """Retrieve one chat session with all its messages."""

    query = text("""
        SELECT
            cs.session_id,
            cs.title,
            cs.created_at,
            cs.updated_at,
            cm.role,
            cm.message,
            cm.created_at AS message_created_at
        FROM chat_sessions cs
        LEFT JOIN chat_messages cm
            ON cm.session_id = cs.session_id
        WHERE cs.session_id = :session_id
        ORDER BY cm.id ASC
    """)

    with opspilot_engine.connect() as conn:
        rows = conn.execute(
            query,
            {"session_id": session_id}
        ).mappings().all()

    if not rows:
        return None

    session = {
        "session_id": rows[0]["session_id"],
        "title": rows[0]["title"],
        "created_at": rows[0]["created_at"],
        "updated_at": rows[0]["updated_at"],
        "messages": []
    }

    for row in rows:
        if row["role"] is not None:
            session["messages"].append({
                "role": row["role"],
                "message": row["message"],
                "created_at": row["message_created_at"]
            })

    return session


def delete_chat_session(session_id):
    """Delete a chat session and its messages."""

    query = text("""
        DELETE FROM chat_sessions
        WHERE session_id = :session_id
    """)

    with opspilot_engine.begin() as conn:
        result = conn.execute(
            query,
            {"session_id": session_id}
        )

    return result.rowcount > 0



def count_chat_sessions(search=None, date_from=None, date_to=None):
    """Count chat sessions matching search and date filters."""

    query = text("""
        SELECT COUNT(*) AS total
        FROM chat_sessions
        WHERE
            (:search IS NULL OR title LIKE :search)
            AND (:date_from IS NULL OR created_at >= :date_from)
            AND (
                :date_to IS NULL
                OR created_at < DATE_ADD(:date_to, INTERVAL 1 DAY)
            )
    """)

    with opspilot_engine.connect() as conn:
        total = conn.execute(
            query,
            {
                "search": f"%{search}%" if search else None,
                "date_from": date_from,
                "date_to": date_to
            }
        ).scalar()

    return total
