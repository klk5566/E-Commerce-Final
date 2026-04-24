import random
import sqlite3
import json
import re

# ================= CHATBOT BASIC REPLY =================
def chatbot_reply(msg):
    msg = msg.lower()

    greetings = ["hello", "hi", "hey"]
    if any(g in msg for g in greetings):
        return "Hi 👋 I am your AI shopping assistant! Tell me what you're looking for."

    replies = [
        "Tell me what type of clothing you want 👗",
        "What product are you searching for today?",
        "I can help you find the perfect product!"
    ]

    return random.choice(replies)


# ================= ENTITY EXTRACTION =================
def extract_entities(msg):
    """Extract product attributes from search query for wishlist saving."""
    entities = {"query": msg}
    msg = msg.lower()

    # Product type/category - broader list including bags
    categories = {
        "dress": ["dress", "gown"],
        "shirt": ["shirt", "tshirt", "t-shirt"],
        "jeans": ["jeans", "denim"],
        "shoes": ["shoes", "sneakers"],
        "saree": ["saree"],
        "kurta": ["kurta"],
        "handbag": ["handbag", "bag", "purse", "clutch"],
        "scarf": ["scarf", "stole"],
        "top": ["top", "blouse"]
    }

    for cat, words in categories.items():
        for w in words:
            if w in msg:
                entities["category"] = cat
                break

    # Gender
    if "women" in msg or "woman" in msg or "ladies" in msg:
        entities["gender"] = "Women"
    elif "men" in msg or "man" in msg:
        entities["gender"] = "Men"
    elif "kids" in msg or "child" in msg or "boy" in msg or "girl" in msg:
        entities["gender"] = "Kids"

    # style
    if "party" in msg:
        entities["style"] = "party"
    if "formal" in msg:
        entities["style"] = "formal"
    if "casual" in msg:
        entities["style"] = "casual"

    # color
    colors = ["red","black","blue","green","pink","white","yellow","purple","brown"]
    for c in colors:
        if c in msg:
            entities["colour"] = c  # Note: using 'colour' to match wishlist DB
            break

    # fabric
    fabrics = ["cotton","silk","linen","wool","polyester","rayon","chiffon"]
    for f in fabrics:
        if f in msg:
            entities["fabric"] = f
            break

    # budget/price
    price_match = re.search(r"\d{3,5}", msg)
    if price_match:
        entities["max_price"] = int(price_match.group())

    return entities


# ================= CLARIFICATION QUESTIONS =================
def ask_questions(entities):

    questions = []

    if "color" not in entities:
        questions.append("🎨 Which color do you prefer?")

    if "fabric" not in entities:
        questions.append("🧵 Which fabric do you prefer? (cotton, silk, linen etc)")

    if "budget" not in entities:
        questions.append("💰 What is your budget?")

    return questions