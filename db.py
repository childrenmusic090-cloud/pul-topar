import sqlite3, json, datetime, os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.db")

def conn():
    c = sqlite3.connect(PATH)
    c.row_factory = sqlite3.Row
    return c

def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS tracks(
            id TEXT PRIMARY KEY, source TEXT, title TEXT, artist TEXT,
            license TEXT, page TEXT, audio_url TEXT, genre TEXT, uses INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS posts(
            id INTEGER PRIMARY KEY AUTOINCREMENT, track_id TEXT, platform TEXT,
            remote_id TEXT, title TEXT, genre TEXT, template TEXT, day TEXT,
            ts TEXT, views INTEGER DEFAULT 0, likes INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS trends(day TEXT PRIMARY KEY, data TEXT);
        CREATE TABLE IF NOT EXISTS llm_stats(provider TEXT PRIMARY KEY, ok INTEGER DEFAULT 0, fail INTEGER DEFAULT 0,
            last_error TEXT, last_ts TEXT, cooldown_until REAL DEFAULT 0);
        """)
        for col in ("pub_hour INTEGER", "kind TEXT", "pub_at TEXT"):     # migrations for old state.db
            try:
                c.execute(f"ALTER TABLE posts ADD COLUMN {col}")
            except sqlite3.OperationalError:
                pass

def today():
    return datetime.datetime.utcnow().strftime("%Y-%m-%d")

def count_today(platform):
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM posts WHERE platform=? AND day=?",
                         (platform, today())).fetchone()[0]

def add_track(t):
    with conn() as c:
        c.execute("""INSERT OR IGNORE INTO tracks(id,source,title,artist,license,page,audio_url,genre)
                     VALUES(:id,:source,:title,:artist,:license,:page,:audio_url,:genre)""", t)

def available_tracks(genre):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM tracks WHERE genre=? AND uses<2", (genre,))]

def bump_use(track_id, delta=1):
    with conn() as c:
        c.execute("UPDATE tracks SET uses=MAX(0,uses+?) WHERE id=?", (delta, track_id))

def add_post(track_id, platform, remote_id, title, genre, template,
             pub_hour=None, kind="short", pub_at=None):
    with conn() as c:
        c.execute("""INSERT INTO posts(track_id,platform,remote_id,title,genre,template,day,ts,pub_hour,kind,pub_at)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                  (track_id, platform, remote_id, title, genre, template, today(),
                   datetime.datetime.utcnow().isoformat(), pub_hour, kind, pub_at))

def recent_titles(n=200):
    with conn() as c:
        return {r[0].lower() for r in c.execute(
            "SELECT title FROM posts ORDER BY id DESC LIMIT ?", (n,))}

def get_trend(day):
    with conn() as c:
        r = c.execute("SELECT data FROM trends WHERE day=?", (day,)).fetchone()
        return json.loads(r[0]) if r else None

def save_trend(day, data):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO trends(day,data) VALUES(?,?)", (day, json.dumps(data)))

def _cutoff(days=2):
    return (datetime.datetime.utcnow() - datetime.timedelta(days=days)).strftime("%Y-%m-%d")

def stale_posts(limit=50):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM posts WHERE remote_id IS NOT NULL AND day<=? ORDER BY id DESC LIMIT ?",
            (_cutoff(), limit))]

def update_stats(post_id, views, likes):
    with conn() as c:
        c.execute("UPDATE posts SET views=?, likes=? WHERE id=?", (views, likes, post_id))

def genre_scores():
    with conn() as c:
        return {r[0]: (r[1] or 0) for r in c.execute(
            "SELECT genre, AVG(views) FROM posts WHERE genre IS NOT NULL AND platform='youtube' GROUP BY genre")}

def hour_scores(kind="long"):
    """{publish_hour: (avg_views, n_posts)} for videos old enough to have real numbers."""
    with conn() as c:
        return {r[0]: (r[1] or 0, r[2]) for r in c.execute(
            "SELECT pub_hour, AVG(views), COUNT(*) FROM posts WHERE platform='youtube' AND kind=? "
            "AND pub_hour IS NOT NULL AND day<=? GROUP BY pub_hour", (kind, _cutoff(),))}

def style_scores():
    """{visual_style: avg_views} - template is stored as 'style:palette'."""
    with conn() as c:
        rows = c.execute("SELECT template, views FROM posts WHERE platform='youtube' AND template LIKE '%:%' "
                         "AND day<=?", (_cutoff(),)).fetchall()
    agg = {}
    for t, v in rows:
        agg.setdefault(t.split(":")[0], []).append(v or 0)
    return {k: sum(v) / len(v) for k, v in agg.items()}

def future_pub_slots():
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:00:00Z")
    with conn() as c:
        return [r[0] for r in c.execute(
            "SELECT pub_at FROM posts WHERE pub_at IS NOT NULL AND pub_at>=?", (now,))]

def upcoming_posts(limit=6):
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:00:00Z")
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT title, kind, pub_at FROM posts WHERE pub_at IS NOT NULL AND pub_at>=? ORDER BY pub_at LIMIT ?",
            (now, limit))]

def top_posts(limit=5):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT title, kind, views, likes FROM posts WHERE platform='youtube' ORDER BY views DESC LIMIT ?", (limit,))]

def total_posts():
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM posts WHERE platform='youtube'").fetchone()[0]

def recent_youtube_posts(limit=12):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id, remote_id, title, kind, pub_at, views, likes, ts FROM posts "
            "WHERE platform='youtube' AND remote_id IS NOT NULL ORDER BY id DESC LIMIT ?", (limit,))]

def recent_styles(n=3):
    """Video formats of the latest posts (template is 'style:palette') so the next one can be different."""
    with conn() as c:
        rows = c.execute("SELECT template FROM posts WHERE platform='youtube' AND template LIKE '%:%' "
                         "ORDER BY id DESC LIMIT 12").fetchall()
    out = []
    for (t,) in rows:
        s = t.split(":")[0]
        if s not in out:
            out.append(s)
        if len(out) >= n:
            break
    return out

def longs_in_last_days(n=6):
    since = (datetime.datetime.utcnow() - datetime.timedelta(days=n)).strftime("%Y-%m-%d")
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM posts WHERE platform='youtube' AND kind='long' AND day>=?", (since,)).fetchone()[0]

def llm_rows():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM llm_stats ORDER BY provider")]

def llm_record(provider, ok, error="", cooldown_s=0):
    import time
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO llm_stats(provider) VALUES(?)", (provider,))
        if ok:
            c.execute("UPDATE llm_stats SET ok=ok+1, last_ts=?, cooldown_until=0 WHERE provider=?",
                      (datetime.datetime.utcnow().isoformat(), provider))
        else:
            c.execute("UPDATE llm_stats SET fail=fail+1, last_error=?, last_ts=?, cooldown_until=? WHERE provider=?",
                      (error[:160], datetime.datetime.utcnow().isoformat(), time.time() + cooldown_s, provider))
