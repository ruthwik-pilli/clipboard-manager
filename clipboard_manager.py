#!/usr/bin/env python3
"""Clipboard history manager that survives restarts and shutdowns.

History is stored in a SQLite database on disk (~/.clipboard_history/history.db),
so nothing is lost when the laptop restarts. Run `watch` in the background
(see README for auto-start) and use the other commands to browse your history.
"""

import argparse
import hashlib
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

import pyperclip

DATA_DIR = Path.home() / ".clipboard_history"
DB_PATH = DATA_DIR / "history.db"
MAX_ITEMS = 500          # unpinned items kept; oldest are pruned
MAX_SIZE = 1_000_000     # ignore clips larger than ~1 MB
POLL_SECONDS = 0.5


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS clips (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            content   TEXT NOT NULL,
            hash      TEXT NOT NULL UNIQUE,
            created   TEXT NOT NULL,
            last_used TEXT NOT NULL,
            pinned    INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    return conn


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def save_clip(conn: sqlite3.Connection, text: str) -> bool:
    """Save text. Returns True if it was a new entry."""
    if not text or not text.strip() or len(text) > MAX_SIZE:
        return False
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    with conn:
        cur = conn.execute("UPDATE clips SET last_used = ? WHERE hash = ?", (now(), digest))
        if cur.rowcount:
            return False  # duplicate: just bumped to the top
        conn.execute(
            "INSERT INTO clips (content, hash, created, last_used) VALUES (?, ?, ?, ?)",
            (text, digest, now(), now()),
        )
        conn.execute(
            """
            DELETE FROM clips WHERE pinned = 0 AND id NOT IN (
                SELECT id FROM clips WHERE pinned = 0
                ORDER BY last_used DESC, id DESC LIMIT ?
            )
            """,
            (MAX_ITEMS,),
        )
    return True


def preview(text: str, width: int = 70) -> str:
    one_line = " ".join(text.split())
    return one_line if len(one_line) <= width else one_line[: width - 1] + "…"


def print_rows(rows) -> None:
    if not rows:
        print("No clips found.")
        return
    for r in rows:
        pin = "📌" if r["pinned"] else "  "
        print(f"{r['id']:>4} {pin} {r['last_used']}  {preview(r['content'])}")


# ---------- commands ----------

def cmd_watch(args) -> None:
    conn = connect()
    print(f"Watching clipboard. History saved in {DB_PATH}. Ctrl+C to stop.")
    last = None
    try:
        while True:
            try:
                current = pyperclip.paste()
            except pyperclip.PyperclipException as exc:
                print(f"Clipboard unavailable: {exc}", file=sys.stderr)
                time.sleep(2)
                continue
            if current != last:
                last = current
                if save_clip(conn, current):
                    print(f"[{now()}] saved: {preview(current, 50)}")
            time.sleep(POLL_SECONDS)
    except KeyboardInterrupt:
        print("\nStopped.")


def cmd_list(args) -> None:
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM clips ORDER BY pinned DESC, last_used DESC, id DESC LIMIT ?", (args.n,)
    ).fetchall()
    print_rows(rows)


def cmd_search(args) -> None:
    conn = connect()
    like = f"%{args.query}%"
    rows = conn.execute(
        "SELECT * FROM clips WHERE content LIKE ? ORDER BY last_used DESC LIMIT ?",
        (like, args.n),
    ).fetchall()
    print_rows(rows)


def cmd_show(args) -> None:
    conn = connect()
    row = conn.execute("SELECT content FROM clips WHERE id = ?", (args.id,)).fetchone()
    if not row:
        sys.exit(f"No clip with id {args.id}.")
    print(row["content"])


def cmd_copy(args) -> None:
    conn = connect()
    row = conn.execute("SELECT content FROM clips WHERE id = ?", (args.id,)).fetchone()
    if not row:
        sys.exit(f"No clip with id {args.id}.")
    pyperclip.copy(row["content"])
    with conn:
        conn.execute("UPDATE clips SET last_used = ? WHERE id = ?", (now(), args.id))
    print(f"Copied clip {args.id} to clipboard.")


def set_pin(args, value: int) -> None:
    conn = connect()
    with conn:
        cur = conn.execute("UPDATE clips SET pinned = ? WHERE id = ?", (value, args.id))
    if not cur.rowcount:
        sys.exit(f"No clip with id {args.id}.")
    print(f"Clip {args.id} {'pinned' if value else 'unpinned'}.")


def cmd_pin(args) -> None:
    set_pin(args, 1)


def cmd_unpin(args) -> None:
    set_pin(args, 0)


def cmd_delete(args) -> None:
    conn = connect()
    with conn:
        cur = conn.execute("DELETE FROM clips WHERE id = ?", (args.id,))
    print("Deleted." if cur.rowcount else f"No clip with id {args.id}.")


def cmd_clear(args) -> None:
    conn = connect()
    query = "DELETE FROM clips" if args.all else "DELETE FROM clips WHERE pinned = 0"
    if not args.yes:
        answer = input(f"{'Delete ALL clips' if args.all else 'Delete all unpinned clips'}? [y/N] ")
        if answer.strip().lower() != "y":
            print("Cancelled.")
            return
    with conn:
        conn.execute(query)
    print("Cleared.")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Persistent clipboard history manager.")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("watch", help="monitor the clipboard and save history").set_defaults(func=cmd_watch)

    s = sub.add_parser("list", help="show recent clips")
    s.add_argument("-n", type=int, default=20, help="how many to show (default 20)")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("search", help="search clip contents")
    s.add_argument("query")
    s.add_argument("-n", type=int, default=20)
    s.set_defaults(func=cmd_search)

    for name, func, helptext in [
        ("show", cmd_show, "print the full text of a clip"),
        ("copy", cmd_copy, "put a saved clip back on the clipboard"),
        ("pin", cmd_pin, "keep a clip forever (never pruned)"),
        ("unpin", cmd_unpin, "allow a clip to be pruned again"),
        ("delete", cmd_delete, "delete one clip"),
    ]:
        s = sub.add_parser(name, help=helptext)
        s.add_argument("id", type=int)
        s.set_defaults(func=func)

    s = sub.add_parser("clear", help="delete history (pinned clips kept unless --all)")
    s.add_argument("--all", action="store_true", help="also delete pinned clips")
    s.add_argument("-y", "--yes", action="store_true", help="skip confirmation")
    s.set_defaults(func=cmd_clear)

    return p


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()