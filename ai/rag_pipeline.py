from ai.vector_store import search_faiss
import sqlite3
from ai.advanced_generator import generate_advanced_description

def retrieve_products(query, top_k=3): #This function performs the retrieval stage of RAG.
    """
    Step 1: Retrieve most relevant products using FAISS
    """
    product_ids = search_faiss(query, top_k) #This searches your vector database.

    conn = sqlite3.connect("database.db")  #You connect to the product database. 
    cur = conn.cursor()

    placeholder = ",".join(["?"] * len(product_ids))
    cur.execute(f"SELECT * FROM products WHERE id IN ({placeholder})", product_ids) # Fetch Products

    products = cur.fetchall()
    conn.close()

    return products


def rag_generate(query, user_type="casual"):
    """
    Full RAG pipeline
    """

    # 🔎 Retrieval step
    retrieved_products = retrieve_products(query)

    if not retrieved_products:
        return "No relevant products found."

    # 🎯 Choose best product (top 1)
    best_product = retrieved_products[0]
    product_id = best_product[0]

    # 🧠 Generation step (grounded)
    # Your generator uses real product facts, so it avoids hallucinations.
    description = generate_advanced_description(product_id, user_type)

    return description, retrieved_products