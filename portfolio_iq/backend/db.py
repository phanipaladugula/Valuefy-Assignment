"""
db.py — all database access in one place.
Raw SQL only. No ORM. Every function does exactly one thing.
"""

import sqlite3
import os
from datetime import datetime

# Path to the database file (one folder up from this file)
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "model_portfolio.db")


def get_conn():
    """Open a connection and return rows as dict-like objects."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # lets you do row["column_name"]
    return conn


# ── READ: clients ────────────────────────────────────────────────────────────

def get_all_clients():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM clients ORDER BY client_id").fetchall()
    return [dict(r) for r in rows]


def get_client(client_id):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM clients WHERE client_id = ?", (client_id,)
        ).fetchone()
    return dict(row) if row else None


# ── READ: model_funds (the advisor's recommended plan) ───────────────────────

def get_model_funds():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM model_funds ORDER BY fund_id"
        ).fetchall()
    return [dict(r) for r in rows]


# ── UPDATE: model_funds (used by Screen 4 — Edit Plan) ──────────────────────

def update_model_fund_allocation(fund_id, allocation_pct):
    with get_conn() as conn:
        conn.execute(
            "UPDATE model_funds SET allocation_pct = ? WHERE fund_id = ?",
            (allocation_pct, fund_id),
        )
        conn.commit()


# ── READ: client_holdings ────────────────────────────────────────────────────

def get_holdings(client_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM client_holdings WHERE client_id = ? ORDER BY fund_id",
            (client_id,),
        ).fetchall()
    return [dict(r) for r in rows]


# ── WRITE: rebalance_sessions + rebalance_items ──────────────────────────────

def save_rebalance_session(client_id, portfolio_value, total_to_buy,
                           total_to_sell, net_cash_needed, items):
    """
    Inserts one row into rebalance_sessions and one row per fund into
    rebalance_items. Returns the new session_id.
    """
    with get_conn() as conn:
        try:
            cur = conn.execute(
                """INSERT INTO rebalance_sessions
                   (client_id, created_at, portfolio_value,
                    total_to_buy, total_to_sell, net_cash_needed, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'PENDING')""",
                (
                    client_id,
                    datetime.now().isoformat(sep=" ", timespec="seconds"),
                    portfolio_value,
                    total_to_buy,
                    total_to_sell,
                    net_cash_needed,
                ),
            )
            session_id = cur.lastrowid

            for item in items:
                conn.execute(
                    """INSERT INTO rebalance_items
                       (session_id, fund_id, fund_name, action, amount,
                        current_pct, target_pct, post_rebalance_pct, is_model_fund)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        session_id,
                        item["fund_id"],
                        item["fund_name"],
                        item["action"],
                        item["amount"],
                        item["current_pct"],
                        item.get("target_pct"),
                        item.get("post_rebalance_pct"),
                        1 if item["is_model_fund"] else 0,
                    ),
                )
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
    return session_id


def update_session_status(session_id, status):
    """Mark a session as APPLIED or DISMISSED."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE rebalance_sessions SET status = ? WHERE session_id = ?",
            (status, session_id),
        )
        conn.commit()


# ── READ: rebalancing history ────────────────────────────────────────────────

def get_rebalance_history(client_id):
    """Returns all sessions for a client, newest first, with their items."""
    with get_conn() as conn:
        sessions = conn.execute(
            """SELECT * FROM rebalance_sessions
               WHERE client_id = ? ORDER BY created_at DESC""",
            (client_id,),
        ).fetchall()

        history = []
        for s in sessions:
            s_dict = dict(s)
            items = conn.execute(
                "SELECT * FROM rebalance_items WHERE session_id = ?",
                (s["session_id"],),
            ).fetchall()
            s_dict["items"] = [dict(i) for i in items]
            history.append(s_dict)
    return history

# ── WRITE: admin — add/edit data ──────────────────────────────────────────────

def add_client(client_id, client_name, total_invested):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO clients (client_id, client_name, total_invested) VALUES (?, ?, ?)",
            (client_id, client_name, total_invested),
        )
        conn.commit()


def add_or_update_holding(client_id, fund_id, fund_name, current_value):
    """Insert a new holding or update current_value if (client_id, fund_id) already exists."""
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT holding_id FROM client_holdings WHERE client_id=? AND fund_id=?",
            (client_id, fund_id),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE client_holdings SET current_value=?, fund_name=? WHERE holding_id=?",
                (current_value, fund_name, existing["holding_id"]),
            )
        else:
            conn.execute(
                "INSERT INTO client_holdings (client_id, fund_id, fund_name, current_value) VALUES (?,?,?,?)",
                (client_id, fund_id, fund_name, current_value),
            )
        conn.commit()


def update_holding_value(holding_id, current_value):
    with get_conn() as conn:
        conn.execute(
            "UPDATE client_holdings SET current_value=? WHERE holding_id=?",
            (current_value, holding_id),
        )
        conn.commit()


def delete_holding(holding_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM client_holdings WHERE holding_id=?", (holding_id,))
        conn.commit()