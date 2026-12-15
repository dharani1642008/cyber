
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from database import get_connection, create_database

import hashlib
import os

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "development-only-change-this")

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message = "Please login first."


class User(UserMixin):
    def __init__(self, user_id, name, email):
        self.id = str(user_id)
        self.name = name
        self.email = email


@login_manager.user_loader
def load_user(user_id):

    con = get_connection()

    user = con.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()

    con.close()

    if user:
        return User(user["id"], user["name"], user["email"])

    return None


@app.route("/register", methods=["GET", "POST"])
def register():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not name or len(name) > 100:
            flash("Please enter a valid name.")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("register"))

        con = get_connection()

        existing = con.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchone()

        if existing:
            con.close()
            flash("Email already registered!")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        con.execute("""
            INSERT INTO users (name, email, password)
            VALUES (?, ?, ?)
        """, (name, email, hashed_password))

        con.commit()
        con.close()

        flash("Registration successful! Please login.")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        email = request.form["email"].strip().lower()
        password = request.form["password"]

        con = get_connection()

        user = con.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()

        con.close()

        if user and check_password_hash(user["password"], password):

            login_user(User(user["id"], user["name"], user["email"]))

            return redirect(url_for("dashboard"))

        flash("Invalid email or password!")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():

    logout_user()
    flash("You have logged out successfully.")

    return redirect(url_for("login"))


def calculate_hash(file):

    sha256 = hashlib.sha256()

    for data in iter(lambda: file.read(4096), b""):
        sha256.update(data)

    return sha256.hexdigest()


@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():

    con = get_connection()

    total = con.execute(
        "SELECT COUNT(*) FROM files WHERE user_id = ?",
        (current_user.id,)
    ).fetchone()[0]

    verified = con.execute("""
        SELECT COUNT(*) FROM history
        JOIN files ON history.file_id = files.id
        WHERE files.user_id = ? AND history.status = 'Verified'
    """, (current_user.id,)).fetchone()[0]

    modified = con.execute("""
        SELECT COUNT(*) FROM history
        JOIN files ON history.file_id = files.id
        WHERE files.user_id = ? AND history.status = 'Modified'
    """, (current_user.id,)).fetchone()[0]

    con.close()

    return render_template(
        "dashboard.html",
        total=total,
        verified=verified,
        modified=modified,
        recent=[]
    )


@app.route("/upload", methods=["POST"])
@login_required
def upload():

    uploaded_file = request.files.get("file")

    if not uploaded_file or not uploaded_file.filename:
        flash("Please select a file!")
        return redirect(url_for("home"))

    filename = secure_filename(uploaded_file.filename)

    if not filename:
        flash("Invalid filename!")
        return redirect(url_for("home"))

    file_hash = calculate_hash(uploaded_file.stream)

    con = get_connection()

    con.execute("""
        INSERT INTO files (user_id, filename, file_hash)
        VALUES (?, ?, ?)
    """, (current_user.id, filename, file_hash))

    con.commit()
    con.close()

    flash("File registered successfully!")
    return redirect(url_for("files"))


@app.route("/files")
@login_required
def files():

    con = get_connection()

    all_files = con.execute("""
        SELECT * FROM files
        WHERE user_id = ?
        ORDER BY id DESC
    """, (current_user.id,)).fetchall()

    con.close()

    return render_template("files.html", files=all_files)


@app.route("/verify/<int:file_id>", methods=["POST"])
@login_required
def verify(file_id):

    uploaded_file = request.files.get("file")

    if not uploaded_file or not uploaded_file.filename:
        flash("Please select a file!")
        return redirect(url_for("files"))

    current_hash = calculate_hash(uploaded_file.stream)

    con = get_connection()

    original = con.execute("""
        SELECT * FROM files
        WHERE id = ? AND user_id = ?
    """, (file_id, current_user.id)).fetchone()

    if original is None:
        con.close()
        flash("File not found!")
        return redirect(url_for("files"))

    status = (
        "Verified"
        if current_hash == original["file_hash"]
        else "Modified"
    )

    con.execute("""
        INSERT INTO history (file_id, current_hash, status)
        VALUES (?, ?, ?)
    """, (file_id, current_hash, status))

    con.commit()
    con.close()

    flash("Integrity verified!" if status == "Verified"
          else "Warning! File has been modified.")

    return redirect(url_for("history"))


@app.route("/history")
@login_required
def history():

    con = get_connection()

    records = con.execute("""
        SELECT history.*, files.filename
        FROM history
        JOIN files ON history.file_id = files.id
        WHERE files.user_id = ?
        ORDER BY history.id DESC
    """, (current_user.id,)).fetchall()

    con.close()

    return render_template("history.html", records=records)


@app.errorhandler(413)
def file_too_large(error):
    flash("File size must not exceed 10 MB.")
    return redirect(url_for("files"))


if __name__ == "__main__":
    create_database()
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    app.run(debug=True)
