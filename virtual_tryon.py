import os
import base64
import sqlite3
import json
from flask import request, session, jsonify

# ── Groq Setup ─────────────────────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

try:
    from groq import Groq
    _groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None
except ImportError:
    _groq_client = None

# Updated Vision Model (Current working model on Groq in 2026)
VISION_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"


def _image_to_base64(file_obj) -> tuple[str, str]:
    data = file_obj.read()
    mime_type = file_obj.content_type or "image/jpeg"
    b64 = base64.b64encode(data).decode("utf-8")
    return b64, mime_type


def _product_image_base64(product_id: int) -> tuple | None:
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute("SELECT image, name FROM products WHERE id=?", (int(product_id),))
    row = cur.fetchone()
    conn.close()

    if not row:
        return None

    image_filename, product_name = row
    image_path = os.path.join("uploads", image_filename)

    if not os.path.exists(image_path):
        return None, product_name

    with open(image_path, "rb") as f:
        data = f.read()

    mime_type = "image/jpeg"
    if image_filename.lower().endswith(".png"):
        mime_type = "image/png"
    elif image_filename.lower().endswith(".webp"):
        mime_type = "image/webp"

    b64 = base64.b64encode(data).decode("utf-8")
    return b64, mime_type, product_name


def virtual_tryon(user_photo_file, product_id: int, username: str = "guest") -> dict:
    if not GROQ_API_KEY or not _groq_client:
        return {
            "success": False,
            "html": "⚠️ GROQ_API_KEY not set. Please add it to your environment variables.",
        }

    # 1. Load user photo
    user_b64, user_mime = _image_to_base64(user_photo_file)

    # 2. Load product image
    product_result = _product_image_base64(product_id)
    if not product_result or product_result[0] is None:
        conn = sqlite3.connect("database.db")
        cur = conn.cursor()
        cur.execute("SELECT name FROM products WHERE id=?", (int(product_id),))
        row = cur.fetchone()
        conn.close()
        product_name = row[0] if row else f"Product {product_id}"
        return {
            "success": False,
            "html": f"⚠️ Could not find image for <b>{product_name}</b>.<br>Make sure the image is in the <code>uploads/</code> folder.",
        }

    prod_b64, prod_mime, product_name = product_result

    # 3. Prompt (slightly improved for the new model)
    prompt = f"""
You are a professional Indian fashion stylist AI for an ethnic wear ecommerce store.

Here are two images:
1. The customer's photo
2. The product: "{product_name}"

Describe naturally how this saree / outfit would look on this customer.
Talk about:
- How the colour and print suit their skin tone and features
- How the fabric drapes on their body type
- Whether the style is flattering
- Best occasions to wear it (festivals, wedding, casual, etc.)
- Simple styling tips (blouse, jewellery, etc.)
- Final honest verdict: Does it look good on them?

Write warmly like a helpful friend. Be specific to what you see. Keep under 160 words.
"""

    # 4. Call Groq Vision with new model
    try:
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{user_mime};base64,{user_b64}"}
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{prod_mime};base64,{prod_b64}"}
                    },
                ]
            }
        ]

        response = _groq_client.chat.completions.create(
            model=VISION_MODEL,
            messages=messages,
            temperature=0.75,
            max_tokens=300,
        )

        ai_text = response.choices[0].message.content.strip()

    except Exception as e:
        error_msg = str(e).lower()
        if "rate limit" in error_msg or "quota" in error_msg:
            return {
                "success": False,
                "html": "⚠️ Groq is busy right now. Please wait 10–30 seconds and try again.",
            }
        elif "model" in error_msg and "not" in error_msg:
            return {
                "success": False,
                "html": "⚠️ Vision model temporarily unavailable. Please try again later.",
            }
        return {
            "success": False,
            "html": f"⚠️ Groq Vision error: {str(e)[:150]}",
        }

    # 5. Product card + HTML (unchanged from your previous version)
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute(
        "SELECT id, name, price, image, colour, fabric FROM products WHERE id=?",
        (int(product_id),)
    )
    product = cur.fetchone()
    conn.close()

    if product:
        pid, pname, price, img, colour, fabric = product
        meta = " · ".join([c for c in [colour, fabric] if c])

        product_card_html = f"""
        <div style="display:flex;gap:12px;align-items:flex-start;background:#1e1e2e;border:1px solid #3a3a5c;border-radius:12px;padding:12px;margin-bottom:12px">
            <img src="/uploads/{img}" style="width:80px;height:80px;object-fit:cover;border-radius:8px;flex-shrink:0" onerror="this.style.display='none'">
            <div>
                <div style="font-weight:700;color:#e0e0ff;font-size:0.85rem">{pname}</div>
                <div style="color:#3effa0;font-weight:700;margin:3px 0;font-size:0.9rem">₹{price}</div>
                <div style="color:#7070a0;font-size:0.75rem">{meta}</div>
                <button onclick="fillInput('add {pid} to cart')" 
                        style="margin-top:7px;padding:5px 14px;background:#1a3a2a;color:#3effa0;border:none;border-radius:6px;cursor:pointer;font-size:0.78rem">
                    🛒 Add to Cart
                </button>
            </div>
        </div>
        """
    else:
        product_card_html = ""

    ai_html = ai_text.replace("\n\n", "<br><br>").replace("\n", "<br>")

    html = f"""
    <div style="margin-bottom:10px">
        <span style="font-size:0.8rem;color:#7c6aff;font-weight:700;letter-spacing:0.5px">✨ VIRTUAL TRY-ON (Groq Llama 4 Scout)</span>
    </div>
    {product_card_html}
    <div style="background:#0f1f17;border:1px solid rgba(62,255,160,0.2);border-radius:10px;padding:14px;font-size:0.86rem;line-height:1.7;color:#d0e8d8">
        {ai_html}
    </div>
    <div style="margin-top:10px;font-size:0.76rem;color:#7070a0">
        💡 AI-powered style suggestion. Results may vary slightly.
    </div>
    """

    return {
        "success": True,
        "html": html,
        "product_name": product_name,
    }