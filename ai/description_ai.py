import ollama
from ai.domain_knowledge import get_product_facts

def generate_ai_description(product_id, user_cluster="casual"):

    facts = get_product_facts(product_id)

    if not facts:
        return "Product info unavailable."

    prompt = f"""
Generate an engaging ecommerce product description.

Product: {facts['name']}
Category: {facts['category']}
Material: {facts.get('material')}
Price: ₹{facts['price']}

User style: {user_cluster}

Include:
- attractive headline
- short paragraph
- 4 key highlights
"""

    response = ollama.chat(
        model="phi3",
        messages=[{"role":"user","content":prompt}]
    )

    return response["message"]["content"]