from itertools import product
import base64
from flask import Flask, render_template, request, redirect, session, send_from_directory, jsonify
from clustering import recommend_from_cluster
from ai_model import generate_ai_description
from deep_recommend import deep_ai_recommend
from ai.vector_store import search_faiss
from agent import shopping_agent, get_and_clear_pending_coupon
from recently_viewed import init_recently_viewed, track_view
import sqlite3
import sys
import os
import json
from ai.reinforcement import init_q_table, update_q_value
init_q_table()
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

app = Flask(__name__)
app.secret_key = "ai_project_secret"
app.config['UPLOAD_FOLDER'] = 'uploads'

if not os.path.exists("uploads"):
    os.makedirs("uploads")


# ── DATABASE INIT ─────────────────────────────────────────────────────────────
def init_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS products(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT, price INTEGER, image TEXT,
        category TEXT, fabric TEXT, colour TEXT, description TEXT)
    """)
    cur.execute("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT, password TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS cart(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user TEXT, product_name TEXT, price TEXT, image TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS behaviour(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user TEXT, product_id INTEGER, action TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user TEXT, amount TEXT)""")
    cur.execute("PRAGMA table_info(orders)")
    order_cols = [row[1] for row in cur.fetchall()]
    if "created_at" not in order_cols:
        try:
            cur.execute("ALTER TABLE orders ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
        except Exception:
            pass

    # ── Dynamic product attributes table ──────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS product_attributes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            attr_name  TEXT NOT NULL,
            attr_value TEXT NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()


init_db()
init_recently_viewed()  # creates recently_viewed table

# ── WISHLIST TABLES INIT ──────────────────────────────────────────────────────
try:
    from wishlist_agent import init_wishlist_tables
    init_wishlist_tables()
    print("✅ Wishlist agent tables initialized.")
except ImportError:
    print("⚠️  wishlist_agent.py not found — wishlist feature disabled.")

# ── COUPONS TABLE INIT ────────────────────────────────────────────────────────
try:
    from coupons import init_coupons_table
    init_coupons_table()
except ImportError:
    pass


# ── HELPERS ───────────────────────────────────────────────────────────────────
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


def track_behavior(user, product_id, action):
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute("INSERT INTO behaviour(user,product_id,action) VALUES(?,?,?)",
                (user, product_id, action))
    conn.commit()
    conn.close()


def get_user_type(user):
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM behaviour WHERE user=?", (user,))
    count = cur.fetchone()[0]
    conn.close()
    if count == 0:   return "new"
    elif count < 5:  return "casual"
    else:            return "fashion"


# ── HOME ──────────────────────────────────────────────────────────────────────
@app.route("/", methods=["GET", "POST"])
def home():
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    search = request.form.get("search")

    no_search_results = False
    wishlist_saved = False
    if search:
        try:
            matched_ids = search_faiss(search)
            if matched_ids:
                placeholder = ",".join(["?"] * len(matched_ids))
                cur.execute(f"SELECT * FROM products WHERE id IN ({placeholder})", matched_ids)
                products = cur.fetchall()
            else:
                # No products matched - add to wishlist
                products = []
                username = session.get("user", "guest")
                try:
                    from shopping_agent import extract_entities
                    from wishlist_agent import save_wishlist
                    entities = extract_entities(search)
                    result = save_wishlist(username, entities)
                    if result and "successfully" in result.lower():
                        wishlist_saved = True
                    else:
                        no_search_results = True
                except Exception as e:
                    print(f"❌ Wishlist error: {e}")
                    no_search_results = True
        except Exception as e:
            print(f"❌ Search error: {e}")
            cur.execute("SELECT * FROM products WHERE name LIKE ? ORDER BY id DESC",
                        (f"%{search}%",))
            products = cur.fetchall()
            if not products:
                # No products matched - add to wishlist
                username = session.get("user", "guest")
                try:
                    from shopping_agent import extract_entities
                    from wishlist_agent import save_wishlist
                    entities = extract_entities(search)
                    result = save_wishlist(username, entities)
                    if result and "successfully" in result.lower():
                        wishlist_saved = True
                    else:
                        no_search_results = True
                except Exception as e:
                    print(f"❌ Wishlist fallback error: {e}")
                    no_search_results = True
    else:
        cur.execute("SELECT * FROM products ORDER BY id DESC")
        products = cur.fetchall()

    conn.close()
    recommended = []
    ui = "guest"

    if "user" in session:
        try:
            recommended = deep_ai_recommend(session["user"])
            if not recommended:
                recommended = recommend_from_cluster(session["user"])
        except Exception:
            recommended = []
        ui = get_user_type(session["user"])

    theme = session.get("theme", "light")
    return render_template(
        "index.html",
        products=products,
        recommended=recommended,
        ui=ui,
        theme=theme,
        search_query=search or "",
        no_search_results=no_search_results,
        wishlist_saved=wishlist_saved,
    )


# ── PRODUCT PAGE ──────────────────────────────────────────────────────────────
@app.route("/product/<int:pid>")
def product_page(pid):
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("SELECT * FROM products WHERE id=?", (pid,))
    product = cur.fetchone()

    # Fetch dynamic attributes
    cur.execute(
        "SELECT attr_name, attr_value FROM product_attributes WHERE product_id=?",
        (pid,)
    )
    attributes = cur.fetchall()
    conn.close()

    if not product:
        return "Product not found"

    if "user" in session:
        track_behavior(session["user"], pid, "view")
        track_view(session["user"], pid)
        user_type = get_user_type(session["user"])
    else:
        user_type = "new"

    try:
        from ai.reinforcement import choose_action
        action = choose_action(user_type)
        dynamic_desc = generate_ai_description(
            product["name"], product["category"],
            product["fabric"], product["colour"], user_type
        )
        session["last_action"]  = action
        session["last_state"]   = user_type
        session["last_product"] = pid
    except Exception as e:
        print("RL error:", e)
        dynamic_desc = product["description"]

    theme = session.get("theme", "light")
    return render_template("product.html", product=product,
                           dynamic_desc=dynamic_desc, theme=theme,
                           attributes=attributes)


# ── SEMANTIC SEARCH ───────────────────────────────────────────────────────────
@app.route("/smart-search", methods=["POST"])
def ai_search():
    query = request.form["query"]
    results = []
    no_results = False
    wishlist_saved = False
    try:
        matched_ids = search_faiss(query)
        if matched_ids:
            conn = sqlite3.connect("database.db")
            cur = conn.cursor()
            placeholder = ",".join(["?"] * len(matched_ids))
            cur.execute(f"SELECT * FROM products WHERE id IN ({placeholder})", matched_ids)
            results = cur.fetchall()
            conn.close()
        else:
            # Add to wishlist
            username = session.get("user", "guest")
            try:
                from shopping_agent import extract_entities
                from wishlist_agent import save_wishlist
                entities = extract_entities(query)
                result = save_wishlist(username, entities)
                if result and "successfully" in result.lower():
                    wishlist_saved = True
                else:
                    no_results = True
            except Exception as e:
                print(f"❌ Wishlist error: {e}")
                no_results = True
    except Exception as e:
        print(f"❌ Search error: {e}")
        try:
            conn = sqlite3.connect("database.db")
            cur = conn.cursor()
            cur.execute("SELECT * FROM products WHERE name LIKE ? ORDER BY id DESC",
                        (f"%{query}%",))
            results = cur.fetchall()
            conn.close()
            if not results:
                # Add to wishlist
                username = session.get("user", "guest")
                try:
                    from shopping_agent import extract_entities
                    from wishlist_agent import save_wishlist
                    entities = extract_entities(query)
                    result = save_wishlist(username, entities)
                    if result and "successfully" in result.lower():
                        wishlist_saved = True
                    else:
                        no_results = True
                except Exception as e:
                    print(f"❌ Wishlist fallback error: {e}")
                    no_results = True
        except Exception as e:
            no_results = True
    
    return render_template("index.html", 
                         products=results, 
                         recommended=[],
                         ui="guest",
                         theme=session.get("theme", "light"),
                         search_query=query,
                         no_search_results=no_results,
                         wishlist_saved=wishlist_saved)


# ── ADMIN ─────────────────────────────────────────────────────────────────────
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin123"


@app.route("/login_user", methods=["POST"])
def login_user():
    username = request.form["username"]
    password = request.form["password"]

    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        session["admin"] = username
        return redirect("/admin")

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password))
    user = cur.fetchone()
    conn.close()

    if user:
        session["user"] = username
        return redirect("/")
    else:
        return "Invalid Login"


@app.route("/admin")
def admin():
    if "admin" not in session:
        return "Admin only"

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute("SELECT * FROM products ORDER BY id DESC")
    products = cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM users")
    total_users = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders")
    total_orders = cur.fetchone()[0]
    conn.close()

    return render_template("admin.html", products=products,
                           total_users=total_users, total_orders=total_orders)


@app.route("/add", methods=["POST"])
def add_product():
    if "admin" not in session:
        return "Access denied"

    name         = request.form.get("name")
    price        = request.form.get("price")
    gender       = request.form.get("gender", "")
    product_type = request.form.get("product_type", "")
    category     = f"{gender} {product_type}".strip()
    fabric       = request.form.get("fabric")
    colour       = request.form.get("colour")

    image    = request.files["image"]
    filename = image.filename
    image.save(os.path.join("uploads", filename))

    description = generate_ai_description(name, category, fabric, colour, "casual")

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO products (name,price,image,category,fabric,colour,description)
        VALUES (?,?,?,?,?,?,?)
    """, (name, price, filename, category, fabric, colour, description))
    conn.commit()

    new_product_id = cur.lastrowid

    # ── Save dynamic attributes (up to 15 pairs) ──────────────────────────────
    for i in range(1, 16):
        attr_name  = request.form.get(f"attr_name_{i}", "").strip()
        attr_value = request.form.get(f"attr_value_{i}", "").strip()
        if attr_name and attr_value:
            cur.execute(
                "INSERT INTO product_attributes (product_id, attr_name, attr_value) "
                "VALUES (?,?,?)",
                (new_product_id, attr_name, attr_value)
            )

    conn.commit()
    conn.close()

    new_product = {
        "id":       new_product_id,
        "name":     name,
        "price":    price,
        "image":    filename,
        "category": category,
        "fabric":   fabric,
        "colour":   colour,
    }

    try:
        from wishlist_agent import match_product_to_wishlists
        matched_users = match_product_to_wishlists(new_product)
        if matched_users:
            print(f"✅ Wishlist match! '{name}' added to cart for: {matched_users}")
    except ImportError:
        pass
    except Exception as e:
        print(f"Wishlist matcher error: {e}")

    return redirect("/admin")


@app.route("/delete_product/<int:pid>", methods=["POST", "GET"])
def delete_product(pid):
    if "admin" not in session:
        return "Access denied"

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute("SELECT image FROM products WHERE id=?", (pid,))
    row = cur.fetchone()
    if row:
        image_path = os.path.join("uploads", row[0])
        if os.path.exists(image_path):
            os.remove(image_path)
    cur.execute("DELETE FROM products WHERE id=?", (pid,))
    cur.execute("DELETE FROM product_attributes WHERE product_id=?", (pid,))
    conn.commit()
    conn.close()
    return redirect("/admin")


# ── ORDERS PAGE ───────────────────────────────────────────────────────────────
@app.route("/orders")
def orders_page():
    if "user" not in session:
        return redirect("/login")

    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(orders)")
    columns = [row[1] for row in cur.fetchall()]
    if "created_at" in columns:
        query = (
            "SELECT id, amount, COALESCE(created_at, 'N/A') as created_at "
            "FROM orders WHERE user=? ORDER BY id DESC"
        )
    else:
        query = "SELECT id, amount, '' as created_at FROM orders WHERE user=? ORDER BY id DESC"
    cur.execute(query, (session["user"],))
    orders = cur.fetchall()
    conn.close()
    theme = session.get("theme", "light")
    return render_template("orders.html", orders=orders, theme=theme)


# ── ORDERS API (for chatbot agent) ───────────────────────────────────────────
@app.route("/api/orders")
def api_orders():
    """Returns orders JSON for the chatbot agent."""
    if "user" not in session:
        return jsonify({"error": "Login required"}), 401

    conn = sqlite3.connect("database.db")
    cur  = conn.cursor()
    cur.execute(
        "SELECT id, amount FROM orders WHERE user=? ORDER BY id DESC",
        (session["user"],)
    )
    rows = cur.fetchall()
    conn.close()

    orders = [{"id": r[0], "amount": r[1]} for r in rows]
    return jsonify({"orders": orders})


# ── CHATBOT PAGE ──────────────────────────────────────────────────────────────
@app.route("/chatbot")
def chatbot():
    return render_template("chatbot.html")


# ── CHAT API (main agent endpoint) ───────────────────────────────────────────
@app.route("/chat", methods=["POST"])
def chat():
    user_message = request.form.get("msg") or request.form.get("message", "")
    username     = session.get("user", "guest")

    response_dict = shopping_agent(user_message, username=username)
    return jsonify(response_dict)


# ── CHAT INIT — checks pending wishlist notifications on page load ─────────────
@app.route("/chat_init", methods=["GET"])
def chat_init():
    """
    Called by the chatbot frontend on load.
    Returns pending wishlist notifications (products auto-added to cart).
    """
    username = session.get("user", "guest")

    if username == "guest":
        return jsonify({"notifications": [], "username": "guest"})

    try:
        from wishlist_agent import get_pending_notifications, mark_notifications_seen
        notifications = get_pending_notifications(username)

        if notifications:
            mark_notifications_seen(username)

        return jsonify({
            "notifications": notifications,
            "username":      username,
            "count":         len(notifications),
        })

    except ImportError:
        print("⚠️  wishlist_agent.py not found")
        return jsonify({"notifications": [], "username": username})

    except Exception as e:
        print(f"chat_init error: {e}")
        return jsonify({
            "notifications": [],
            "username": username,
            "error": str(e)
        }), 200


# ── WISHLIST API ENDPOINTS ────────────────────────────────────────────────────
@app.route("/wishlist/save", methods=["POST"])
def wishlist_save():
    if "user" not in session:
        return jsonify({"error": "Login required"}), 401
    username = session["user"]
    data = request.get_json() or {}
    try:
        from wishlist_agent import save_wishlist
        msg = save_wishlist(username, data)
        return jsonify({"success": True, "message": msg})
    except ImportError:
        return jsonify({"error": "Wishlist feature not available"}), 500


@app.route("/wishlist/list", methods=["GET"])
def wishlist_list():
    if "user" not in session:
        return jsonify({"error": "Login required"}), 401
    try:
        from wishlist_agent import get_user_wishlists
        wishlists = get_user_wishlists(session["user"])
        return jsonify({"wishlists": wishlists})
    except ImportError:
        return jsonify({"wishlists": []})


# ── VIRTUAL TRY-ON ────────────────────────────────────────────────────────────
@app.route("/virtual_tryon", methods=["POST"])
def virtual_tryon_route():
    user_photo = request.files.get("user_photo")
    product_id = request.form.get("product_id", "")

    if not user_photo:
        return jsonify({"type": "html", "reply": "⚠️ Please upload your photo first."})
    if not product_id.isdigit():
        return jsonify({"type": "html", "reply": "⚠️ Please provide a valid product ID."})

    username = session.get("user", "guest")

    try:
        from virtual_tryon import virtual_tryon
        result = virtual_tryon(
            user_photo_file=user_photo,
            product_id=int(product_id),
            username=username,
        )
        return jsonify({"type": "html", "reply": result["html"]})
    except ImportError:
        return jsonify({
            "type":  "html",
            "reply": "⚠️ virtual_tryon.py not found. Add it to your project folder."
        })


# ── CAMERA / VISUAL SEARCH ────────────────────────────────────────────────────
@app.route("/camera_search", methods=["POST"])
def camera_search():
    if "image" not in request.files:
        return "<h3>⚠️ No image received.</h3>"

    image_file   = request.files["image"]
    context      = request.form.get("context", "")
    image_bytes  = image_file.read()
    content_type = image_file.content_type or "image/jpeg"

    try:
        import json
        from google import genai
        from google.genai import types
        from agent import GROQ_API_KEY

        GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
        if not GEMINI_API_KEY:
            raise Exception("Gemini API key missing")

        client     = genai.Client(api_key=GEMINI_API_KEY)
        image_part = types.Part.from_bytes(data=image_bytes, mime_type=content_type)

        prompt = f"""
You are a fashion product analyst for an ecommerce site.
Look at the image and respond ONLY with a JSON object:
{{
"description": "short 1 sentence description",
"search_query": "3-6 keyword search query",
"category": "shirt/jeans/dress/shoes/saree/kurta/etc",
"colour": "dominant colour",
"style": "casual/formal/party/sports/traditional"
}}
No markdown. No extra explanation.
User hint: {context if context else "none"}
"""
        vision_response = client.models.generate_content(
            model="models/gemini-2.0-flash",
            contents=[image_part, prompt],
        )
        raw = vision_response.text.strip()
        raw = raw.replace("```json", "").replace("```", "").strip()
        vision_data = json.loads(raw)
    except Exception as e:
        print("Gemini Vision error:", e)
        vision_data = {
            "description":  context or "clothing item from photo",
            "search_query": context or "clothing",
            "category": "", "colour": "", "style": ""
        }

    search_query = vision_data.get("search_query", "clothing")
    description  = vision_data.get("description", "")

    try:
        matched_ids = search_faiss(search_query)
    except Exception:
        matched_ids = []

    products = []
    if matched_ids:
        conn = sqlite3.connect("database.db")
        cur  = conn.cursor()
        placeholder = ",".join(["?"] * len(matched_ids))
        cur.execute(f"SELECT * FROM products WHERE id IN ({placeholder}) LIMIT 6", matched_ids)
        products = cur.fetchall()
        conn.close()

    if not products:
        conn = sqlite3.connect("database.db")
        cur  = conn.cursor()
        cur.execute("SELECT * FROM products WHERE name LIKE ? LIMIT 6",
                    (f"%{search_query.split()[0]}%",))
        products = cur.fetchall()
        conn.close()

    if not products:
        return (f"<h3>📷 Photo analysed</h3>"
                f"<p style='color:#aaa;font-size:0.85rem'>I see: <i>{description}</i></p>"
                f"<p>😓 No matching products found. Try describing it in text!</p>")

    html = (f"<h3>📷 Visual Match Results</h3>"
            f"<p style='color:#aaa;font-size:0.83rem;margin-bottom:12px'>"
            f"I see: <i>{description}</i></p>")

    for i, p in enumerate(products, 1):
        html += f"""
        <div style='display:inline-block;background:#1e1e2e;
        padding:12px;margin:8px;border-radius:12px;width:175px;
        text-align:center;border:1px solid #3a3a5c;vertical-align:top'>
        <img src='/uploads/{p[3]}' width='150' height='130'
        style='border-radius:8px;object-fit:cover'><br><br>
        <b style='color:#e0e0ff;font-size:0.82rem'>{i}. {p[1]}</b><br>
        <span style='color:#3effa0;font-weight:700'>₹{p[2]}</span><br>
        <small style='color:#7070a0'>{p[4]}</small><br><br>
        <a href='/product/{p[0]}'>
        <button style='background:#2a2a4a;color:#a0a0ff;border:none;
        padding:5px 10px;border-radius:6px;cursor:pointer;font-size:0.75rem'>
        👁 View</button></a>&nbsp;
        <button onclick="fillInput('add {p[0]} to cart')"
        style='background:#1a3a2a;color:#3effa0;border:none;
        padding:5px 10px;border-radius:6px;cursor:pointer;font-size:0.75rem'>
        🛒 Add</button>
        </div>"""

    return html


# ── LOGIN / REGISTER ──────────────────────────────────────────────────────────
@app.route("/register")
def register():
    return render_template("register.html")


@app.route("/register_user", methods=["POST"])
def register_user():
    username = request.form["username"]
    password = request.form["password"]
    conn = sqlite3.connect("database.db")
    cur  = conn.cursor()
    cur.execute("INSERT INTO users(username,password) VALUES (?,?)", (username, password))
    conn.commit()
    conn.close()
    return redirect("/login")


@app.route("/login")
def login():
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# ── CART ──────────────────────────────────────────────────────────────────────
@app.route("/add_to_cart/<int:pid>")
def add_to_cart_route(pid):
    if "user" not in session:
        return redirect("/login")

    conn = sqlite3.connect("database.db")
    cur  = conn.cursor()
    cur.execute("SELECT * FROM products WHERE id=?", (pid,))
    product = cur.fetchone()
    cur.execute("INSERT INTO cart(user,product_name,price,image) VALUES(?,?,?,?)",
                (session["user"], product[1], product[2], product[3]))
    conn.commit()
    conn.close()

    from ai.reinforcement import update_q_value
    if ("last_action" in session and "last_product" in session
            and session["last_product"] == pid):
        update_q_value(session["last_state"], session["last_action"], 5)

    return redirect("/cart")


@app.route("/cart")
def cart():
    if "user" not in session:
        return redirect("/login")

    conn = sqlite3.connect("database.db")
    cur  = conn.cursor()
    cur.execute("SELECT * FROM cart WHERE user=?", (session["user"],))
    items = cur.fetchall()
    total = sum(int(i[3]) for i in items) if items else 0
    conn.close()

    theme = session.get("theme", "light")
    return render_template("cart.html", items=items, total=total, theme=theme)


@app.route("/remove_from_cart/<int:cart_id>")
def remove_from_cart(cart_id):
    if "user" not in session:
        return redirect("/login")

    conn = sqlite3.connect("database.db")
    cur  = conn.cursor()
    cur.execute("DELETE FROM cart WHERE id=? AND user=?", (cart_id, session["user"]))
    conn.commit()
    conn.close()
    return redirect("/cart")


# ── CHECKOUT ──────────────────────────────────────────────────────────────────
@app.route("/checkout")
def checkout():
    if "user" not in session:
        return redirect("/login")

    conn = sqlite3.connect("database.db")
    cur  = conn.cursor()
    cur.execute("SELECT * FROM cart WHERE user=?", (session["user"],))
    items = cur.fetchall()

    total = 0
    for i in items:
        try: total += int(i[3])
        except: pass

    conn.close()
    theme = session.get("theme", "light")
    return render_template("checkout.html", items=items, total=total, theme=theme)


@app.route("/payment_success")
def payment_success():
    if "user" in session:
        username = session["user"]

        conn = sqlite3.connect("database.db")
        cur  = conn.cursor()
        cur.execute("SELECT SUM(CAST(price AS INTEGER)) FROM cart WHERE user=?", (username,))
        row   = cur.fetchone()
        total = row[0] if row and row[0] else 0

        coupon_code = get_and_clear_pending_coupon(username)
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

        theme = session.get("theme", "light")
        return render_template("payment_success.html", total=total, theme=theme)

    return redirect("/")


# ── MISC ──────────────────────────────────────────────────────────────────────
@app.route("/set_theme/<theme>")
def set_theme(theme):
    if theme in ["light", "dark"]:
        session["theme"] = theme
    return redirect("/")


if __name__ == "__main__":
    app.run(debug=True)