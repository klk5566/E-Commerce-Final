"""
agent.py — Agentic shopping assistant
Features: search, cart, checkout, compare, recommend,
          coupons, recently viewed,
          Explainable Recommendations ("Why am I seeing this?")
          Mood-based recs with visible reasoning
          Cold-start onboarding for new users
          Wishlist / Notify-me agent (saves requirements, alerts on new product match)
          Orders history (show my orders → product cards)
Works with or without Groq API key.
"""

import json
import os
import re
import sqlite3

from tools import (
    search_products,
    get_product_details,
    add_to_cart,
    view_cart,
    compare_products,
    recommend_products,
    initiate_checkout,
    apply_coupon_tool,
    show_coupons_tool,
)

# ── GROQ (optional) ───────────────────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
try:
    from groq import Groq
    _groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None
except ImportError:
    _groq_client = None

GROQ_MODEL = "llama-3.1-8b-instant"

# ── MEMORY ────────────────────────────────────────────────────────────────────
MEMORY_FILE = "user_memory.json"
if not os.path.exists(MEMORY_FILE):
    with open(MEMORY_FILE, "w") as f:
        json.dump({}, f)


def _load_memory():
    try:
        with open(MEMORY_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def _save_memory(data):
    try:
        with open(MEMORY_FILE, "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def _update_memory(username: str, query: str):
    memory = _load_memory()
    mem    = memory.setdefault(username, {})
    q      = query.lower()

    for c in ["black","white","blue","red","green","pink","yellow",
               "orange","grey","gray","maroon","navy","brown","purple","teal"]:
        if c in q:
            mem["colour"] = c
            break

    for cat in ["anarkali","lehenga","churidar","salwar","dupatta","tshirt",
                 "t-shirt","kurti","kurta","saree","sari","shirt","jeans",
                 "dress","jacket","trouser","hoodie","blazer"]:
        if cat in q:
            mem["category"] = cat
            break

    m = re.search(r"(?:under|below|max|₹|rs\.?\s*)(\d+)", q)
    if m:
        mem["max_price"] = int(m.group(1))

    if re.search(r"\bwomen\b|\bwoman\b|\bladies\b|\bgirls?\b|\bfemale\b", q):
        mem["gender"] = "women"
    elif re.search(r"\bmen\b|\bman\b|\bgents\b|\bmale\b", q):
        mem["gender"] = "men"
    elif re.search(r"\bkids\b|\bchild\b|\bbaby\b", q):
        mem["gender"] = "kids"

    mem["query_count"] = mem.get("query_count", 0) + 1
    _save_memory(memory)


def _get_memory(username: str) -> dict:
    return _load_memory().get(username, {})


def _save_pending_coupon(username: str, code: str):
    memory = _load_memory()
    mem    = memory.setdefault(username, {})
    mem["pending_coupon"] = code
    _save_memory(memory)


def get_and_clear_pending_coupon(username: str) -> str:
    memory = _load_memory()
    mem    = memory.get(username, {})
    code   = mem.pop("pending_coupon", "")
    _save_memory(memory)
    return code


# ── OCCASION / EMOTION MAPS ──────────────────────────────────────────────────
_OCCASION_MAP = {
    "wedding":   {"gender": None, "category": "saree",  "style": "festive"},
    "pooja":     {"gender": None, "category": "kurti",  "style": "traditional"},
    "puja":      {"gender": None, "category": "kurti",  "style": "traditional"},
    "festival":  {"gender": None, "category": "saree",  "style": "festive"},
    "party":     {"gender": None, "category": None,     "style": "party"},
    "office":    {"gender": None, "category": "shirt",  "style": "formal"},
    "work":      {"gender": None, "category": "shirt",  "style": "formal"},
    "casual":    {"gender": None, "category": None,     "style": "casual"},
    "interview": {"gender": None, "category": "shirt",  "style": "formal"},
    "college":   {"gender": None, "category": None,     "style": "casual"},
    "date":      {"gender": None, "category": "dress",  "style": "party"},
    "gym":       {"gender": None, "category": "tshirt", "style": "sports"},
    "outdoor":   {"gender": None, "category": "tshirt", "style": "casual"},
}

_EMOTION_MAP = {
    "sad":       ("comfort", "cotton"),
    "happy":     ("bright",  None),
    "excited":   ("bright",  None),
    "festive":   ("festive", None),
    "nervous":   ("formal",  None),
    "confident": ("formal",  None),
    "romantic":  ("party",   None),
    "tired":     ("casual",  "cotton"),
    "celebrate": ("bright",  None),
}

_MOOD_KEYWORDS = set(_OCCASION_MAP.keys()) | set(_EMOTION_MAP.keys())


def _detect_occasion(query: str):
    q = query.lower()
    for occasion, params in _OCCASION_MAP.items():
        if occasion in q:
            return occasion, params
    return None, None


def _detect_emotion(query: str):
    q = query.lower()
    for emotion, (style, fabric) in _EMOTION_MAP.items():
        if emotion in q:
            return emotion, style, fabric
    return None, None, None


def _detect_mood_keyword(query: str) -> str | None:
    q = query.lower()
    for kw in _MOOD_KEYWORDS:
        if kw in q:
            return kw
    return None


# ── RESPONSE HELPERS ──────────────────────────────────────────────────────────
def _cards(products, count=None, header=None):
    return {
        "type":     "cards",
        "products": products[:12],
        "count":    count if count is not None else len(products),
        "header":   header,
    }


def _text(msg: str):
    return {"type": "text", "reply": msg}


def _html(msg: str):
    return {"type": "html", "reply": msg}


def _order(msg: str):
    return {"type": "order", "reply": msg}


def _no_results():
    return _text(
        "😔 No matching products found.\n"
        "Try: 'show all products'  or  'saree'  or  'shirt'."
    )


def _format_cards(result: dict, header: str = None):
    products = result.get("products", [])
    if not products:
        return _no_results()
    return _cards(products, result.get("count", len(products)), header)


# ── ORDERS HELPER ─────────────────────────────────────────────────────────────
def _get_orders_as_cards(username: str) -> dict:
    """
    Fetches the user's order history and returns them as
    product-card-style objects so the frontend can render them.
    """
    if username == "guest":
        return _text("⚠️ Please log in to view your orders.")

    try:
        conn = sqlite3.connect("database.db")
        cur  = conn.cursor()
        cur.execute(
            "SELECT id, amount FROM orders WHERE user=? ORDER BY id DESC",
            (username,)
        )
        orders = cur.fetchall()
        conn.close()
    except Exception as e:
        return _text(f"⚠️ Could not fetch orders: {e}")

    if not orders:
        return _text(
            "📦 You haven't placed any orders yet.\n\n"
            "Browse our products and place your first order!"
        )

    # Build order cards list — we use the "cards" type but with order data
    order_cards = []
    for idx, (oid, amount) in enumerate(orders, 1):
        order_cards.append({
            "id":       oid,
            "name":     f"Order #{oid}",
            "price":    amount or "0",
            "image":    "",           # no image for orders
            "category": f"Order #{idx}",
            "fabric":   "",
            "colour":   "",
            "is_order": True,         # flag for frontend
        })

    return {
        "type":     "order_cards",
        "orders":   order_cards,
        "count":    len(order_cards),
        "header":   f"📦 <b>Your Orders</b> — {len(order_cards)} order(s) placed",
    }


# ── INTENT DETECTOR ───────────────────────────────────────────────────────────
def _detect_intent(query: str):
    q = query.lower().strip()

    # checkout
    if any(w in q for w in ["checkout", "pay now", "place order",
                              "complete order", "proceed to checkout",
                              "finish shopping", "buy now"]):
        return "checkout", {}

    # view cart
    if any(w in q for w in ["view cart", "show cart", "my cart",
                              "cart items", "cart summary", "see cart",
                              "open cart", "what's in cart"]):
        return "view_cart", {}

    # ── ORDERS ───────────────────────────────────────────────────────────────
    if any(w in q for w in ["my orders", "show orders", "order history",
                              "past orders", "previous orders",
                              "what did i order", "orders list",
                              "show my orders", "view orders",
                              "my purchases", "purchase history"]):
        return "show_orders", {}

    # add to cart
    if "add" in q and ("cart" in q or "bag" in q):
        m = re.search(r"\b(\d+)\b", query)
        if m:
            return "add_to_cart", {"product_id": int(m.group(1))}
        return "add_to_cart_no_id", {}

    # product details
    if any(w in q for w in ["detail", "tell me about", "describe",
                              "more about", "info about"]):
        m = re.search(r"\b(\d+)\b", query)
        if m:
            return "details", {"product_id": int(m.group(1))}

    # compare
    if "compare" in q:
        nums = re.findall(r"\b(\d+)\b", query)
        if len(nums) >= 2:
            return "compare", {"id1": int(nums[0]), "id2": int(nums[1])}

    # explainable recommend
    if any(w in q for w in ["recommend", "suggest", "surprise me",
                              "personalise", "personalize",
                              "what should i buy", "best products", "top picks",
                              "for me", "my picks", "picked for me",
                              "why am i", "explain my", "show my recs",
                              "my recommendations"]):
        return "recommend_explain", {}

    # show all
    if any(w in q for w in ["show all", "all products", "everything",
                              "list all", "show products",
                              "what do you have", "full list"]):
        return "show_all", {}

    # recently viewed
    if any(w in q for w in ["recently viewed", "recently visited",
                              "what did i look at", "what i viewed",
                              "my history", "browsing history",
                              "show history", "looked at", "viewed today",
                              "show what i", "what have i seen"]):
        return "recently_viewed", {}

    # clear history
    if any(w in q for w in ["clear history", "clear viewed",
                              "delete history", "forget what i viewed",
                              "reset history"]):
        return "clear_history", {}

    # my profile / intelligence
    if any(w in q for w in ["my profile", "my intelligence", "my preference",
                              "what do you know about me", "my stats",
                              "my data", "learned about me"]):
        return "my_profile", {}

    # show coupons
    if any(w in q for w in ["show coupon", "list coupon", "available coupon",
                              "what coupon", "any discount", "promo code",
                              "discount code", "show discount"]):
        return "show_coupons", {}

    # apply coupon
    if any(w in q for w in ["apply", "use coupon", "coupon", "promo", "discount code"]):
        m = re.search(r"\b([A-Z][A-Z0-9]{3,14})\b", query.upper())
        if m:
            candidate = m.group(1)
            stop_words = {"APPLY","COUPON","PROMO","CODE","USE","DISCOUNT",
                          "SHOW","LIST","CHECKOUT","CART","ADD","THE"}
            if candidate not in stop_words and not candidate.isdigit():
                return "apply_coupon", {"code": candidate}

    # ── WISHLIST intents ──────────────────────────────────────────────────────
    if any(w in q for w in ["notify me", "alert me", "save my requirement",
                              "add to wishlist", "save requirement",
                              "let me know when", "inform me when",
                              "when available", "when it's available",
                              "when it is available", "save this",
                              "notify when", "watch for"]):
        return "save_wishlist", {}

    if any(w in q for w in ["my wishlist", "show wishlist", "saved requirements",
                              "my saved", "my alerts", "my notifications",
                              "wishlist items", "what am i watching"]):
        return "show_wishlists", {}

    return "search", {}


# ── RULE-BASED PARAM EXTRACTOR ────────────────────────────────────────────────
def _rule_extract(query: str, memory: dict) -> dict:
    q      = query.lower()
    params = {"query": query}

    if re.search(r"\bwomen\b|\bwoman\b|\bladies\b|\bgirls?\b|\bfemale\b", q):
        params["gender"] = "women"
    elif re.search(r"\bmen\b|\bman\b|\bgents\b|\bmale\b", q):
        params["gender"] = "men"
    elif re.search(r"\bkids\b|\bchild\b|\bbaby\b", q):
        params["gender"] = "kids"

    cat_map = [
        ("anarkali","anarkali"), ("lehenga","lehenga"),
        ("churidar","churidar"), ("salwar","salwar"),
        ("dupatta","dupatta"),   ("tshirts","tshirt"),
        ("tshirt","tshirt"),     ("t-shirt","tshirt"),
        ("kurtis","kurti"),      ("kurti","kurti"),
        ("kurta","kurta"),       ("sarees","saree"),
        ("saree","saree"),       ("sari","saree"),
        ("shirts","shirt"),      ("shirt","shirt"),
        ("jeans","jeans"),       ("dress","dress"),
        ("jacket","jacket"),     ("trouser","trouser"),
        ("hoodie","hoodie"),     ("blazer","blazer"),
    ]
    for kw, cat in cat_map:
        if re.search(rf"\b{kw}\b", q):
            params["category"] = cat
            break

    m = re.search(r"(?:under|below|max|₹|rs\.?\s*)(\d+)", q)
    if m:
        params["max_price"] = int(m.group(1))

    for c in ["black","white","blue","red","green","pink","yellow",
               "orange","grey","gray","maroon","navy","brown","purple","teal"]:
        if c in q:
            params["colour"] = c
            break

    for f in ["cotton","silk","polyester","linen","wool","georgette",
               "chiffon","banarasi","denim","rayon","fleece","nylon"]:
        if f in q:
            params["fabric"] = f
            break

    for k in ("gender","category","colour","fabric","max_price"):
        if k not in params and k in memory:
            params[k] = memory[k]

    return params


# ── GROQ PARAM EXTRACTOR ─────────────────────────────────────────────────────
_GROQ_SYSTEM = """
You are a search parameter extractor for an Indian fashion ecommerce store.
Return ONLY a raw JSON object. No markdown, no explanation.
Fields:
  query      (string, required)
  gender     (string|null — "men", "women", or "kids" only)
  category   (string|null — saree/kurti/kurta/shirt/tshirt/jeans/dress/jacket/trouser/lehenga/anarkali)
  max_price  (integer|null)
  colour     (string|null)
  fabric     (string|null)
"""


def _llm_extract(query: str, memory: dict) -> dict:
    if not _groq_client:
        return _rule_extract(query, memory)
    hint = f"User history: {json.dumps(memory)}\n" if memory else ""
    try:
        resp = _groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": _GROQ_SYSTEM},
                {"role": "user",   "content": f"{hint}User: {query}"},
            ],
            temperature=0.0,
            max_tokens=200,
        )
        raw = resp.choices[0].message.content.strip()
        raw = re.sub(r"```(?:json)?", "", raw).strip().strip("`")
        params = json.loads(raw)
        if not params.get("query"):
            params["query"] = query
        return params
    except Exception as e:
        print(f"Groq error ({e}) — rule fallback")
        return _rule_extract(query, memory)


# ── CLEAR CART AFTER CHECKOUT ─────────────────────────────────────────────────
def _clear_cart_after_checkout(username: str, coupon_code: str = ""):
    try:
        conn = sqlite3.connect("database.db")
        cur  = conn.cursor()
        cur.execute("SELECT SUM(CAST(price AS INTEGER)) FROM cart WHERE user=?", (username,))
        row   = cur.fetchone()
        total = row[0] if row and row[0] else 0

        if coupon_code:
            try:
                from coupons import apply_coupon
                apply_coupon(coupon_code, username)
            except ImportError:
                pass

        cur.execute("INSERT INTO orders (user,amount) VALUES (?,?)",
                    (username, str(total)))
        cur.execute("DELETE FROM cart WHERE user=?", (username,))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Cart clear error: {e}")


# ── WISHLIST HELPERS ──────────────────────────────────────────────────────────
def _check_and_auto_save_wishlist(username: str, query: str, params: dict) -> bool:
    if username == "guest":
        return False
    return True


def _format_wishlist_response(requirements: dict, save_result: str) -> dict:
    return {
        "type":         "wishlist_saved",
        "reply":        save_result,
        "requirements": requirements,
    }


# ── MAIN AGENT ────────────────────────────────────────────────────────────────
def shopping_agent(user_query: str, username: str = "guest") -> dict:
    """
    Returns a dict: { type, reply/products/count/header }
    app.py jsonifies this directly.
    """

    # ── MEMORY PING ───────────────────────────────────────────────────────────
    if user_query == "__memory_ping__":
        mem = _get_memory(username)
        return {"type": "memory_ping", "_memory": mem}

    # ── COLD START FLOW ───────────────────────────────────────────────────────
    try:
        from cold_start import (
            needs_cold_start, is_in_cold_start,
            start_cold_start, process_cold_start_answer,
        )

        if username != "guest" and is_in_cold_start(username):
            result = process_cold_start_answer(username, user_query)
            if result:
                return result

        if username != "guest" and needs_cold_start(username):
            return start_cold_start(username)

    except ImportError:
        pass

    _update_memory(username, user_query)
    memory = _get_memory(username)
    intent, params = _detect_intent(user_query)

    # ── CHECKOUT ──────────────────────────────────────────────────────────────
    if intent == "checkout":
        m = re.search(r"\b([A-Z][A-Z0-9]{3,14})\b", user_query.upper())
        coupon_code = ""
        if m:
            candidate = m.group(1)
            stop = {"CHECKOUT","PLACE","ORDER","PAY","NOW","BUY","MY","CART"}
            if not candidate.isdigit() and candidate not in stop:
                coupon_code = candidate

        res = initiate_checkout(username, coupon_code=coupon_code)

        if "empty" in res.get("message", "").lower():
            return _text(res.get("message", "Cart is empty."))

        _save_pending_coupon(username, res.get("coupon_code", ""))

        msg_html = res.get("message", "").replace("\n", "<br>")
        return {
            "type":  "html",
            "reply": msg_html + '<br><br><a href="/checkout" style="color:#3effa0;'
                     'font-weight:bold;text-decoration:underline;">→ Go to Checkout</a>'
        }

    # ── VIEW CART ─────────────────────────────────────────────────────────────
    if intent == "view_cart":
        return _text(view_cart(username).get("message", "Cart is empty."))

    # ── SHOW ORDERS ───────────────────────────────────────────────────────────
    if intent == "show_orders":
        return _get_orders_as_cards(username)

    # ── ADD TO CART ───────────────────────────────────────────────────────────
    if intent == "add_to_cart":
        res = add_to_cart(params["product_id"], username)
        return _text(res.get("message", res.get("error", "Could not add to cart.")))

    if intent == "add_to_cart_no_id":
        return _text("Which product? Include the ID.\nExample: add 22 to cart")

    # ── PRODUCT DETAILS ───────────────────────────────────────────────────────
    if intent == "details":
        pid = params.get("product_id")
        if not pid:
            return _text("Please give me a Product ID.\nExample: show details 28")
        res = get_product_details(pid)
        if "error" in res:
            return _text(f"❌ {res['error']}")
        return _html(
            f"<b>📦 {res['name']}</b><br>"
            f"Price   : ₹{res['price']}<br>"
            f"Category: {res['category']}<br>"
            f"Colour  : {res['colour']}<br>"
            f"Fabric  : {res['fabric']}<br><br>"
            f"{res['description']}<br><br>"
            f"<button onclick=\"fillInput('add {res['id']} to cart')\" "
            f"style='padding:8px 18px;background:#1a3a2a;color:#3effa0;"
            f"border:none;border-radius:8px;cursor:pointer;font-size:0.85rem'>"
            f"🛒 Add to Cart</button>"
        )

    # ── COMPARE ───────────────────────────────────────────────────────────────
    if intent == "compare":
        res = compare_products(params["id1"], params["id2"])
        return _html(res.get("comparison", res.get("error", "Could not compare.")))

    # ── EXPLAINABLE RECOMMEND ─────────────────────────────────────────────────
    if intent == "recommend_explain":
        try:
            from explainable_recs import recommend_with_explanations, build_user_signals

            mood    = _detect_mood_keyword(user_query)
            signals = build_user_signals(username)
            products = recommend_with_explanations(username, mood_context=mood or "")

            if not products:
                return _text("No recommendations yet. Browse some products first!")

            return {
                "type":     "explain_cards",
                "products": products,
                "count":    len(products),
                "mood":     mood,
                "signals_summary": _build_signals_summary(signals),
            }
        except ImportError:
            return _html(recommend_products(username).get("message", "No recommendations."))

    # ── MY PROFILE ────────────────────────────────────────────────────────────
    if intent == "my_profile":
        try:
            from explainable_recs import build_user_signals
            signals = build_user_signals(username)
            return {
                "type":    "profile_card",
                "signals": signals,
                "memory":  memory,
                "summary": _build_signals_summary(signals),
            }
        except ImportError:
            return _text(_build_basic_profile(memory))

    # ── SHOW ALL ──────────────────────────────────────────────────────────────
    if intent == "show_all":
        result = search_products(query="")
        return _format_cards(result)

    # ── RECENTLY VIEWED ───────────────────────────────────────────────────────
    if intent == "recently_viewed":
        try:
            from recently_viewed import get_recently_viewed
            products = get_recently_viewed(username, limit=6)
        except ImportError:
            return _text("⚠️ Recently viewed feature not set up yet.")

        if not products:
            return _text("You haven't viewed any products yet.")
        return {
            "type":     "cards",
            "products": products,
            "count":    len(products),
            "header":   "🕐 <b>Recently viewed by you:</b>",
        }

    # ── CLEAR HISTORY ─────────────────────────────────────────────────────────
    if intent == "clear_history":
        try:
            from recently_viewed import clear_recently_viewed
            clear_recently_viewed(username)
            return _text("✅ Your browsing history has been cleared.")
        except ImportError:
            return _text("⚠️ Recently viewed feature not set up yet.")

    # ── SHOW COUPONS ──────────────────────────────────────────────────────────
    if intent == "show_coupons":
        return _html(show_coupons_tool().get("message", "No coupons available."))

    # ── APPLY COUPON ──────────────────────────────────────────────────────────
    if intent == "apply_coupon":
        code = params.get("code", "")
        if not code:
            return _text("Please include the coupon code.\nExample: apply coupon WELCOME10")
        res = apply_coupon_tool(code, username)
        return _html(res.get("message", "Could not apply coupon."))

    # ── SAVE WISHLIST (explicit request) ──────────────────────────────────────
    if intent == "save_wishlist":
        if username == "guest":
            return _text("⚠️ Please log in to save wishlist requirements.")
        try:
            from wishlist_agent import save_wishlist
            sp  = _rule_extract(user_query, memory)
            msg = save_wishlist(username, sp)
            return _format_wishlist_response(sp, msg)
        except ImportError:
            return _text("⚠️ Wishlist feature not set up yet. Add wishlist_agent.py.")

    # ── SHOW MY WISHLISTS ─────────────────────────────────────────────────────
    if intent == "show_wishlists":
        if username == "guest":
            return _text("⚠️ Please log in to view your saved wishlists.")
        try:
            from wishlist_agent import get_user_wishlists
            wishlists = get_user_wishlists(username)
        except ImportError:
            return _text("⚠️ Wishlist feature not set up yet. Add wishlist_agent.py.")

        if not wishlists:
            return _text(
                "📋 You have no saved wishlists yet.\n\n"
                "Tip: Search for something that isn't available, and I'll automatically "
                "save your requirements. Or say 'notify me when available' after any search!\n\n"
                "Example: 'red silk saree under ₹1000' → if not found, I'll watch for it."
            )

        lines = []
        for w in wishlists:
            req   = w["requirements"]
            if req.get("query"):
                desc = f"\"{req['query']}\""
            else:
                parts = [p for p in [req.get("colour",""), req.get("fabric",""),
                                     req.get("category","")] if p]
                desc  = " ".join(parts) or "general requirement"
                if req.get("gender"):    desc += f" for {req['gender']}"
                if req.get("max_price"): desc += f" under ₹{req['max_price']}"
            status = "✅ Fulfilled — product added to cart!" if w["fulfilled"] else "⏳ Watching…"
            lines.append(f"{status}\n   {desc}")

        return _text(
            f"📋 Your Saved Wishlists ({len(wishlists)} total):\n\n"
            + "\n\n".join(lines)
            + "\n\n💡 I'll notify you automatically when matching products are added!"
        )

    # ── SEARCH (default) ──────────────────────────────────────────────────────

    # Mood-based search
    mood_key = _detect_mood_keyword(user_query)
    if mood_key:
        try:
            from explainable_recs import get_mood_recs
            sp     = _rule_extract(user_query, memory)
            gender = sp.get("gender")
            result = get_mood_recs(mood_key, username, gender=gender)

            if result["products"]:
                return {
                    "type":      "explain_cards",
                    "products":  result["products"],
                    "count":     len(result["products"]),
                    "header":    result["header"],
                    "mood":      mood_key,
                    "reasoning": result["reasoning"],
                }
        except ImportError:
            pass

    # Standard extraction
    sp = _llm_extract(user_query, memory)

    result = search_products(
        query     = sp.get("query", user_query),
        gender    = sp.get("gender"),
        category  = sp.get("category"),
        max_price = sp.get("max_price"),
        colour    = sp.get("colour"),
        fabric    = sp.get("fabric"),
    )

    if result["count"] == 0:
        result = search_products(
            query     = sp.get("query", user_query),
            max_price = sp.get("max_price"),
            colour    = sp.get("colour"),
            fabric    = sp.get("fabric"),
        )

    if result["count"] == 0:
        result = search_products(query=user_query)

    if result["count"] == 0:
        if _check_and_auto_save_wishlist(username, user_query, sp):
            try:
                from wishlist_agent import save_wishlist
                msg = save_wishlist(username, sp)
                return _format_wishlist_response(sp, msg)
            except ImportError:
                pass

        return _no_results()

    return _format_cards(result)


# ── PROFILE SUMMARY HELPERS ───────────────────────────────────────────────────

def _build_signals_summary(signals: dict) -> str:
    parts = []

    if signals.get("is_new_user"):
        return "No activity yet — browse some products to build your profile!"

    if signals.get("viewed_colours"):
        parts.append(f"Favourite colours: {', '.join(signals['viewed_colours'][:2])}")
    if signals.get("viewed_cats"):
        parts.append(f"Top categories: {', '.join(signals['viewed_cats'][:2])}")
    if signals.get("viewed_fabrics"):
        parts.append(f"Preferred fabric: {signals['viewed_fabrics'][0]}")
    if signals.get("carted_cats"):
        parts.append(f"Carted categories: {', '.join(signals['carted_cats'][:2])}")
    if signals.get("memory", {}).get("max_price"):
        parts.append(f"Budget cap: ₹{signals['memory']['max_price']}")
    if signals.get("memory", {}).get("gender"):
        parts.append(f"Shopping for: {signals['memory']['gender']}")

    total = signals.get("total_views", 0)
    parts.append(f"Total views: {total}")

    return "  |  ".join(parts) if parts else "Building your profile…"


def _build_basic_profile(memory: dict) -> str:
    if not memory:
        return "No preferences saved yet. Browse and search to build your profile!"
    lines = []
    if memory.get("gender"):    lines.append(f"👤 Shopping for: {memory['gender']}")
    if memory.get("colour"):    lines.append(f"🎨 Favourite colour: {memory['colour']}")
    if memory.get("category"):  lines.append(f"👗 Favourite category: {memory['category']}")
    if memory.get("max_price"): lines.append(f"💰 Budget: up to ₹{memory['max_price']}")
    if memory.get("style"):     lines.append(f"✨ Style: {memory['style']}")
    count = memory.get("query_count", 0)
    lines.append(f"🔍 Total searches: {count}")
    return "\n".join(lines) if lines else "No preferences saved yet."