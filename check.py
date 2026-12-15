
import sqlite3

con = sqlite3.connect("integrity.db")

tables = con.execute("""
    SELECT name FROM sqlite_master
    WHERE type='table'
""").fetchall()

for table in tables:
    print("\nTable:", table[0])

    columns = con.execute(
        f"PRAGMA table_info({table[0]})"
    ).fetchall()

    for column in columns:
        print(column[1])

con.close()
