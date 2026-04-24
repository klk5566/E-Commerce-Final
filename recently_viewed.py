"""
recently_viewed.py — Recently viewed products memory
-----------------------------------------------------
Tracks which product pages a user visits.
Stores last 10 viewed products per user in SQLite.
Agent can surface them on request.
"""

import sqlite3

DB = "database.db"


# ─────────────────────────────────────────────────────────────────────────────
#  DB SETUP — call once at app startup
# ─────────────────────────────────────────────────────────────────────────────
def init_recently_viewed():
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS recently_viewed (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            username   TEXT    NOT NULL,
            product_id INTEGER NOT NULL,
            viewed_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
        )
    """)
    conn.commit()
    conn.close()


# ─────────────────────────────────────────────────────────────────────────────
#  TRACK a product view (call from product_page route)
# ─────────────────────────────────────────────────────────────────────────────
def track_view(username: str, product_id: int):
    """
    Record that username viewed product_id.
    Keeps only the latest 10 unique products per user.
    """
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()

    # Remove old entry for same product (to re-insert as most recent)
    cur.execute("""
        DELETE FROM recently_viewed
        WHERE username = ? AND product_id = ?
    """, (username, int(product_id)))

    # Insert fresh entry
    cur.execute("""
        INSERT INTO recently_viewed (username, product_id)
        VALUES (?, ?)
    """, (username, int(product_id)))

    # Keep only last 10 per user
    cur.execute("""
        DELETE FROM recently_viewed
        WHERE username = ?
          AND id NOT IN (
              SELECT id FROM recently_viewed
              WHERE username = ?
              ORDER BY id DESC
              LIMIT 10
          )
    """, (username, username))

    conn.commit()
    conn.close()


# ─────────────────────────────────────────────────────────────────────────────
#  GET recently viewed products for a user
# ─────────────────────────────────────────────────────────────────────────────
def get_recently_viewed(username: str, limit: int = 6) -> list:
    """
    Returns list of product dicts the user viewed recently, newest first.
    """
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("""
        SELECT p.id, p.name, p.price, p.image, p.category, p.fabric, p.colour,
               rv.viewed_at
        FROM recently_viewed rv
        JOIN products p ON p.id = rv.product_id
        WHERE rv.username = ?
        ORDER BY rv.id DESC
        LIMIT ?
    """, (username, limit))
    rows = cur.fetchall()
    conn.close()

    return [
        {
            "id":        r[0],
            "name":      str(r[1] or "").strip(),
            "price":     r[2],
            "image":     str(r[3] or ""),
            "category":  str(r[4] or ""),
            "fabric":    str(r[5] or ""),
            "colour":    str(r[6] or ""),
            "viewed_at": str(r[7] or ""),
        }
        for r in rows
    ]


# ─────────────────────────────────────────────────────────────────────────────
#  CLEAR history for a user
# ─────────────────────────────────────────────────────────────────────────────
def clear_recently_viewed(username: str):
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("DELETE FROM recently_viewed WHERE username = ?", (username,))
    conn.commit()
    conn.close()