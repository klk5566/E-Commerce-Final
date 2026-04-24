import pandas as pd
import sqlite3
import random

# LOAD BIG CLUSTERED DATASET
bigdata = pd.read_csv("clustered_users.csv")
print("AI Recommendation system loaded with", len(bigdata), "users")

# ─────────────────────────────────────────────────────────
#  GENDER INFERENCE  (much stricter keyword set)
# ─────────────────────────────────────────────────────────
WOMEN_KEYWORDS = [
    "women", "woman", "female", "girls", "girl", "ladies", "lady",
    "saree", "sari", "lehenga", "dupatta", "churidar", "salwar",
    "kurti", "anarkali", "gown", "frock", "blouse", "skirt",
    "feminine", "womens", "her", "she"
]

MEN_KEYWORDS = [
    "men", "man", "male", "boys", "boy", "gents", "gentleman",
    "mens", "his", "him", "guys", "guy",
    "trouser", "blazer", "polo", "chinos",
    "formal shirt", "kurta pajama"
]

KIDS_KEYWORDS = [
    "kids", "children", "child", "baby", "infant",
    "toddler", "boys kids", "girls kids", "junior"
]

def infer_product_gender(name, category):
    """
    Returns 'women' | 'men' | 'kids' | None (neutral/unisex).
    Checks name AND category, case-insensitive.
    """
    text = (name + " " + category).lower()

    for kw in KIDS_KEYWORDS:
        if kw in text:
            return "kids"

    for kw in WOMEN_KEYWORDS:
        if kw in text:
            return "women"

    for kw in MEN_KEYWORDS:
        if kw in text:
            return "men"

    return None   # treat as unisex — shown to everyone


# ─────────────────────────────────────────────────────────
#  CLUSTER LOGIC
# ─────────────────────────────────────────────────────────
def get_similar_users(cluster_id):
    users = bigdata[bigdata["cluster"] == cluster_id]
    return users["visitorid"].sample(min(50, len(users))).tolist()


def get_current_user_cluster(username):
    conn = sqlite3.connect("database.db")
    cur  = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM behaviour WHERE user=? AND action='cart'", (username,))
    cart  = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM behaviour WHERE user=? AND action='view'", (username,))
    views = cur.fetchone()[0]
    conn.close()

    if views > 10 and cart > 3:
        return 0
    elif views > 5:
        return 1
    else:
        return 2


# ─────────────────────────────────────────────────────────
#  MAIN RECOMMENDER  (now accepts optional filters)
# ─────────────────────────────────────────────────────────
def deep_ai_recommend(username, filters=None):
    """
    filters (dict, optional):
        gender     – 'men' | 'women' | 'kids'
        categories – list of category strings  e.g. ['dress', 'saree']
        budget     – int max price
        colour     – str
        fabric     – str
        style      – str
    """
    filters = filters or {}

    cluster          = get_current_user_cluster(username)
    similar_visitors = get_similar_users(cluster)

    conn = sqlite3.connect("database.db")
    cur  = conn.cursor()

    # ── map cluster visitor ids → real usernames in behaviour table ──
    cur.execute("SELECT DISTINCT user FROM behaviour")
    all_users = [r[0] for r in cur.fetchall()]

    matched_users = [u for u in all_users
                     if (hash(u) % 1407580) in similar_visitors]

    # ── fetch candidate product ids from similar users ───────────────
    if matched_users:
        q_marks = ",".join("?" * len(matched_users))
        cur.execute(
            f"SELECT DISTINCT product_id FROM behaviour "
            f"WHERE user IN ({q_marks}) ORDER BY RANDOM() LIMIT 50",
            matched_users
        )
        candidate_ids = [r[0] for r in cur.fetchall()]
    else:
        candidate_ids = []

    # ── fetch all candidate products (or random fallback) ────────────
    if candidate_ids:
        ph = ",".join("?" * len(candidate_ids))
        cur.execute(f"SELECT * FROM products WHERE id IN ({ph})", candidate_ids)
    else:
        cur.execute("SELECT * FROM products ORDER BY RANDOM() LIMIT 30")

    all_products = cur.fetchall()
    conn.close()

    # ── STRICT FILTERING ─────────────────────────────────────────────
    # Column order: id(0) name(1) price(2) image(3) category(4) fabric(5) colour(6) description(7)

    gender_filter = filters.get("gender")
    cat_filter    = [c.lower() for c in filters.get("categories", [])]
    budget        = filters.get("budget")
    colour        = filters.get("colour", "").lower()
    fabric        = filters.get("fabric", "").lower()

    filtered = []

    for p in all_products:
        p_name     = p[1].lower()
        p_price    = p[2]
        p_category = p[4].lower() if p[4] else ""
        p_fabric   = p[5].lower() if p[5] else ""
        p_colour   = p[6].lower() if p[6] else ""
        p_gender   = infer_product_gender(p[1], p[4] or "")

        # ── 1. GENDER FILTER (strict) ──────────────────────────────
        if gender_filter:
            if p_gender is not None and p_gender != gender_filter:
                continue   # skip products explicitly tagged for a different gender

        # ── 2. CATEGORY FILTER ────────────────────────────────────
        if cat_filter:
            match = any(cat in p_category or cat in p_name for cat in cat_filter)
            if not match:
                continue

        # ── 3. BUDGET FILTER ──────────────────────────────────────
        if budget:
            try:
                if int(p_price) > budget:
                    continue
            except (ValueError, TypeError):
                pass

        # ── 4. COLOUR FILTER ──────────────────────────────────────
        if colour and colour not in p_colour:
            continue

        # ── 5. FABRIC FILTER ──────────────────────────────────────
        if fabric and fabric not in p_fabric:
            continue

        filtered.append(p)

    # ── if filters killed everything, relax to gender-only ──────────
    if not filtered and gender_filter:
        filtered = [
            p for p in all_products
            if infer_product_gender(p[1], p[4] or "") in (gender_filter, None)
        ]

    # ── final fallback: return random products ───────────────────────
    if not filtered:
        conn2 = sqlite3.connect("database.db")
        cur2  = conn2.cursor()
        cur2.execute("SELECT * FROM products ORDER BY RANDOM() LIMIT 6")
        filtered = cur2.fetchall()
        conn2.close()

    random.shuffle(filtered)
    return filtered[:6]
