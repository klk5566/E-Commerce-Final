import sqlite3

def get_product_facts(product_id):
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, name, price, category
        FROM products
        WHERE id=?
    """, (product_id,))

    product = cursor.fetchone()
    conn.close()

    if not product:
        return None

    return {
        "id": product[0],
        "name": product[1],
        "price": product[2],
        "category": product[3],
        "material": "premium fabric"
    }