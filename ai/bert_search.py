from sentence_transformers import SentenceTransformer
import sqlite3
import numpy as np

# Load pretrained SBERT model
model = SentenceTransformer('all-MiniLM-L6-v2')

def get_products():
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, description FROM products")
    products = cursor.fetchall()
    conn.close()
    return products


def build_embeddings():
    products = get_products()
    texts = [f"{p[1]} {p[2]}" for p in products]

    embeddings = model.encode(texts)

    product_ids = [p[0] for p in products]

    return np.array(embeddings), product_ids


def semantic_search_bert(query, top_k=5, similarity_threshold=0.55):
    """BERT-based search - searches ALL products, no gender filtering.
    
    Lower threshold (0.55) to accommodate searching all products.
    """
    embeddings, product_ids = build_embeddings()

    query_embedding = model.encode([query])

    similarities = np.dot(embeddings, query_embedding.T).flatten()

    # Filter by similarity threshold
    valid_indices = [i for i, sim in enumerate(similarities) if sim >= similarity_threshold]
    
    if not valid_indices:
        return []  # Return empty if no products match threshold

    # Sort valid indices by similarity and get top K
    valid_indices.sort(key=lambda i: similarities[i], reverse=True)
    top_indices = valid_indices[:top_k]

    matched_ids = [product_ids[i] for i in top_indices]

    return matched_ids