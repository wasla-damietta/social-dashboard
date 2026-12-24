"""الذاكرة المشتركة ومساحة العمل — SQLite + FTS5 محلي بالكامل.

جداول: memories (ذاكرة مشتركة مع بحث نصي كامل)، projects (مشاريع)،
project_files (ملفات مربوطة بمشروع/مهمة)، perms (مين من المساعدين يقرأ إيه).
"""
import os
import sqlite3
import time

import app_log

DB_PATH = os.path.join(os.path.expanduser("~"), ".socialcounter", "socialverse.db")


def _db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL DEFAULT 'note',
            project_id TEXT DEFAULT '',
            task_id TEXT DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            body TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(title, body, content='memories', content_rowid='id');
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, note TEXT DEFAULT '', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS project_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT DEFAULT '', task_id TEXT DEFAULT '',
            title TEXT DEFAULT '', path TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS perms (
            assistant_id TEXT NOT NULL, project_id TEXT NOT NULL,
            can_read INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (assistant_id, project_id)
        );
    """)
    return conn


def _rows(rows):
    return [dict(row) for row in rows]


def add_memory(payload):
    title = (payload.get("title") or "").strip()
    body = (payload.get("body") or "").strip()
    if not title and not body:
        return {"ok": False, "message": "مفيش محتوى للذاكرة"}
    conn = _db()
    with conn:
        cur = conn.execute(
            "INSERT INTO memories (kind, project_id, task_id, title, body, created_at) VALUES (?,?,?,?,?,?)",
            (payload.get("kind") or "note", payload.get("project_id") or "", payload.get("task_id") or "",
             title[:200], body, time.strftime("%Y-%m-%d %H:%M")))
        conn.execute("INSERT INTO memories_fts (rowid, title, body) VALUES (?,?,?)",
                     (cur.lastrowid, title[:200], body))
    conn.close()
    app_log.log("memory.add", kind=payload.get("kind") or "note")
    return {"ok": True, "id": cur.lastrowid}


def search(payload):
    query = (payload.get("q") or "").strip()
    conn = _db()
    try:
        if query:
            rows = conn.execute(
                "SELECT m.* FROM memories_fts f JOIN memories m ON m.id = f.rowid "
                "WHERE memories_fts MATCH ? ORDER BY rank LIMIT 30", (query,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM memories ORDER BY id DESC LIMIT 30").fetchall()
    except sqlite3.OperationalError as error:
        conn.close()
        return {"ok": False, "message": str(error), "items": []}
    conn.close()
    return {"ok": True, "items": _rows(rows), "query": query}


def add_project(payload):
    name = (payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "message": "اكتب اسم المشروع"}
    project_id = "prj-" + str(int(time.time() * 1000))[-8:]
    conn = _db()
    with conn:
        conn.execute("INSERT INTO projects (id, name, note, created_at) VALUES (?,?,?,?)",
                     (project_id, name[:120], payload.get("note") or "", time.strftime("%Y-%m-%d %H:%M")))
    conn.close()
    app_log.log("project.add", project=project_id)
    return {"ok": True, "id": project_id}


def projects(_payload=None):
    conn = _db()
    rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
    files = conn.execute("SELECT * FROM project_files ORDER BY id DESC LIMIT 200").fetchall()
    conn.close()
    return {"ok": True, "items": _rows(rows), "files": _rows(files)}


def link_file(payload):
    path = (payload.get("path") or "").strip()
    if not path:
        return {"ok": False, "message": "مفيش ملف"}
    conn = _db()
    with conn:
        conn.execute("INSERT INTO project_files (project_id, task_id, title, path, created_at) VALUES (?,?,?,?,?)",
                     (payload.get("project_id") or "", payload.get("task_id") or "",
                      (payload.get("title") or "")[:200], path, time.strftime("%Y-%m-%d %H:%M")))
    conn.close()
    return {"ok": True}


def set_perm(payload):
    assistant_id = (payload.get("assistant_id") or "").strip()
    project_id = (payload.get("project_id") or "").strip()
    if not assistant_id or not project_id:
        return {"ok": False, "message": "اختار المساعد والمشروع"}
    conn = _db()
    with conn:
        conn.execute("INSERT INTO perms (assistant_id, project_id, can_read) VALUES (?,?,?) "
                     "ON CONFLICT(assistant_id, project_id) DO UPDATE SET can_read=excluded.can_read",
                     (assistant_id, project_id, 1 if payload.get("can_read", True) else 0))
    conn.close()
    app_log.log("perms.set", assistant=assistant_id, project=project_id,
                can_read=bool(payload.get("can_read", True)))
    return {"ok": True}


def perms(_payload=None):
    conn = _db()
    rows = conn.execute("SELECT * FROM perms").fetchall()
    conn.close()
    return {"ok": True, "items": _rows(rows)}
