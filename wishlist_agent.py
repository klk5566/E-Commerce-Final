"""
wishlist_agent.py — Saves user product requirements and matches them
when new products are added. Uses 80%+ matching threshold.
Auto-adds to cart with explanation. Sends rich notifications to chatbot.
"""
import sqlite3
import json
from datetime import datetime

DB = "database.db"


def init_wishlist_tables():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS wishlists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            requirements TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            fulfilled INTEGER DEFAULT 0
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS wishlist_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            wishlist_id INTEGER NOT NULL,
            match_score REAL DEFAULT 0,
            match_explanation TEXT DEFAULT '',
            seen INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Add columns if they don't exist (safe migration)
    try:
        cur.execute("ALTER TABLE wishlist_notifications ADD COLUMN match_score REAL DEFAULT 0")
    except Exception:
        pass
    try:
        cur.execute("ALTER TABLE wishlist_notifications ADD COLUMN match_explanation TEXT DEFAULT ''")
    except Exception:
        pass
    conn.commit()
    conn.close()


def save_wishlist(username: str, requirements: dict) -> str:
    """Save a user's product requirements when no match is found."""
    try:
        # Filter out empty/None values and the 'query' key
        clean_req = {k: v for k, v in requirements.items()
                     if k != "query" and v is not None and str(v).strip() != ""}

        if not clean_req:
            print(f"⚠️ No requirements extracted from: {requirements}")
            return "Please provide more specific requirements (colour, fabric, category, gender, max price, etc.)"

        print(f"💾 Saving wishlist for {username}: {clean_req}")

        conn = sqlite3.connect(DB)
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO wishlists (username, requirements) VALUES (?, ?)",
            (username, json.dumps(clean_req))
        )
        conn.commit()
        wishlist_id = cur.lastrowid
        conn.close()

        print(f"✅ Wishlist saved successfully with ID {wishlist_id}")

        parts = []
        if clean_req.get("colour"):    parts.append(clean_req["colour"])
        if clean_req.get("fabric"):    parts.append(clean_req["fabric"])
        if clean_req.get("category"):  parts.append(clean_req["category"])
        if clean_req.get("gender"):    parts.append(f"for {clean_req['gender']}")
        if clean_req.get("max_price"): parts.append(f"under ₹{clean_req['max_price']}")

        desc = " ".join(parts) if parts else "your requirements"

        return (
            f"🔔 Wishlist saved successfully!\n\n"
            f"📋 Requirements: **{desc}**\n\n"
            f"I'll automatically add matching products (80%+ match) to your cart "
            f"and notify you the next time you open the chatbot. 🛍️"
        )
    except Exception as e:
        print(f"❌ Error saving wishlist: {e}")
        import traceback
        traceback.print_exc()
        return f"Error saving wishlist: {e}"


def _product_gender(name: str, category: str) -> str:
    """Simple helper to detect gender from product name/category."""
    text = (name + " " + category).lower()
    if any(w in text for w in ["women", "woman", "lady", "girl", "saree", "lehenga",
                                "kurti", "anarkali", "salwar", "churidar", "blouse"]):
        return "women"
    elif any(w in text for w in ["men", "man", "gent", "boy", "shirt", "kurta",
                                  "trouser", "blazer", "polo"]):
        return "men"
    elif any(w in text for w in ["kids", "child", "baby", "infant", "junior", "toddler"]):
        return "kids"
    return "unisex"


def _calculate_match_score(product: dict, requirements: dict) -> tuple[float, list[str]]:
    """
    Calculate how well a product matches the user's requirements.
    Returns (score_percentage, list_of_match_reasons).
    
    Scoring weights:
      category  → 30 pts
      colour    → 25 pts
      fabric    → 20 pts
      gender    → 15 pts
      max_price → 10 pts
    Total possible = 100 pts
    """
    product_text = " ".join([
        str(product.get("name", "")),
        str(product.get("category", "")),
        str(product.get("fabric", "")),
        str(product.get("colour", "")),
    ]).lower()

    # Only count criteria that the user actually specified
    active_criteria = {k: v for k, v in requirements.items()
                       if k not in ("query",) and v is not None and str(v).strip() != ""}

    if not active_criteria:
        return 0.0, []

    # Weight map
    weight_map = {
        "category":  30,
        "colour":    25,
        "fabric":    20,
        "gender":    15,
        "max_price": 10,
    }

    # Calculate max possible score for specified criteria
    max_score = sum(weight_map.get(k, 5) for k in active_criteria)
    earned    = 0
    reasons   = []

    if "category" in active_criteria:
        cat_req = str(active_criteria["category"]).lower()
        if (cat_req in product_text or
                cat_req in str(product.get("name", "")).lower()):
            earned += weight_map["category"]
            reasons.append(f"Category matches ({active_criteria['category']})")

    if "colour" in active_criteria:
        col_req = str(active_criteria["colour"]).lower()
        if col_req in str(product.get("colour", "")).lower() or col_req in product_text:
            earned += weight_map["colour"]
            reasons.append(f"Colour matches ({active_criteria['colour']})")

    if "fabric" in active_criteria:
        fab_req = str(active_criteria["fabric"]).lower()
        if fab_req in str(product.get("fabric", "")).lower() or fab_req in product_text:
            earned += weight_map["fabric"]
            reasons.append(f"Fabric matches ({active_criteria['fabric']})")

    if "gender" in active_criteria:
        pg = _product_gender(
            str(product.get("name", "")),
            str(product.get("category", ""))
        )
        req_gender = str(active_criteria["gender"]).lower()
        if pg == req_gender or pg == "unisex":
            earned += weight_map["gender"]
            reasons.append(f"Gender matches ({active_criteria['gender']})")

    if "max_price" in active_criteria:
        try:
            product_price = int(str(product.get("price", 999999)).replace("₹", "").strip())
            max_p         = int(active_criteria["max_price"])
            if product_price <= max_p:
                earned += weight_map["max_price"]
                reasons.append(f"Within budget (₹{product_price} ≤ ₹{max_p})")
        except Exception:
            pass

    score_pct = (earned / max_score * 100) if max_score > 0 else 0
    return round(score_pct, 1), reasons


def match_product_to_wishlists(product: dict):
    """
    Called when admin adds a new product.
    Matches against all unfulfilled wishlists using 80%+ threshold.
    Auto-adds matching products to cart with explanation.
    Returns list of matched usernames.
    """
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("SELECT id, username, requirements FROM wishlists WHERE fulfilled = 0")
    wishlists = cur.fetchall()

    matched = []

    for wid, username, req_json in wishlists:
        try:
            req = json.loads(req_json)
        except Exception:
            continue

        score, reasons = _calculate_match_score(product, req)

        if score >= 80.0:
            explanation = _build_explanation(product, req, score, reasons)

            # Save notification with explanation
            cur.execute(
                "INSERT INTO wishlist_notifications "
                "(username, product_id, wishlist_id, match_score, match_explanation) "
                "VALUES (?,?,?,?,?)",
                (username, product["id"], wid, score, explanation)
            )

            # Mark wishlist as fulfilled
            cur.execute("UPDATE wishlists SET fulfilled=1 WHERE id=?", (wid,))

            # Auto-add to cart
            cur.execute(
                "INSERT INTO cart (user, product_name, price, image) VALUES (?,?,?,?)",
                (username, product["name"], product["price"], product.get("image", ""))
            )

            matched.append(username)
            print(f"✅ Wishlist match: '{product['name']}' → {username} "
                  f"(score: {score}%)")

    conn.commit()
    conn.close()
    return matched


def _build_explanation(product: dict, requirements: dict,
                        score: float, reasons: list) -> str:
    """Build a human-readable explanation of why the agent added this to cart."""
    req_parts = []
    if requirements.get("colour"):    req_parts.append(requirements["colour"])
    if requirements.get("fabric"):    req_parts.append(requirements["fabric"])
    if requirements.get("category"):  req_parts.append(requirements["category"])
    if requirements.get("gender"):    req_parts.append(f"for {requirements['gender']}")
    if requirements.get("max_price"): req_parts.append(f"under ₹{requirements['max_price']}")

    req_desc = " ".join(req_parts) if req_parts else "your saved requirements"
    reasons_text = " • ".join(reasons) if reasons else "matched your saved requirements"

    return (
        f"You asked for: {req_desc} | "
        f"Match: {score}% | "
        f"Why: {reasons_text}"
    )


def get_pending_notifications(username: str) -> list:
    """Returns unseen notifications for the user, with match explanation."""
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("""
        SELECT wn.id, wn.product_id, p.name, p.price, p.image,
               p.category, p.fabric, p.colour,
               wn.match_score, wn.match_explanation
        FROM wishlist_notifications wn
        JOIN products p ON p.id = wn.product_id
        WHERE wn.username = ? AND wn.seen = 0
        ORDER BY wn.created_at DESC
    """, (username,))
    rows = cur.fetchall()
    conn.close()

    results = []
    for row in rows:
        results.append({
            "notification_id":   row[0],
            "id":                row[1],
            "name":              row[2],
            "price":             row[3],
            "image":             row[4],
            "category":          row[5],
            "fabric":            row[6],
            "colour":            row[7],
            "match_score":       row[8] or 0,
            "match_explanation": row[9] or "",
        })
    return results


def mark_notifications_seen(username: str):
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute(
        "UPDATE wishlist_notifications SET seen=1 WHERE username=?",
        (username,)
    )
    conn.commit()
    conn.close()


def get_user_wishlists(username: str) -> list:
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute(
        "SELECT requirements, fulfilled, created_at FROM wishlists "
        "WHERE username=? ORDER BY id DESC",
        (username,)
    )
    rows = cur.fetchall()
    conn.close()

    results = []
    for r in rows:
        try:
            req = json.loads(r[0])
        except Exception:
            req = {}
        results.append({
            "requirements": req,
            "fulfilled":    r[1],
            "created_at":   r[2],
        })
    return results