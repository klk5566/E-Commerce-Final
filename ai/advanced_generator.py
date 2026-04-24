from ai.domain_knowledge import get_product_facts

def generate_advanced_description(product_id, user_cluster="casual"):

    facts = get_product_facts(product_id)
    if not facts:
        return "Product information unavailable."

    cluster_tones = {
        "premium": "luxury exclusive high-end",
        "budget": "affordable value-for-money smart choice",
        "new": "trending beginner-friendly popular",
        "casual": "stylish comfortable modern",
        "fashion": "premium fashionable elite"
    }

    tone = cluster_tones.get(user_cluster.lower(), "stylish modern")

    description = f"""
🔥 {facts['name']}

Experience {tone} style crafted with {facts.get('material', 'high quality fabric')}.
Designed for {facts['category']} wear.

💰 Price: ₹{facts['price']}

✨ Key Highlights:
✔ Premium quality
✔ Comfortable fit
✔ AI-personalized recommendation
✔ Smart fashion choice

🛡️ Generated using verified product data.
"""

    return description