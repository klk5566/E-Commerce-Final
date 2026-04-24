import sqlite3
import random

ACTIONS = ["premium", "budget", "emotional"]

ALPHA = 0.1   # learning rate
GAMMA = 0.9   # future reward factor
EPSILON = 0.2 # exploration rate


# ------------------------
# Initialize Q-table
# ------------------------
def init_q_table():
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS q_table(
            state TEXT,
            action TEXT,
            q_value REAL,
            PRIMARY KEY (state, action)
        )
    """)

    # Initialize default values
    states = ["new", "casual", "fashion"]

    for state in states:
        for action in ACTIONS:
            cur.execute("""
                INSERT OR IGNORE INTO q_table(state, action, q_value)
                VALUES (?, ?, ?)
            """, (state, action, 0.0))

    conn.commit()
    conn.close()


# ------------------------
# Choose action (ε-greedy)
# ------------------------
def choose_action(state):
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    # Exploration
    if random.uniform(0, 1) < EPSILON:
        action = random.choice(ACTIONS)
        conn.close()
        return action

    # Exploitation
    cur.execute("SELECT action, q_value FROM q_table WHERE state=?", (state,))
    rows = cur.fetchall()

    best_action = max(rows, key=lambda x: x[1])[0]
    conn.close()
    return best_action


# ------------------------
# Update Q-value
# ------------------------
def update_q_value(state, action, reward):
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute("""
        SELECT q_value FROM q_table
        WHERE state=? AND action=?
    """, (state, action))

    current_q = cur.fetchone()[0]

    # Q-learning formula
    new_q = current_q + ALPHA * (reward + GAMMA * current_q - current_q)

    cur.execute("""
        UPDATE q_table
        SET q_value=?
        WHERE state=? AND action=?
    """, (new_q, state, action))

    conn.commit()
    conn.close()