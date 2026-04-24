import sqlite3
import pandas as pd
from sklearn.cluster import KMeans

# ================= LOAD CLUSTER FILE =================
def load_cluster_data():
    try:
        df = pd.read_csv("clustered_users.csv")
        return df
    except:
        return pd.DataFrame()

# ================= GET USER CLUSTER =================
def get_user_cluster(username):
    df = load_cluster_data()

    if df.empty:
        return None

    # if username exists in clustered dataset
    user_row = df[df["visitorid"] == hash(username) % 1407580]

    if not user_row.empty:
        return int(user_row.iloc[0]["cluster"])
    return None

# ================= USER FAV CATEGORY =================
def get_user_fav_category(username):
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute("""
    SELECT products.category, COUNT(*) as cnt
    FROM behaviour
    JOIN products ON behaviour.product_id = products.id
    WHERE behaviour.user=?
    GROUP BY products.category
    ORDER BY cnt DESC LIMIT 1
    """, (username,))

    data = cur.fetchone()
    conn.close()

    if data:
        return data[0]
    return None

# ================= MAIN RECOMMENDER =================
def recommend_from_cluster(username):
    cluster = get_user_cluster(username)
    fav_category = get_user_fav_category(username)

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    # ---------- NEW USER ----------
    if cluster is None:
        cur.execute("SELECT * FROM products ORDER BY RANDOM() LIMIT 6")
        rec = cur.fetchall()
        conn.close()
        return rec

    # ---------- CATEGORY BASED ----------
    if fav_category:
        cur.execute("""
        SELECT * FROM products 
        WHERE LOWER(category)=?
        ORDER BY id DESC LIMIT 6
        """, (fav_category.lower(),))

        rec = cur.fetchall()
        if rec:
            conn.close()
            return rec

    # ---------- CLUSTER BASED ----------
    cur.execute("SELECT * FROM products ORDER BY RANDOM() LIMIT 6")
    rec = cur.fetchall()

    conn.close()
    return rec                         