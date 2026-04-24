import faiss
import numpy as np
from sentence_transformers import SentenceTransformer
import sqlite3

model = SentenceTransformer('all-MiniLM-L6-v2')

index = None
product_ids = None

def build_faiss_index():
    global index, product_ids

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, description FROM products")
    products = cursor.fetchall()
    conn.close()

    texts = [f"{p[1]} {p[2]}" for p in products]
    embeddings = model.encode(texts)

    dimension = embeddings.shape[1]
    index = faiss.IndexFlatL2(dimension)
    index.add(np.array(embeddings)) #This inserts all product vectors into the FAISS database.

    product_ids = [p[0] for p in products] #mapping product ids with vectors in faiss


def search_faiss(query, top_k=5, similarity_threshold=0.55): #This function searches for products based on a query.
    """FAISS semantic search - searches ALL products, no gender filtering.
    
    Lower threshold (0.55) because we're searching all products instead of pre-filtered category.
    """
    global index, product_ids

    if index is None:
        build_faiss_index()

    query_vector = model.encode([query]) # Convert Query to Vector
    #FAISS compares the query vector with all product vectors.
    distances, indices = index.search(np.array(query_vector), top_k * 2)  # Get more results to filter

    # Convert L2 distances to similarity scores and filter by threshold
    # similarity = 1 / (1 + distance)
    matched_results = []
    for i, idx in enumerate(indices[0]):
        distance = distances[0][i]
        # Convert L2 distance to similarity (0 to 1 scale)
        similarity = 1 / (1 + distance)
        if similarity >= similarity_threshold:
            matched_results.append(product_ids[idx])
        if len(matched_results) >= top_k:  # Stop once we have enough
            break
    
    return matched_results # IDs of products matching the threshold