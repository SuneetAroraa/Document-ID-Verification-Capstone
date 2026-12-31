import sqlite3
from pathlib import Path

def init_db():
    con = sqlite3.connect("sql.db")
    cur = con.cursor()
    with (Path(__file__).with_name("schema.sql")).open() as f:
        commands = f.read()
        cur.executescript(commands)
    con.commit()
    con.close()

if __name__ == "__main__":
    init_db()
