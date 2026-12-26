"""Local long-term activity notes. Only re-encoded portrait thumbnails can enter the image column."""
from __future__ import annotations

import base64
import functools
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import threading
import unicodedata


MAX_STORED_TOPICS = 200
MAX_STORED_NOTES_PER_TOPIC = 256
MAX_STORED_PORTRAITS = 256

CROPPER = (Path(__file__).resolve().parent.parent / "Megumin_Desktop_Pet" / "build"
           / "MeguminDesktopPet.app" / "Contents" / "MacOS" / "MeguminDesktopPet")


def key(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def matches_key(k, raw_text, norm_text=None):
    """Match normalized key against text, using ASCII word boundaries for <=2-char ASCII keys."""
    if not isinstance(k, str) or len(k) <= 1 or not isinstance(raw_text, str) or not raw_text:
        return False
    if k.isascii() and len(k) <= 2:
        folded = unicodedata.normalize("NFKC", raw_text).casefold()
        return re.search(rf"(?<![a-z0-9]){re.escape(k.casefold())}(?![a-z0-9])", folded) is not None
    norm = key(raw_text) if norm_text is None else norm_text
    return bool(norm and k in norm)


@functools.lru_cache(maxsize=2)
def _supports_crop(path, mtime):
    # Older signed builds would interpret the flag as a normal app launch.
    return b"--crop-portraits" in path.read_bytes()


def crop_portraits(image, boxes, names):
    """No file paths, arbitrary commands, original pixels or provider-supplied image bytes in storage."""
    if not isinstance(boxes, dict) or not image or len(image) > 350000 or not CROPPER.is_file():
        return {}
    valid = {}
    for name, box in boxes.items():
        if name not in names or not isinstance(box, list) or len(box) != 4:
            continue
        if not all(type(x) in (int, float) and 0 <= x <= 1000 for x in box):
            continue
        top, left, bottom, right = box
        if top < bottom and left < right and (bottom - top) * (right - left) <= 200000:
            valid[key(name)] = box
        if len(valid) == 3:
            break
    if not valid:
        return {}
    try:
        if not _supports_crop(CROPPER, CROPPER.stat().st_mtime_ns):
            return {}
        packet = json.dumps({"image": image, "boxes": list(valid.values())}).encode()
        result = subprocess.run([str(CROPPER), "--crop-portraits"], input=packet,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=2, check=True, env={"PATH": "/usr/bin:/bin"})
        encoded = json.loads(result.stdout)
        if not isinstance(encoded, list) or len(encoded) != len(valid):
            return {}
        portraits = {}
        for name, blob in zip(valid, encoded):
            if not isinstance(blob, str) or not blob or blob == image:
                continue
            data = base64.b64decode(blob, validate=True)
            if data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9") and len(data) <= 65536:
                portraits[name] = data
        return portraits
    except (ValueError, TypeError, OSError, subprocess.SubprocessError) as exc:
        print(f"[Studio][PortraitCrop] skipped ({type(exc).__name__})", flush=True)
        return {}


class Library:
    """Sparse text index across sessions, no raw screen, OCR, title, path or dialogue columns."""

    def __init__(self, agent_path, enabled):
        path = Path(agent_path)
        self.path = (path.with_name("activity_memory.sqlite3" if path.name == "agent_state.sqlite3"
                                    else path.stem + "_activities.sqlite3") if str(path) != ":memory:" else None)
        self.enabled = enabled
        self._db = None
        self._closed = False
        self._lock = threading.RLock()
        self._titles = None

    def _open(self, create=False):
        if self._closed:
            return None
        if self._db is not None:
            return self._db
        if not create and (not self.path or not self.path.exists()):
            return None
        if self.path:
            if self.path.is_symlink():
                raise OSError("Unsafe activity library path")
            if not self.path.exists():
                self.path.parent.mkdir(parents=True, exist_ok=True)
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        db = sqlite3.connect(self.path or ":memory:", timeout=5.0, check_same_thread=False)
        try:
            if self.path:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("PRAGMA synchronous=NORMAL")
            db.executescript("""
                PRAGMA secure_delete=ON;
                PRAGMA foreign_keys=ON;
                PRAGMA trusted_schema=OFF;
                CREATE TABLE IF NOT EXISTS topics(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, k TEXT NOT NULL UNIQUE, topic TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS notes(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
                    k TEXT NOT NULL, label TEXT NOT NULL, detail TEXT NOT NULL,
                    updated REAL NOT NULL, hits INTEGER NOT NULL DEFAULT 1,
                    UNIQUE(owner,k));
                CREATE TABLE IF NOT EXISTS portraits(
                    note INTEGER PRIMARY KEY REFERENCES notes(id) ON DELETE CASCADE,
                    jpeg BLOB NOT NULL CHECK(length(jpeg)<=65536));
                CREATE TABLE IF NOT EXISTS preferences(
                    id INTEGER PRIMARY KEY CHECK(id=1), portraits_enabled INTEGER NOT NULL);
            """)
        except Exception:
            db.close()
            raise
        self._db = db
        return db

    def close(self):
        with self._lock:
            self._closed = True
            if self._db is not None:
                self._db.close()
                self._db = None
            self._titles = None

    def _prune_locked(self, db, tid):
        max_notes = int(MAX_STORED_NOTES_PER_TOPIC)
        if max_notes > 0:
            note_count = db.execute("SELECT COUNT(*) FROM notes WHERE owner=?", (tid,)).fetchone()[0]
            if note_count > max_notes:
                db.execute("""
                    DELETE FROM notes WHERE id IN (
                        SELECT id FROM notes WHERE owner=?
                        ORDER BY hits ASC, updated ASC, id ASC
                        LIMIT ?
                    )
                """, (tid, note_count - max_notes))
        max_topics = int(MAX_STORED_TOPICS)
        if max_topics > 0:
            topic_count = db.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
            if topic_count > max_topics:
                db.execute("""
                    DELETE FROM topics WHERE id IN (
                        SELECT t.id FROM topics t
                        LEFT JOIN notes n ON n.owner=t.id
                        GROUP BY t.id
                        ORDER BY COALESCE(MAX(n.updated), -1e300) ASC, t.id ASC
                        LIMIT ?
                    )
                """, (topic_count - max_topics,))
        max_portraits = int(MAX_STORED_PORTRAITS)
        if max_portraits > 0:
            portrait_count = db.execute("SELECT COUNT(*) FROM portraits").fetchone()[0]
            if portrait_count > max_portraits:
                db.execute("""
                    DELETE FROM portraits WHERE note IN (
                        SELECT p.note FROM portraits p
                        JOIN notes n ON n.id=p.note
                        ORDER BY n.updated ASC, p.note ASC
                        LIMIT ?
                    )
                """, (portrait_count - max_portraits,))

    @property
    def portraits_enabled(self):
        with self._lock:
            db = self._open()
            row = db and db.execute("SELECT portraits_enabled FROM preferences WHERE id=1").fetchone()
            return bool(row[0]) if row else True

    def save(self, delta, created, crops, gist=""):
        """Apply a single accepted delta, without storing source messages or repeated batches."""
        if not self.enabled() or not delta.get("notes") or not math.isfinite(created):
            return
        topic = delta["topic"]
        with self._lock:
            db = self._open(create=True)
            if not db:
                return
            with db:
                db.execute("INSERT OR IGNORE INTO topics(k,topic) VALUES (?,?)", (key(topic), topic))
                tid = db.execute("SELECT id FROM topics WHERE k=?", (key(topic),)).fetchone()[0]
                if gist:
                    norm_gist = key(gist)
                    if norm_gist:
                        hit_ids = [
                            (nid,)
                            for nid, nk in db.execute(
                                "SELECT id, k FROM notes WHERE owner=? AND length(k)>1 AND instr(?,k)>0",
                                (tid, norm_gist),
                            )
                            if matches_key(nk, gist, norm_gist)
                        ]
                        if hit_ids:
                            db.executemany("UPDATE notes SET hits=hits+1 WHERE id=?", hit_ids)
                for label, fact in delta["notes"].items():
                    k = key(label)
                    changed = db.execute("""
                      INSERT INTO notes(owner,k,label,detail,updated) VALUES (?,?,?,?,?)
                      ON CONFLICT(owner,k) DO UPDATE SET label=excluded.label, detail=excluded.detail,
                          updated=excluded.updated,hits=notes.hits+1
                      WHERE excluded.updated>=notes.updated
                    """, (tid, k, label, fact, created))
                    if changed.rowcount and k in crops and self.portraits_enabled:
                        db.execute("""INSERT OR IGNORE INTO portraits(note,jpeg)
                                      SELECT id,? FROM notes WHERE owner=? AND k=?""", (crops[k], tid, k))
                self._prune_locked(db, tid)
            self._titles = None

    def recall(self, title, query, *, chat=False, active=None, fragments=()):
        """Select one unambiguous work before reading detail. No image reads on this path."""
        if not self.enabled():
            return None
        with self._lock:
            db = self._open()
            if not db:
                return None
            if self._titles is None:
                self._titles = dict(db.execute("SELECT k,id FROM topics"))
            matched = set()
            for raw_cue in (title, query):
                if not raw_cue:
                    continue
                norm_cue = key(raw_cue)
                if not norm_cue:
                    continue
                names = [k for k in self._titles if matches_key(k, raw_cue, norm_cue)]
                if names:
                    longest = max(names, key=len)
                    if not all(k in longest for k in names):
                        return False
                    matched.add(self._titles[longest])
                    break
            if not matched and query and (chat or not active):
                norm_query = key(query)
                if norm_query:
                    matched = {
                        owner
                        for owner, nk in db.execute(
                            "SELECT owner, k FROM notes WHERE length(k)>1 AND instr(?,k)>0",
                            (norm_query,),
                        )
                        if matches_key(nk, query, norm_query)
                    }
            if chat and not active and not matched and fragments:
                # Bind literal fragments. No raw dialogue, OCR or search index is persisted.
                where = " OR ".join("instr(lower(detail),?)>0" for _ in fragments)
                matched = {row[0] for row in db.execute(
                    f"SELECT DISTINCT owner FROM notes WHERE {where} LIMIT 2", fragments)}
            if len(matched) > 1 and self._titles.get(active) in matched:
                matched = {self._titles[active]}
            if not matched and active:
                tid = self._titles.get(active)
                if tid:
                    matched.add(tid)
            if len(matched) != 1:
                return False if matched else None
            return self._load(db, matched.pop())

    def _load(self, db, tid):
        topic = db.execute("SELECT topic FROM topics WHERE id=?", (tid,)).fetchone()
        if not topic:
            return None
        rows = db.execute("SELECT k,label,detail,hits FROM notes WHERE owner=? ORDER BY updated,id", (tid,))
        return topic[0], list(rows)

    def missing_portraits(self, topic, notes):
        with self._lock:
            db = self._open()
            if not db:
                return notes
            existing = {row[0] for row in db.execute("""
                SELECT n.k FROM topics t JOIN notes n ON n.owner=t.id
                JOIN portraits p ON p.note=n.id WHERE t.k=?
            """, (key(topic),))}
            return [name for name in notes if key(name) not in existing]

    def references(self, topic, limit=2, *, cue=""):
        with self._lock:
            db = self._open()
            if not db or not self.enabled() or not self.portraits_enabled or limit <= 0:
                return []
            rows = list(db.execute("""
                SELECT n.id, n.k FROM topics t JOIN notes n ON n.owner=t.id
                JOIN portraits p ON p.note=n.id WHERE t.k=?
                ORDER BY n.hits DESC, n.updated DESC, n.id
            """, (key(topic),)))
            if not rows:
                return []
            if cue:
                norm_cue = key(cue)
                matched_ids = [nid for nid, nk in rows if matches_key(nk, cue, norm_cue)]
                other_ids = [nid for nid, nk in rows if not matches_key(nk, cue, norm_cue)]
                chosen = (matched_ids + other_ids)[:limit]
            else:
                chosen = [nid for nid, _ in rows[:limit]]
            if not chosen:
                return []
            placeholders = ",".join("?" for _ in chosen)
            by_id = {
                nid: (label, jpeg)
                for nid, label, jpeg in db.execute(
                    f"SELECT n.id, n.label, p.jpeg FROM notes n JOIN portraits p ON p.note=n.id WHERE n.id IN ({placeholders})",
                    chosen,
                )
            }
            return [by_id[nid] for nid in chosen if nid in by_id]

    def listing(self):
        with self._lock:
            db = self._open()
            items = {}
            if db:
                for tid, title, nid, label, detail, has_pic in db.execute("""
                    SELECT t.id,t.topic,n.id,n.label,n.detail,p.note IS NOT NULL
                    FROM topics t JOIN notes n ON n.owner=t.id LEFT JOIN portraits p ON p.note=n.id
                    ORDER BY n.updated DESC,n.id DESC
                """):
                    row = items.setdefault(tid, dict(id=tid, topic=title, notes=[]))
                    row["notes"].append(dict(id=nid, label=label, detail=detail, has_portrait=bool(has_pic)))
            return dict(ok=True, portraits_enabled=self.portraits_enabled, activities=list(items.values()))

    def portrait(self, note_id):
        with self._lock:
            db = self._open()
            row = db and db.execute("SELECT jpeg FROM portraits WHERE note=?", (note_id,)).fetchone()
            return row[0] if row else None

    def owner_key(self, action, item_id):
        with self._lock:
            db = self._open()
            if not db:
                return None
            sql = ("SELECT k FROM topics WHERE id=?" if action == "delete_topic" else
                   "SELECT t.k FROM topics t JOIN notes n ON n.owner=t.id WHERE n.id=?")
            row = db.execute(sql, (item_id,)).fetchone()
            return row[0] if row else None

    def mutate(self, action, item_id=None, enabled=None):
        with self._lock:
            if self._closed:
                return False
            db = self._open(create=action == "set_portraits")
            if not db:
                return action in ("clear", "delete_portraits")
            with db:
                if action == "set_portraits" and type(enabled) is bool:
                    db.execute("INSERT OR REPLACE INTO preferences VALUES(1,?)", (enabled,))
                elif action == "clear":
                    db.execute("DELETE FROM topics")
                elif action == "delete_portraits":
                    db.execute("DELETE FROM portraits")
                elif action in ("delete_topic", "delete_note") and type(item_id) is int:
                    sql = "DELETE FROM topics WHERE id=?" if action == "delete_topic" else "DELETE FROM notes WHERE id=?"
                    if db.execute(sql, (item_id,)).rowcount != 1:
                        return False
                    db.execute("DELETE FROM topics WHERE NOT EXISTS (SELECT 1 FROM notes WHERE owner=topics.id)")
                else:
                    return False
            self._titles = None
            return True
