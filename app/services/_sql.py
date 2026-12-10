"""Tiny SQL helpers so the services stay short and readable."""
from psycopg.rows import dict_row


def fetchone(conn, sql, params=()):
    """Run a query and return ONE row as a dict (or None)."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def fetchall(conn, sql, params=()):
    """Run a query and return ALL rows as a list of dicts."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()
