import pandas as pd
from sklearn.cluster import KMeans

print("Loading dataset...")

df = pd.read_csv("events.csv")

print("Dataset loaded successfully")
print("Rows:", df.shape[0])
print("Columns:", df.shape[1])
print("Column names:", df.columns)

# DO NOT drop everything blindly
df = df[['visitorid','event']]

print("Unique events:", df["event"].unique())

# Make event lowercase
df["event"] = df["event"].str.lower()

print("Processing user behaviour...")

view_count = df[df['event']=="view"].groupby("visitorid").size()
cart_count = df[df['event']=="addtocart"].groupby("visitorid").size()

data = pd.DataFrame({
    "views": view_count,
    "cart": cart_count
}).fillna(0)

print("Total users after grouping:", len(data))

if len(data) == 0:
    print("ERROR: No users found. Check event names.")
    exit()

print("Applying KMeans clustering...")

kmeans = KMeans(n_clusters=3, random_state=0, n_init=10)
data["cluster"] = kmeans.fit_predict(data)

print("Cluster distribution:")
print(data["cluster"].value_counts())

data.to_csv("clustered_users.csv")

print("Saved clustered_users.csv")              