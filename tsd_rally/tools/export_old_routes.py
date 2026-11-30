"""Export routes from the old route database to a JSON file for `flask import-routes`.

Run it on a computer that can reach the old database. For MySQL it needs PyMySQL:

    pip install pymysql
    python export_old_routes.py --host localhost --user me --database oldroutes --out routes.json

It asks for the password (or reads OLD_DB_PASSWORD). If the old database is an SQLite file:

    python export_old_routes.py --sqlite old_routes.db --out routes.json

Every column of the routes table is written except the map image (a BLOB), which is replaced by
has_map: true/false. Open routes.json to check it before importing.
"""
import argparse
import getpass
import json
import os
import sqlite3


def rows_mysql(a):
    try:
        import pymysql
        import pymysql.cursors
    except ImportError:
        raise SystemExit("PyMySQL isn't installed: pip install pymysql")
    password = os.environ.get("OLD_DB_PASSWORD") or getpass.getpass(f"MySQL password for {a.user}: ")
    con = pymysql.connect(host=a.host, port=a.port, user=a.user, password=password, database=a.database,
                          charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor)
    with con, con.cursor() as cur:
        cur.execute(f"SELECT * FROM `{a.table}` ORDER BY id")
        return cur.fetchall()


def rows_sqlite(a):
    con = sqlite3.connect(a.sqlite)
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(f'SELECT * FROM "{a.table}" ORDER BY id')]


def clean(row):
    out = {}
    for k, v in row.items():
        k = k.strip().rstrip(",")             # tolerate a column created as "map_url,"
        if k == "map":
            out["has_map"] = bool(v)
            continue
        if isinstance(v, (bytes, bytearray)):
            v = v.decode("utf-8", "replace")
        elif v is not None and not isinstance(v, (str, int, float, bool)):
            v = str(v)                        # dates, decimals
        out[k] = v
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=3306)
    p.add_argument("--user")
    p.add_argument("--database")
    p.add_argument("--sqlite", help="Path of an SQLite database file, instead of MySQL")
    p.add_argument("--table", default="routes")
    p.add_argument("--out", default="routes.json")
    a = p.parse_args()
    if not a.sqlite and not (a.user and a.database):
        p.error("give --user and --database for MySQL, or --sqlite for an SQLite file")
    rows = [clean(r) for r in (rows_sqlite(a) if a.sqlite else rows_mysql(a))]
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1, ensure_ascii=False)
    print(f"Wrote {len(rows)} route(s) to {a.out}")


if __name__ == "__main__":
    main()
