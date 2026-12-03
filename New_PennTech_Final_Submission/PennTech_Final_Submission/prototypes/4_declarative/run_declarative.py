"""Runs the SQL files in SQLite and prints each named query. The Python here only
loads the SQL and prints results; the logic of the analysis is all in the .sql files."""
import re
import sqlite3
from pathlib import Path

HERE = Path(__file__).parent


def connect():
    conn = sqlite3.connect(":memory:")
    conn.executescript((HERE / "portfolio.sql").read_text())
    return conn


def named_queries():
    text = (HERE / "queries.sql").read_text()
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def run(conn, name):
    return conn.execute(named_queries()[name]).fetchall()


def main():
    conn = connect()
    print("DECLARATIVE PROTOTYPE (SQL in SQLite)")
    for name in named_queries():
        print(f"{name:10}", run(conn, name))


if __name__ == "__main__":
    main()
