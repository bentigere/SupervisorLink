"""Persistence layer for SupervisorLink, using Python's built-in sqlite3.

Kept deliberately dependency-free (no ORM) so the prototype has zero
third-party requirements beyond Jinja2 for templating.
"""

import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "supervisorlink.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    title TEXT,
    bio TEXT,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS areas_of_interest (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    staff_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS project_ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    staff_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    area_id INTEGER REFERENCES areas_of_interest(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def get_connection(db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn):
    conn.executescript(SCHEMA)
    conn.commit()


# ---------------- Users ----------------

def create_user(conn, email, name, title, password_hash):
    cur = conn.execute(
        "INSERT INTO users (email, name, title, password_hash) VALUES (?, ?, ?, ?)",
        (email, name, title, password_hash),
    )
    conn.commit()
    return cur.lastrowid


def get_user_by_email(conn, email):
    return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def get_user_by_id(conn, user_id):
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def get_all_users(conn):
    return conn.execute("SELECT * FROM users ORDER BY name").fetchall()


# ---------------- Areas of interest ----------------

def create_area(conn, staff_id, name, description):
    cur = conn.execute(
        "INSERT INTO areas_of_interest (staff_id, name, description) VALUES (?, ?, ?)",
        (staff_id, name, description),
    )
    conn.commit()
    return cur.lastrowid


def get_area(conn, area_id):
    return conn.execute(
        "SELECT * FROM areas_of_interest WHERE id = ?", (area_id,)
    ).fetchone()


def get_areas_for_staff(conn, staff_id):
    return conn.execute(
        "SELECT * FROM areas_of_interest WHERE staff_id = ? ORDER BY name", (staff_id,)
    ).fetchall()


def update_area(conn, area_id, name, description):
    conn.execute(
        "UPDATE areas_of_interest SET name = ?, description = ? WHERE id = ?",
        (name, description, area_id),
    )
    conn.commit()


def delete_area(conn, area_id):
    conn.execute("DELETE FROM areas_of_interest WHERE id = ?", (area_id,))
    conn.commit()


def search_staff_ids_by_area(conn, term):
    rows = conn.execute(
        "SELECT DISTINCT staff_id FROM areas_of_interest WHERE name LIKE ?",
        (f"%{term}%",),
    ).fetchall()
    return {row["staff_id"] for row in rows}


# ---------------- Project ideas ----------------

def create_idea(conn, staff_id, title, description, area_id):
    cur = conn.execute(
        "INSERT INTO project_ideas (staff_id, title, description, area_id) VALUES (?, ?, ?, ?)",
        (staff_id, title, description, area_id),
    )
    conn.commit()
    return cur.lastrowid


def get_idea(conn, idea_id):
    return conn.execute("SELECT * FROM project_ideas WHERE id = ?", (idea_id,)).fetchone()


def get_ideas_for_staff(conn, staff_id):
    return conn.execute(
        "SELECT * FROM project_ideas WHERE staff_id = ? ORDER BY title", (staff_id,)
    ).fetchall()


def update_idea(conn, idea_id, title, description, area_id):
    conn.execute(
        "UPDATE project_ideas SET title = ?, description = ?, area_id = ? WHERE id = ?",
        (title, description, area_id, idea_id),
    )
    conn.commit()


def delete_idea(conn, idea_id):
    conn.execute("DELETE FROM project_ideas WHERE id = ?", (idea_id,))
    conn.commit()

# Persistence layer - handles all sqlite3 access for 

#SupervisorLink
