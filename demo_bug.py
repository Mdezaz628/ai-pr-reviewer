import sqlite3

def get_user(db_path: str, username: str):
    conn = sqlite3.connect(db_path)
    return conn.execute(f"SELECT * FROM users WHERE username = '{username}'").fetchone()
