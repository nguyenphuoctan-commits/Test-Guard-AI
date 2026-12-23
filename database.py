"""Alert storage using SQLite."""
import sqlite3

import config as C
import demo_seats


class AlertDB:
    def __init__(self):
        C.ALERTS_DIR.mkdir(parents=True, exist_ok=True)
        C.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS cheating_incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_time TEXT NOT NULL,
                    video_name TEXT,
                    video_time TEXT,
                    frame_number INTEGER,
                    student_id INTEGER NOT NULL,
                    behavior TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    screenshot_path TEXT NOT NULL
                )""")
            if "session" not in {row[1] for row in c.execute("PRAGMA table_info(cheating_incidents)")}:
                c.execute("ALTER TABLE cheating_incidents ADD COLUMN session INTEGER")
            c.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY, video TEXT, started TEXT DEFAULT (datetime('now','localtime')));
                CREATE TABLE IF NOT EXISTS students (
                    session INTEGER, code TEXT, name TEXT, seat TEXT, track INTEGER,
                    PRIMARY KEY(session,code), UNIQUE(session,track));
                CREATE TABLE IF NOT EXISTS tracks (
                    session INTEGER, track INTEGER, x REAL, y REAL, PRIMARY KEY(session,track));
                CREATE INDEX IF NOT EXISTS incidents_session ON cheating_incidents(session,student_id);
            """)
        self.status = f"Database: SQLite ({C.DB_PATH.name})"

    def _conn(self):
        return sqlite3.connect(str(C.DB_PATH), timeout=10)

    def add_alert(self, **r) -> int:
        with self._conn() as c:
            cur = c.execute(
                """INSERT INTO cheating_incidents
                   (event_time, video_name, video_time, frame_number, student_id,
                    behavior, confidence, screenshot_path, session)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (r["event_time"], r.get("video_name", ""), r.get("video_time", ""),
                 r.get("frame_number", 0), int(r["student_id"]), r["behavior"],
                 float(r["confidence"]), r["screenshot_path"], r.get("session")))
            return cur.lastrowid

    def sessions(self):
        with self._conn() as c:
            return c.execute("SELECT id, video, started FROM sessions ORDER BY id DESC").fetchall()

    def start_session(self, video, previous, demo=False):
        with self._conn() as c:
            sid = c.execute("INSERT INTO sessions(video) VALUES (?)", (video,)).lastrowid
            if demo:
                c.executemany("INSERT INTO students(session,code,name,seat) VALUES (?,?,?,?)",
                              ((sid, *row) for row in demo_seats.roster()))
                return sid
            if previous and demo_seats.matches(c.execute(
                    "SELECT code,name,seat FROM students WHERE session=?", (previous,))):
                return sid
            c.execute("""INSERT INTO students(session,code,name,seat)
                         SELECT ?,code,name,seat FROM students WHERE session=?""", (sid, previous))
            if not previous:
                c.execute("DELETE FROM students WHERE session=0")
            return sid

    def replace_students(self, sid, roster):
        with self._conn() as c:
            c.execute("DELETE FROM students WHERE session=?", (sid,))
            c.executemany("INSERT INTO students(session,code,name,seat) VALUES (?,?,?,?)",
                          ((sid, *row) for row in roster))

    def save_tracks(self, sid, tracks, demo=False):
        with self._conn() as c:
            c.executemany("INSERT OR IGNORE INTO tracks VALUES (?,?,?,?)",
                          ((sid, *t) for t in tracks))
            if demo:
                return self._match_demo(c, sid, {t[0] for t in tracks})
            return 0

    def _match_demo(self, c, sid, new_ids=None, preview=False):
        if sid <= 0 or not demo_seats.matches(c.execute(
                "SELECT code,name,seat FROM students WHERE session=?", (sid,))):
            return 0
        tracks = c.execute("SELECT track,x,y FROM tracks WHERE session=?", (sid,)).fetchall()
        pairs = demo_seats.seats(tracks)
        if new_ids is None:
            # Old databases only retained the basename. Require the complete seat map.
            if len(pairs) != 14 or len(tracks) != 14 or not c.execute(
                    "SELECT 1 FROM sessions WHERE id=? AND video='Phong-thi.mp4'", (sid,)).fetchone():
                return 0
            if preview:
                return len(pairs)
        changed = 0
        for code, tid in pairs.items():
            if new_ids is None or tid in new_ids:
                changed += c.execute("""UPDATE OR IGNORE students SET track=?
                    WHERE session=? AND code=? AND track IS NULL""", (tid, sid, code)).rowcount
        return changed

    def match_saved_demo(self, sid, preview=False):
        with self._conn() as c:
            if not preview:
                c.execute("BEGIN IMMEDIATE")
            return self._match_demo(c, sid, preview=preview)

    def tracks(self, sid):
        with self._conn() as c:
            return c.execute("SELECT track,x,y FROM tracks WHERE session=? ORDER BY track", (sid,)).fetchall()

    def assign(self, sid, code, track):
        with self._conn() as c:
            if track is not None and not c.execute(
                    "SELECT 1 FROM tracks WHERE session=? AND track=?", (sid, track)).fetchone():
                raise ValueError("Unknown track for this video.")
            if c.execute("UPDATE students SET track=? WHERE session=? AND code=?",
                         (track, sid, code)).rowcount != 1:
                raise ValueError("Student not found.")

    def students(self, sid):
        with self._conn() as c:
            c.row_factory = sqlite3.Row
            return [dict(x) for x in c.execute("""
                SELECT s.*, (SELECT count(*) FROM cheating_incidents a
                    WHERE a.session=s.session AND a.student_id=s.track) AS alerts
                FROM students s WHERE session=? ORDER BY s.rowid""", (sid,))]

    def list_alerts(self, sid=None):
        with self._conn() as c:
            c.row_factory = sqlite3.Row
            return [dict(x) for x in c.execute("""
                SELECT a.*,s.name,s.code,s.seat FROM cheating_incidents a
                LEFT JOIN students s ON s.session=a.session AND s.track=a.student_id
                WHERE ? IS NULL OR coalesce(a.session,-1)=? ORDER BY a.id DESC""", (sid,sid))]
