"""Mini Journal: a small Flask app for journal entries, schedule and reminders."""
import os
import secrets
import sqlite3
from datetime import date, datetime
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    content TEXT NOT NULL,
    created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS schedule (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    date TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    text TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0);
"""


def load_secret_key(data_dir):
    """Use SECRET_KEY if set, otherwise create a random key once and reuse it."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = data_dir / "secret_key"
    try:
        with open(path, "x") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return path.read_text()


def create_app(data_dir=None):
    app = Flask(__name__)
    data_dir = Path(data_dir or BASE_DIR / "data")
    data_dir.mkdir(parents=True, exist_ok=True)
    database = data_dir / "app.db"
    app.config.update(SECRET_KEY=load_secret_key(data_dir),
                      SESSION_COOKIE_SAMESITE="Lax",
                      MAX_CONTENT_LENGTH=64 * 1024)

    conn = sqlite3.connect(database)
    conn.executescript(SCHEMA)
    conn.close()

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(database)
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        if "db" in g:
            g.pop("db").close()

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            sent = request.form.get("csrf", "")
            expected = session.get("csrf", "")
            if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
                abort(400)

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def run(sql, *params):
        with db() as conn:
            conn.execute(sql, params)

    def rows(sql, *params):
        return db().execute(sql, params).fetchall()

    @app.route("/")
    @login_required
    def home():
        return render_template("home.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if not 3 <= len(username) <= 30 or len(password) < 8:
                flash("Use a username of 3-30 characters and a password of 8 or more.", "error")
            else:
                try:
                    run("INSERT INTO users (username, password) VALUES (?, ?)",
                        username, generate_password_hash(password))
                    flash("Registered! Please log in.", "success")
                    return redirect(url_for("login"))
                except sqlite3.IntegrityError:
                    flash("Username already exists.", "error")
        return render_template("auth.html", mode="Register")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            user = db().execute("SELECT * FROM users WHERE username = ?",
                                (username,)).fetchone()
            if user and check_password_hash(user["password"], request.form.get("password", "")):
                session.clear()
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                return redirect(url_for("home"))
            flash("Invalid username or password.", "error")
        return render_template("auth.html", mode="Login")

    @app.post("/logout")
    def logout():
        session.clear()
        flash("Logged out.", "success")
        return redirect(url_for("login"))

    @app.route("/journal", methods=["GET", "POST"])
    @login_required
    def journal():
        if request.method == "POST":
            content = request.form.get("content", "").strip()
            if content:
                run("INSERT INTO entries (user_id, content, created) VALUES (?, ?, ?)",
                    session["user_id"], content, datetime.now().strftime("%Y-%m-%d %H:%M"))
            return redirect(url_for("journal"))
        return render_template("journal.html", entries=rows(
            "SELECT * FROM entries WHERE user_id = ? ORDER BY id DESC", session["user_id"]))

    @app.route("/schedule", methods=["GET", "POST"])
    @login_required
    def schedule():
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            day = request.form.get("date", "")
            try:
                date.fromisoformat(day)
            except ValueError:
                day = ""
            if title and day:
                run("INSERT INTO schedule (user_id, title, date) VALUES (?, ?, ?)",
                    session["user_id"], title, day)
            else:
                flash("Enter a title and a valid date.", "error")
            return redirect(url_for("schedule"))
        return render_template("schedule.html", items=rows(
            "SELECT * FROM schedule WHERE user_id = ? ORDER BY date, id", session["user_id"]))

    @app.route("/reminders", methods=["GET", "POST"])
    @login_required
    def reminders():
        if request.method == "POST":
            text = request.form.get("text", "").strip()
            if text:
                run("INSERT INTO reminders (user_id, text) VALUES (?, ?)",
                    session["user_id"], text)
            return redirect(url_for("reminders"))
        return render_template("reminders.html", items=rows(
            "SELECT * FROM reminders WHERE user_id = ? ORDER BY done, id", session["user_id"]))

    @app.post("/reminders/<int:item_id>/toggle")
    @login_required
    def toggle(item_id):
        run("UPDATE reminders SET done = 1 - done WHERE id = ? AND user_id = ?",
            item_id, session["user_id"])
        return redirect(url_for("reminders"))

    # One delete route per table, limited to the logged-in user's own rows.
    delete_sql = {
        "journal": "DELETE FROM entries WHERE id = ? AND user_id = ?",
        "schedule": "DELETE FROM schedule WHERE id = ? AND user_id = ?",
        "reminders": "DELETE FROM reminders WHERE id = ? AND user_id = ?",
    }

    @app.post("/<any(journal, schedule, reminders):page>/<int:item_id>/delete")
    @login_required
    def delete(page, item_id):
        run(delete_sql[page], item_id, session["user_id"])
        return redirect(url_for(page))

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
