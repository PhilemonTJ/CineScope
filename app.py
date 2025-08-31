from flask import Flask, render_template, request, redirect, url_for, jsonify, make_response, abort
import os
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

app = Flask(__name__)

# ---- Config ----
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "cinescope.db"
GA_MEASUREMENT_ID = os.getenv("GA_MEASUREMENT_ID", "").strip()


# ---- Load movies and tv_shows data ----
import json

with open(BASE_DIR / "data" / "movies.json") as f:
    MOVIES = json.load(f)

with open(BASE_DIR / "data" / "tv_shows.json") as f:
    TV_SHOWS = json.load(f)


# ---- DB helpers ----
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            started_at TEXT NOT NULL,
            user_agent TEXT,
            ip TEXT
        );
        CREATE TABLE IF NOT EXISTS page_views (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            path TEXT NOT NULL,
            ts TEXT NOT NULL,
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        );
        CREATE TABLE IF NOT EXISTS clicks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            item_type TEXT NOT NULL, -- 'movie' or 'tv'
            item_id TEXT NOT NULL,
            title TEXT NOT NULL,
            ts TEXT NOT NULL,
            FOREIGN KEY (session_id) REFERENCES sessions(id)
        );
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            ts TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()

init_db()

# ---- Analytics Middleware ----
@app.before_request
def ensure_session_and_log_view():
    # Skip static files
    if request.path.startswith('/static'):
        return

    # Ensure session cookie
    session_id = request.cookies.get('cs_session_id')
    if not session_id:
        session_id = str(uuid.uuid4())
        # create session
        conn = get_db()
        conn.execute("INSERT OR REPLACE INTO sessions (id, started_at, user_agent, ip) VALUES (?, ?, ?, ?)",
                     (session_id, datetime.utcnow().isoformat(), request.headers.get('User-Agent', ''), request.remote_addr))
        conn.commit()
        conn.close()
        # set cookie in response later
        request.cs_set_cookie = session_id
    else:
        request.cs_set_cookie = None

    # Log page view
    conn = get_db()
    conn.execute("INSERT INTO page_views (session_id, path, ts) VALUES (?, ?, ?)",
                 (session_id, request.path, datetime.now().isoformat()))
    conn.commit()
    conn.close()

@app.after_request
def set_cookie(response):
    if getattr(request, 'cs_set_cookie', None):
        response.set_cookie('cs_session_id', request.cs_set_cookie, max_age=60*60*24*7, httponly=True, samesite='Lax')
    return response

# ---- Utility: local-only dashboard access ----
def is_local_request():
    host = request.host.split(':')[0]
    ip = request.remote_addr or ''
    return host in ('127.0.0.1', 'localhost') or ip.startswith('127.') or ip == '::1'

# ---- Routes ----
@app.route('/')
def home():
    return render_template('home.html', ga_id=GA_MEASUREMENT_ID, active='home')

@app.route('/movies')
def movies():
    return render_template('movies.html', items=MOVIES, ga_id=GA_MEASUREMENT_ID, active='movies')

@app.route('/tv')
def tv():
    return render_template('tv.html', items=TV_SHOWS, ga_id=GA_MEASUREMENT_ID, active='tv')

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    msg = None
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        message = request.form.get('message', '').strip()
        if name and email and message:
            conn = get_db()
            conn.execute("INSERT INTO feedback (name, email, message, ts) VALUES (?, ?, ?, ?)",
                         (name, email, message, datetime.utcnow().isoformat()))
            conn.commit()
            conn.close()
            msg = "Thanks for your feedback!"
        else:
            msg = "Please fill in all fields."
    return render_template('contact.html', msg=msg, ga_id=GA_MEASUREMENT_ID, active='contact')

@app.post('/track-click')
def track_click():
    data = request.get_json(force=True, silent=True) or {}
    item_type = data.get('item_type')
    item_id = data.get('item_id')
    title = data.get('title')
    session_id = request.cookies.get('cs_session_id') or str(uuid.uuid4())
    if not (item_type and item_id and title):
        return jsonify({"ok": False}), 400
    conn = get_db()
    conn.execute("INSERT INTO clicks (session_id, item_type, item_id, title, ts) VALUES (?, ?, ?, ?, ?)",
                 (session_id, item_type, item_id, title, datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})

@app.route('/dashboard')
def dashboard():
    # Restrict to local access (per requirement)
    if not is_local_request():
        abort(403)

    conn = get_db()
    cur = conn.cursor()

    # Page views per page
    cur.execute("""
        SELECT path, COUNT(*) as views
        FROM page_views
        GROUP BY path
        ORDER BY views DESC
    """)
    per_page = cur.fetchall()

    # Movies vs TV views (by path)
    cur.execute("""
        SELECT SUM(CASE WHEN path='/movies' THEN 1 ELSE 0 END) as movies_views,
               SUM(CASE WHEN path='/tv' THEN 1 ELSE 0 END) as tv_views
        FROM page_views
    """)
    mv_tv = cur.fetchone()

    # Top clicked items
    cur.execute("""
        SELECT title, item_type, COUNT(*) as clicks
        FROM clicks
        GROUP BY title, item_type
        ORDER BY clicks DESC
        LIMIT 10
    """)
    top_clicked = cur.fetchall()

    # Total visits = distinct sessions
    cur.execute("SELECT COUNT(DISTINCT session_id) FROM page_views")
    total_visits = cur.fetchone()[0] or 0

    # Bounce rate: sessions with only 1 page view / total sessions
    cur.execute("""
        WITH counts AS (
            SELECT session_id, COUNT(*) as pv
            FROM page_views
            GROUP BY session_id
        )
        SELECT
            SUM(CASE WHEN pv = 1 THEN 1 ELSE 0 END) * 1.0 / COUNT(*) AS bounce_rate
        FROM counts
    """)
    bounce_rate = cur.fetchone()[0] or 0.0

    # Avg session duration: max(ts) - min(ts) per session, averaged
    cur.execute("""
        WITH span AS (
            SELECT session_id,
                   MIN(datetime(ts)) as start_ts,
                   MAX(datetime(ts)) as end_ts
            FROM page_views
            GROUP BY session_id
        )
        SELECT AVG((julianday(end_ts) - julianday(start_ts)) * 24 * 60) as avg_minutes
        FROM span
    """)
    avg_session_minutes = cur.fetchone()[0] or 0.0

    conn.close()

    # Prepare data for chart
    movies_views = mv_tv[0] if mv_tv else 0
    tv_views = mv_tv[1] if mv_tv else 0

    return render_template(
        'dashboard.html',
        per_page=per_page,
        movies_views=int(movies_views or 0),
        tv_views=int(tv_views or 0),
        top_clicked=top_clicked,
        total_visits=int(total_visits or 0),
        bounce_rate=float(bounce_rate or 0.0),
        avg_session_minutes=round(float(avg_session_minutes or 0.0), 2),
        ga_id=GA_MEASUREMENT_ID,
        active='dashboard'
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
