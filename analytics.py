import sqlite3
import pandas as pd
import matplotlib.pyplot as plt

conn = sqlite3.connect("database.db")

# load behaviour
df = pd.read_sql_query("SELECT * FROM behaviour", conn)
users = pd.read_sql_query("SELECT * FROM users", conn)
products = pd.read_sql_query("SELECT * FROM products", conn)

print("\nTotal Users:", len(users))
print("Total Products:", len(products))
print("Total Behaviour Records:", len(df))

if len(df) == 0:
    print("No data yet")
    exit()

# count actions
action_counts = df["action"].value_counts()

print("\nUser Activity:\n", action_counts)

# plot
action_counts.plot(kind="bar")
plt.title("User Behaviour Analytics")
plt.xlabel("Action")
plt.ylabel("Count")
plt.show()
