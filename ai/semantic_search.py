import sqlite3
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


# ===============================
# LIGHTWEIGHT SEMANTIC SEARCH
# ===============================

def semantic_search(query, top_k=5, similarity_threshold=0.55):
    """Search products focusing on PRODUCT TYPE first, gender as secondary.
    
    Lower similarity threshold (0.55) because we're now searching ALL products.
    Gender detection is no longer used for filtering, only for understanding intent.
    """
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    # 🔥 Search ALL products — don't filter by category
    cursor.execute("SELECT id, name, description, category FROM products")
    products = cursor.fetchall()

    if not products:
        conn.close()
        return []

    product_ids = []
    documents = []
    categories = []

    for pid, name, desc, cat in products:
        text = f"{name} {desc}"
        product_ids.append(pid)
        documents.append(text)
        categories.append(cat)

    vectorizer = TfidfVectorizer(stop_words='english')
    tfidf_matrix = vectorizer.fit_transform(documents)

    query_vector = vectorizer.transform([query])
    similarities = cosine_similarity(query_vector, tfidf_matrix).flatten()

    # Apply similarity threshold
    valid_indices = [i for i, sim in enumerate(similarities) if sim >= similarity_threshold]
    
    if not valid_indices:
        conn.close()
        return []  # Return empty if no products match threshold

    # Sort by similarity score (descending)
    valid_indices.sort(key=lambda i: similarities[i], reverse=True)
    top_valid_indices = valid_indices[:top_k]

    matched_ids = [product_ids[i] for i in top_valid_indices]

    placeholder = ",".join(["?"] * len(matched_ids))
    cursor.execute(f"SELECT * FROM products WHERE id IN ({placeholder})", matched_ids)

    results = cursor.fetchall()
    conn.close()

    return results