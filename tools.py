"""
tools.py — All shopping agent tools
Pure SQLite search — no FAISS dependency.
Includes: search, cart, checkout, compare, recommend, coupons
"""

import sqlite3
import re

DB = "database.db"

# ── Women / Men / Kids keyword lists ─────────────────────────────────────────
_W = ["women","woman","girl","girls","ladies","lady","female",
      "saree","sari","kurti","lehenga","anarkali","salwar",
      "churidar","dupatta","blouse","skirt"]
_M = ["men","man","male","gents","boys","boy","trouser","blazer","polo"]
_K = ["kids","child","children","baby","infant","toddler","junior"]


def _product_gender(name: str, category: str) -> str:
    text = (str(name or "") + " " + str(category or "")).lower()
    for k in _K:
        if k in text: return "kids"
    for k in _W:
        if k in text: return "women"
    for k in _M:
        if k in text: return "men"
    return "unisex"


def _fetch_all():
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute(
        "SELECT id,name,price,image,category,fabric,colour "
        "FROM products ORDER BY id DESC"
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def _searchable(p) -> str:
    return " ".join([
        str(p[1] or ""), str(p[4] or ""),
        str(p[5] or ""), str(p[6] or ""),
    ]).lower()


def _row_dict(p, price_val=None):
    return {
        "id":       p[0],
        "name":     str(p[1] or "").strip(),
        "price":    price_val if price_val is not None else p[2],
        "image":    str(p[3] or ""),
        "category": str(p[4] or "").strip(),
        "fabric":   str(p[5] or "").strip(),
        "colour":   str(p[6] or "").strip(),
    }


# ─────────────────────────────────────────────────────────────────────────────
#  1. SEARCH PRODUCTS
# ─────────────────────────────────────────────────────────────────────────────
def search_products(query: str = "", gender=None, category=None,
                    max_price=None, colour=None, fabric=None):
    all_rows = _fetch_all()

    # Stop words to exclude from keyword matching
    stop = {"for","the","and","with","in","of","a","an","is","are",
            "this","that","to","from","by","on","at","be","or","me",
            "show","need","want","give","find","search","looking","some",
            "women","woman","girl","girls","ladies","lady","female",
            "men","man","boys","boy","gents","male",
            "kids","child","children","baby"}

    words = [w for w in re.split(r"\s+", query.lower().strip())
             if len(w) >= 2 and w not in stop]

    if words:
        candidates = [p for p in all_rows
                      if any(w in _searchable(p) for w in words)]
    else:
        candidates = all_rows

    results = []
    for p in candidates:
        pid, name, price, image, cat, fab, col = p

        try:
            price_val = int(price)
        except (ValueError, TypeError):
            continue

        if max_price:
            try:
                if price_val > int(max_price): continue
            except Exception:
                pass

        if gender:
            pg = _product_gender(name, cat)
            if pg != "unisex" and pg != gender.lower():
                continue

        if category:
            cq = category.lower()
            if cq not in str(cat or "").lower() and \
               cq not in str(name or "").lower():
                continue

        if colour:
            if colour.lower() not in str(col or "").lower():
                continue

        if fabric:
            if fabric.lower() not in str(fab or "").lower():
                continue

        results.append(_row_dict(p, price_val))

    return {"products": results, "count": len(results)}


# ─────────────────────────────────────────────────────────────────────────────
#  2. GET PRODUCT DETAILS
# ─────────────────────────────────────────────────────────────────────────────
def get_product_details(product_id: int):
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    try:
        cur.execute(
            "SELECT id,name,price,image,category,fabric,colour,description "
            "FROM products WHERE id=?", (int(product_id),)
        )
        row = cur.fetchone()
    except Exception:
        cur.execute(
            "SELECT id,name,price,image,category,fabric,colour "
            "FROM products WHERE id=?", (int(product_id),)
        )
        row = cur.fetchone()
        if row: row = row + ("No description.",)
    conn.close()

    if not row:
        return {"error": f"No product found with ID {product_id}"}
    return {
        "id": row[0], "name": str(row[1] or "").strip(),
        "price": row[2], "image": str(row[3] or ""),
        "category": str(row[4] or ""), "fabric": str(row[5] or ""),
        "colour": str(row[6] or ""),
        "description": str(row[7]) if len(row) > 7 else "No description."
    }


# ─────────────────────────────────────────────────────────────────────────────
#  3. ADD TO CART
# ─────────────────────────────────────────────────────────────────────────────
def add_to_cart(product_id: int, username: str):
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("SELECT id,name,price,image FROM products WHERE id=?",
                (int(product_id),))
    product = cur.fetchone()

    if not product:
        conn.close()
        return {"error": f"❌ Product ID {product_id} not found. "
                          "Use an ID from search results."}

    cur.execute(
        "INSERT INTO cart (user,product_name,price,image) VALUES (?,?,?,?)",
        (username, product[1], product[2], product[3])
    )
    conn.commit()
    conn.close()
    return {
        "message": (
            f"✅ '{str(product[1]).strip()}' (₹{product[2]}) added to your cart!\n"
            f"Say 'view cart' to see all items or 'checkout' to order."
        )
    }


# ─────────────────────────────────────────────────────────────────────────────
#  4. VIEW CART
# ─────────────────────────────────────────────────────────────────────────────
def view_cart(username: str):
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("SELECT id,product_name,price FROM cart WHERE user=?", (username,))
    items = cur.fetchall()
    conn.close()

    if not items:
        return {"message": "🛒 Your cart is empty. Search for products to add!"}

    total = 0
    for i in items:
        try: total += int(i[2])
        except: pass

    lines = "\n".join(f"  • {i[1]} — ₹{i[2]} (cart ID: {i[0]})" for i in items)
    return {
        "message": (
            f"🛒 Your Cart:\n{lines}\n\n"
            f"💰 Total: ₹{total}\n\n"
            f"Say 'checkout' to place your order!"
        )
    }


# ─────────────────────────────────────────────────────────────────────────────
#  5. COMPARE PRODUCTS
# ─────────────────────────────────────────────────────────────────────────────
def compare_products(product_id_1: int, product_id_2: int):
    p1 = get_product_details(int(product_id_1))
    p2 = get_product_details(int(product_id_2))
    if "error" in p1: return {"error": p1["error"]}
    if "error" in p2: return {"error": p2["error"]}

    try:
        cheaper = p1["name"] if int(p1["price"]) < int(p2["price"]) else p2["name"]
    except Exception:
        cheaper = "N/A"

    return {
        "comparison": (
            f"📊 <b>Comparison:</b><br><br>"
            f"1️⃣ <b>{p1['name']}</b><br>"
            f"&nbsp;&nbsp;Price: ₹{p1['price']} | {p1['colour']} | {p1['fabric']}<br><br>"
            f"2️⃣ <b>{p2['name']}</b><br>"
            f"&nbsp;&nbsp;Price: ₹{p2['price']} | {p2['colour']} | {p2['fabric']}<br><br>"
            f"💡 Better value: <b>{cheaper}</b>"
        )
    }


# ─────────────────────────────────────────────────────────────────────────────
#  6. RECOMMEND PRODUCTS
# ─────────────────────────────────────────────────────────────────────────────
def recommend_products(username: str):
    try:
        from deep_recommend import deep_ai_recommend
        recs = deep_ai_recommend(username)
        if recs:
            lines = "".join(
                f"<br>  • <b>{r[1].strip()}</b> — ₹{r[2]} &nbsp;<i>(ID: {r[0]})</i>"
                for r in recs
            )
            return {"message": f"⭐ <b>Recommended for you:</b>{lines}<br><br>Say <b>add &lt;ID&gt; to cart</b> to add!"}
    except Exception as e:
        print(f"Recommend error: {e}")

    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("SELECT id,name,price FROM products ORDER BY RANDOM() LIMIT 6")
    rows = cur.fetchall()
    conn.close()

    if not rows:
        return {"message": "No recommendations available right now."}

    lines = "".join(
        f"<br>  • <b>{r[1].strip()}</b> — ₹{r[2]} &nbsp;<i>(ID: {r[0]})</i>"
        for r in rows
    )
    return {"message": f"⭐ <b>You might like:</b>{lines}<br><br>Say <b>add &lt;ID&gt; to cart</b> to add!"}


# ─────────────────────────────────────────────────────────────────────────────
#  7. INITIATE CHECKOUT  (with coupon support)
# ─────────────────────────────────────────────────────────────────────────────
def initiate_checkout(username: str, coupon_code: str = ""):
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("SELECT product_name,price FROM cart WHERE user=?", (username,))
    items = cur.fetchall()
    conn.close()

    if not items:
        return {"message": "🛒 Your cart is empty! Add products before checking out."}

    cart_total = 0
    for i in items:
        try: cart_total += int(i[1])
        except: pass

    lines = "\n".join(f"  • {i[0]} — ₹{i[1]}" for i in items)

    # ── Coupon logic ──────────────────────────────────────────────────────
    coupon_html  = ""
    final_total  = cart_total
    applied_code = ""

    try:
        from coupons import validate_coupon, find_best_coupon

        coupon_result = None
        if coupon_code:
            coupon_result = validate_coupon(coupon_code, username, cart_total)
        else:
            coupon_result = find_best_coupon(username, cart_total)

        if coupon_result and coupon_result["valid"]:
            c            = coupon_result["coupon"]
            discount     = coupon_result["discount"]
            final_total  = coupon_result["final"]
            applied_code = c["code"]
            coupon_html  = (
                f"\n\n🏷️ Coupon <b>{c['code']}</b> applied! ({c['desc']})\n"
                f"  Original : ₹{cart_total}\n"
                f"  Discount : -₹{discount:.0f}\n"
                f"  ─────────────────\n"
                f"  You pay  : ₹{int(final_total)} 🎉"
            )
        elif coupon_result and not coupon_result["valid"] and coupon_code:
            coupon_html = f"\n\n{coupon_result['message']}\n💰 Total: ₹{cart_total}"
        else:
            coupon_html = (
                f"\n\n💰 Total: ₹{cart_total}\n"
                f"💡 Try: apply coupon WELCOME10 — or 'show coupons'"
            )
    except ImportError:
        coupon_html = f"\n\n💰 Total: ₹{cart_total}"

    return {
        "message": (
            f"🛍️ Order Summary:\n{lines}"
            f"{coupon_html}\n\n"
            f"Click the link below to complete your purchase:"
        ),
        "coupon_code": applied_code,
        "final_total": final_total,
    }


# ─────────────────────────────────────────────────────────────────────────────
#  8. APPLY COUPON  (mid-conversation)
# ─────────────────────────────────────────────────────────────────────────────
def apply_coupon_tool(coupon_code: str, username: str) -> dict:
    conn = sqlite3.connect(DB)
    cur  = conn.cursor()
    cur.execute("SELECT SUM(CAST(price AS INTEGER)) FROM cart WHERE user=?", (username,))
    row = cur.fetchone()
    conn.close()

    cart_total = row[0] if row and row[0] else 0
    if cart_total == 0:
        return {"message": "🛒 Your cart is empty. Add products first, then apply a coupon."}

    try:
        from coupons import validate_coupon
        result = validate_coupon(coupon_code, username, cart_total)
    except ImportError:
        return {"message": "⚠️ Coupon system not available. Add coupons.py to your project."}

    if result["valid"]:
        c        = result["coupon"]
        discount = result["discount"]
        final    = result["final"]
        return {
            "message": (
                f"🏷️ Coupon <b>{c['code']}</b> valid!\n\n"
                f"  Cart total : ₹{cart_total}\n"
                f"  Discount   : -₹{discount:.0f} ({c['desc']})\n"
                f"  ─────────────────────────\n"
                f"  You pay    : ₹{int(final)} 🎉\n\n"
                f"Say 'checkout' to place your order with this discount!"
            )
        }
    else:
        return {"message": result["message"]}


# ─────────────────────────────────────────────────────────────────────────────
#  9. SHOW COUPONS
# ─────────────────────────────────────────────────────────────────────────────
def show_coupons_tool() -> dict:
    try:
        from coupons import list_coupons
        coupons = [c for c in list_coupons() if c["active"]]
    except ImportError:
        return {"message": "⚠️ Coupon system not available. Add coupons.py to your project."}

    if not coupons:
        return {"message": "No active coupons right now. Check back soon!"}

    lines = []
    for c in coupons:
        desc     = f"{c['value']:.0f}% off" if c["type"] == "percent" else f"₹{c['value']:.0f} off"
        min_note = f" (min cart ₹{c['min_cart']:.0f})" if c["min_cart"] > 0 else ""
        lines.append(f"  🏷️ <b>{c['code']}</b> — {desc}{min_note}")

    return {
        "message": (
            "🎟️ <b>Available Coupons:</b><br><br>" +
            "<br>".join(lines) +
            "<br><br>Say <b>apply coupon &lt;CODE&gt;</b> to use one!"
        )
    }