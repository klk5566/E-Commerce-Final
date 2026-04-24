import sqlite3
import numpy as np

def get_user_embedding(username):
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    # -----------------------------
    # 1. Total views
    # -----------------------------
    cur.execute("""
        SELECT COUNT(*) FROM behaviour
        WHERE user=? AND action='view'
    """, (username,))
    views = cur.fetchone()[0]

    # -----------------------------
    # 2. Total cart actions
    # -----------------------------
    cur.execute("""
        SELECT COUNT(*) FROM behaviour
        WHERE user=? AND action='cart'
    """, (username,))
    carts = cur.fetchone()[0]

    # -----------------------------
    # 3. Category preference
    # -----------------------------
    cur.execute("""
        SELECT p.category, COUNT(*)
        FROM behaviour b
        JOIN products p ON b.product_id = p.id
        WHERE b.user=? AND b.action='view'
        GROUP BY p.category
    """, (username,))
    
    category_counts = dict(cur.fetchall())

    men_ratio = category_counts.get("men", 0)
    women_ratio = category_counts.get("women", 0)
    kids_ratio = category_counts.get("kids", 0)

    total_category = men_ratio + women_ratio + kids_ratio

    if total_category > 0:
        men_ratio /= total_category
        women_ratio /= total_category
        kids_ratio /= total_category

    # -----------------------------
    # 4. Average viewed price
    # -----------------------------
    cur.execute("""
        SELECT AVG(CAST(p.price AS INT))
        FROM behaviour b
        JOIN products p ON b.product_id = p.id
        WHERE b.user=? AND b.action='view'
    """, (username,))
    
    avg_price = cur.fetchone()[0] or 0

    conn.close()

    # Normalize price (assuming max price ~10000)
    avg_price_norm = avg_price / 10000

    embedding = np.array([
        views,
        carts,
        men_ratio,
        women_ratio,
        kids_ratio,
        avg_price_norm
    ], dtype=float)

    return embedding

def classify_user_from_embedding(embedding):

    views, carts, men_r, women_r, kids_r, price_norm = embedding

    if views == 0:
        return "new"

    if price_norm > 0.6:
        return "premium"

    if carts > views * 0.5:
        return "high_intent"

    if men_r > 0.6:
        return "men_focused"

    if women_r > 0.6:
        return "women_focused"

    return "casual"

def get_user_type(user):
    embedding = get_user_embedding(user)
    return classify_user_from_embedding(embedding)