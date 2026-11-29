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
        """)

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

def add_post(track_id, platform, remote_id, title, genre, template):
    with conn() as c:
        c.execute("""INSERT INTO posts(track_id,platform,remote_id,title,genre,template,day,ts)
                     VALUES(?,?,?,?,?,?,?,?)""",
                  (track_id, platform, remote_id, title, genre, template, today(),
                   datetime.datetime.utcnow().isoformat()))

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

def stale_posts(limit=50):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM posts WHERE remote_id IS NOT NULL AND day<? ORDER BY id DESC LIMIT ?",
            (today(), limit))]

def update_stats(post_id, views, likes):
    with conn() as c:
        c.execute("UPDATE posts SET views=?, likes=? WHERE id=?", (views, likes, post_id))

def genre_scores():
    with conn() as c:
        return {r[0]: (r[1] or 0) for r in c.execute(
            "SELECT genre, AVG(views) FROM posts WHERE genre IS NOT NULL AND platform='youtube' GROUP BY genre")}
