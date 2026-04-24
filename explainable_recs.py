"""
explainable_recs.py — Explainable Recommendation Engine
Generates human-readable "Why am I seeing this?" reasoning for every product.
Covers: behaviour history, memory preferences, mood/emotion signals, cold start.
"""

import sqlite3
import json
import os
import re
from collections import Counter

DB          = "database.db"
MEMORY_FILE = "user_memory.json"


# ─────────────────────────────────────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _load_memory(username: str) -> dict:
    try:
        with open(MEMORY_FILE) as f:
            return json.load(f).get(username, {})
    except Exception:
        return {}


def _get_behaviour(username: str) -> list[dict]:
    """Return last 30 behaviour rows: [{product_id, action, name, category, colour, fabric}]"""
    try:
        conn = sqlite3.connect(DB)
        cur  = conn.cursor()
        cur.execute("""
            SELECT b.product_id, b.action, p.name, p.category, p.colour, p.fabric
            FROM   behaviour b
            LEFT JOIN products p ON p.id = b.product_id
            WHERE  b.user = ?
            ORDER  BY b.id DESC
            LIMIT  30
        """, (username,))
        rows = cur.fetchall()
        conn.close()
        return [{"product_id": r[0], "action": r[1],
                 "name": r[2], "category": r[3],
                 "colour": r[4], "fabric": r[5]} for r in rows]
    except Exception:
        return []


def _get_cart_items(username: str) -> list[str]:
    try:
        conn = sqlite3.connect(DB)
        cur  = conn.cursor()
        cur.execute("SELECT product_name FROM cart WHERE user=?", (username,))
        rows = cur.fetchall()
        conn.close()
        return [r[0] for r in rows]
    except Exception:
        return []


def _dominant(items: list, top: int = 1) -> list:
    """Return top-N most common non-None items."""
    filtered = [i for i in items if i and str(i).strip()]
    if not filtered:
        return []
    return [x for x, _ in Counter(filtered).most_common(top)]


# ─────────────────────────────────────────────────────────────────────────────
#  CORE: BUILD USER SIGNAL PROFILE
# ─────────────────────────────────────────────────────────────────────────────

def build_user_signals(username: str) -> dict:
    """
    Aggregates all available signals into a structured profile dict.
    This is the single source of truth for explanation generation.
    """
    memory    = _load_memory(username)
    behaviour = _get_behaviour(username)
    cart      = _get_cart_items(username)

    view_rows = [b for b in behaviour if b["action"] == "view"]
    cart_rows = [b for b in behaviour if b["action"] == "add_to_cart"]

    # Frequency signals
    viewed_colours   = _dominant([b["colour"]   for b in view_rows], 3)
    viewed_cats      = _dominant([b["category"] for b in view_rows], 3)
    viewed_fabrics   = _dominant([b["fabric"]   for b in view_rows], 2)
    carted_colours   = _dominant([b["colour"]   for b in cart_rows], 2)
    carted_cats      = _dominant([b["category"] for b in cart_rows], 2)

    # View counts per product (repeat views = strong signal)
    pid_counts = Counter(b["product_id"] for b in view_rows)
    repeat_viewed = {pid: cnt for pid, cnt in pid_counts.items() if cnt >= 2}

    return {
        "username":        username,
        "memory":          memory,
        "total_views":     len(view_rows),
        "total_actions":   len(behaviour),
        "viewed_colours":  viewed_colours,
        "viewed_cats":     viewed_cats,
        "viewed_fabrics":  viewed_fabrics,
        "carted_colours":  carted_colours,
        "carted_cats":     carted_cats,
        "repeat_viewed":   repeat_viewed,     # {product_id: view_count}
        "cart_names":      cart,
        "is_new_user":     len(behaviour) == 0,
        "is_casual_user":  0 < len(behaviour) < 5,
    }


# ─────────────────────────────────────────────────────────────────────────────
#  CORE: GENERATE "WHY" FOR ONE PRODUCT
# ─────────────────────────────────────────────────────────────────────────────

def explain_product(product: dict, signals: dict, mood_context: str = "") -> str:
    """
    Returns a short, natural-language reason string for why this product
    is recommended to this user.  Always returns something — never empty.

    product  : dict with keys id, name, category, colour, fabric, price
    signals  : output of build_user_signals()
    mood_context : optional string like "party", "sad", "wedding" etc.
    """
    reasons = []

    p_colour   = str(product.get("colour",   "") or "").lower().strip()
    p_cat      = str(product.get("category", "") or "").lower().strip()
    p_fabric   = str(product.get("fabric",   "") or "").lower().strip()
    p_price    = product.get("price", 0)

    memory         = signals["memory"]
    viewed_colours = [c.lower() for c in signals["viewed_colours"]]
    viewed_cats    = [c.lower() for c in signals["viewed_cats"]]
    viewed_fabrics = [f.lower() for f in signals["viewed_fabrics"]]
    carted_colours = [c.lower() for c in signals["carted_colours"]]
    carted_cats    = [c.lower() for c in signals["carted_cats"]]
    repeat_viewed  = signals["repeat_viewed"]

    # ── 1. MOOD / OCCASION CONTEXT ────────────────────────────────────────────
    if mood_context:
        mood_map = {
            "party":    f"You searched for party looks — bright & bold picks like this fit perfectly.",
            "wedding":  f"You're shopping for a wedding — traditional pieces are highlighted for you.",
            "sad":      f"You seemed to want something comforting — soft fabrics are prioritised.",
            "happy":    f"You're in a great mood — we picked vibrant colours to match your energy.",
            "office":   f"You searched for office/work looks — formal styles like this are surfaced.",
            "gym":      f"You want activewear — breathable, sporty pieces like this are a match.",
            "casual":   f"You're after a casual look — relaxed fits like this are highlighted.",
            "festival": f"Festival vibes detected — festive, colourful pieces are shown first.",
            "date":     f"Date-night search detected — stylish, sharp pieces like this are picked.",
        }
        for key, msg in mood_map.items():
            if key in mood_context.lower():
                reasons.append(msg)
                break

    # ── 2. REPEAT VIEW SIGNAL (strong) ────────────────────────────────────────
    pid = product.get("id")
    if pid and pid in repeat_viewed:
        cnt = repeat_viewed[pid]
        reasons.append(
            f"You've viewed this product {cnt} times — clearly it caught your eye."
        )

    # ── 3. CARTED COLOUR MATCH ────────────────────────────────────────────────
    if p_colour and p_colour in carted_colours:
        reasons.append(
            f"You added {p_colour} items to your cart before — this matches your preference."
        )

    # ── 4. CARTED CATEGORY MATCH ──────────────────────────────────────────────
    elif p_cat and any(p_cat in cc or cc in p_cat for cc in carted_cats):
        reasons.append(
            f"You've carted {carted_cats[0]} before — this is a similar style."
        )

    # ── 5. VIEWED COLOUR MATCH ────────────────────────────────────────────────
    if p_colour and p_colour in viewed_colours:
        freq = viewed_colours.index(p_colour) + 1
        label = {1: "most", 2: "second most", 3: "third most"}.get(freq, "frequently")
        reasons.append(
            f"You browse {p_colour} items {label} often — this fits your colour taste."
        )

    # ── 6. VIEWED CATEGORY MATCH ──────────────────────────────────────────────
    if p_cat and any(p_cat in vc or vc in p_cat for vc in viewed_cats):
        reasons.append(
            f"You frequently browse {p_cat} — this is in your top explored categories."
        )

    # ── 7. FABRIC PREFERENCE ──────────────────────────────────────────────────
    if p_fabric and p_fabric in viewed_fabrics:
        reasons.append(
            f"You tend to explore {p_fabric} products — this matches your fabric preference."
        )

    # ── 8. MEMORY COLOUR ──────────────────────────────────────────────────────
    mem_colour = str(memory.get("colour", "") or "").lower()
    if p_colour and mem_colour and mem_colour in p_colour:
        reasons.append(
            f"You've told us you prefer {mem_colour} — this is a direct match."
        )

    # ── 9. MEMORY CATEGORY ────────────────────────────────────────────────────
    mem_cat = str(memory.get("category", "") or "").lower()
    if p_cat and mem_cat and (mem_cat in p_cat or p_cat in mem_cat):
        reasons.append(
            f"Your saved preference is {mem_cat} — this fits right in."
        )

    # ── 10. MEMORY PRICE BUDGET ───────────────────────────────────────────────
    mem_price = memory.get("max_price")
    if mem_price and p_price:
        try:
            if int(p_price) <= int(mem_price):
                reasons.append(
                    f"This is within your ₹{mem_price} budget — great value pick."
                )
        except (ValueError, TypeError):
            pass

    # ── 11. GENDER ────────────────────────────────────────────────────────────
    mem_gender = str(memory.get("gender", "") or "").lower()
    if mem_gender and mem_gender in p_cat:
        reasons.append(
            f"Matched to your {mem_gender}'s section preference."
        )

    # ── 12. NEW USER FALLBACK ─────────────────────────────────────────────────
    if not reasons:
        if signals["is_new_user"]:
            reasons.append(
                "Trending pick for new shoppers — highly rated by similar users."
            )
        elif signals["total_views"] < 5:
            reasons.append(
                "Popular product — shown while we learn more about your taste."
            )
        else:
            reasons.append(
                "Picked by our recommendation engine based on your overall activity."
            )

    # Return top 2 reasons joined, to keep UI clean
    return "  •  ".join(reasons[:2])


# ─────────────────────────────────────────────────────────────────────────────
#  PUBLIC API: recommend with explanations
# ─────────────────────────────────────────────────────────────────────────────

def recommend_with_explanations(username: str,
                                  mood_context: str = "",
                                  limit: int = 6) -> list[dict]:
    """
    Returns up to `limit` products, each with an added `why` field.
    Falls back gracefully if deep_recommend or DB fails.
    """
    signals = build_user_signals(username)

    # ── Fetch candidate products ──────────────────────────────────────────────
    products = []

    # Try deep AI recs first
    try:
        from deep_recommend import deep_ai_recommend
        rows = deep_ai_recommend(username)
        if rows:
            products = [
                {"id": r[0], "name": str(r[1]).strip(),
                 "price": r[2], "image": r[3] if len(r) > 3 else "",
                 "category": r[4] if len(r) > 4 else "",
                 "colour": r[5] if len(r) > 5 else "",
                 "fabric": r[6] if len(r) > 6 else ""}
                for r in rows
            ]
    except Exception:
        pass

    # Fallback: cluster recs
    if not products:
        try:
            from clustering import recommend_from_cluster
            rows = recommend_from_cluster(username)
            if rows:
                products = [
                    {"id": r[0], "name": str(r[1]).strip(),
                     "price": r[2], "image": r[3] if len(r) > 3 else "",
                     "category": r[4] if len(r) > 4 else "",
                     "colour": r[5] if len(r) > 5 else "",
                     "fabric": r[6] if len(r) > 6 else ""}
                    for r in rows
                ]
        except Exception:
            pass

    # Last fallback: random from DB
    if not products:
        try:
            conn = sqlite3.connect(DB)
            cur  = conn.cursor()
            cur.execute(
                "SELECT id,name,price,image,category,colour,fabric "
                "FROM products ORDER BY RANDOM() LIMIT ?", (limit,)
            )
            rows = cur.fetchall()
            conn.close()
            products = [
                {"id": r[0], "name": str(r[1]).strip(), "price": r[2],
                 "image": r[3], "category": r[4], "colour": r[5], "fabric": r[6]}
                for r in rows
            ]
        except Exception:
            return []

    # ── Attach explanations ───────────────────────────────────────────────────
    for p in products[:limit]:
        p["why"] = explain_product(p, signals, mood_context)

    return products[:limit]


# ─────────────────────────────────────────────────────────────────────────────
#  MOOD-BASED RECS WITH VISIBLE REASONING
# ─────────────────────────────────────────────────────────────────────────────

# Maps mood keywords → search query + explanation header
MOOD_PROFILES = {
    "party":    ("bright party",    "🎉 Party-ready picks",   "You searched for party — bold, vibrant styles are front and centre."),
    "wedding":  ("wedding festive", "💍 Wedding collection",  "Wedding vibes detected — traditional & elegant pieces selected."),
    "sad":      ("cotton comfort",  "🤗 Comfort picks",       "Soft cotton & comforting styles — for when you need a mood lift."),
    "happy":    ("bright colourful","✨ Bright & joyful",      "Your happy energy called for bright, expressive colours."),
    "excited":  ("bright bold",     "🔥 Bold picks",          "Excited energy — bold standout pieces matched to your vibe."),
    "office":   ("formal shirt",    "💼 Office-ready",        "Work mode on — clean, formal styles surfaced for you."),
    "gym":      ("sports",          "💪 Activewear",          "Gym session ahead — breathable, functional picks ready."),
    "casual":   ("casual",          "😎 Casual vibes",        "Laid-back search — relaxed, everyday styles highlighted."),
    "festival": ("festive saree",   "🪔 Festival collection", "Festival season — vibrant traditional pieces pulled up for you."),
    "date":     ("stylish dress",   "❤️ Date-night looks",    "Date night vibes — sharp, stylish pieces selected."),
    "nervous":  ("formal",          "🎯 Sharp & confident",   "Feeling nervous? Power dressing — sharp formal picks to boost confidence."),
    "romantic": ("party dress",     "🌹 Romantic looks",      "Romantic mood — soft, elegant styles for the occasion."),
}


def get_mood_recs(mood_key: str, username: str, gender: str = None) -> dict:
    """
    Returns {header, reasoning_sentence, products_with_why}
    for a detected mood/occasion.
    """
    from tools import search_products

    profile = MOOD_PROFILES.get(mood_key, ("", "✨ Picked for your mood", "Based on your search vibe."))
    query, header, reasoning = profile

    result = search_products(query=query, gender=gender)
    products = result.get("products", [])[:6]

    signals = build_user_signals(username)
    for p in products:
        p["why"] = explain_product(p, signals, mood_context=mood_key)

    return {
        "header":    header,
        "reasoning": reasoning,
        "products":  products,
    }