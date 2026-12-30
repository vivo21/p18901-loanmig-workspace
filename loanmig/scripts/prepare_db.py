from __future__ import annotations

import argparse
import os

import psycopg2
from psycopg2 import sql


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--database",
        action="append",
        default=None,
    )
    parser.add_argument("--admin-database", default="postgres")
    args = parser.parse_args()
    databases = args.database or ["loanmig_legacy", "loanmig_new"]
    conn = psycopg2.connect(
        host=os.environ.get("PGHOST", "127.0.0.1"),
        port=os.environ.get("PGPORT", "5433"),
        user=os.environ.get("PGUSER", "postgres"),
        password=os.environ.get("PGPASSWORD", ""),
        dbname=args.admin_database,
    )
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            for database in databases:
                cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,))
                if cur.fetchone() is None:
                    cur.execute(
                        sql.SQL("CREATE DATABASE {} OWNER {}").format(
                            sql.Identifier(database),
                            sql.Identifier(os.environ.get("PGUSER", "postgres")),
                        )
                    )
                    print(f"created database {database}")
                else:
                    print(f"reusing database {database}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
