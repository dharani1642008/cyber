
from flask import Flask, render_template, request, redirect, url_for, flash
from werkzeug.utils import secure_filename
from database import get_connection, create_database
import hashlib
import os

app = Flask(__name__)

app.secret_key = "fileguard-development-key"

app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024


def calculate_hash(file):

    sha256 = hashlib.sha256()

    for data in iter(lambda: file.read(4096), b""):
        sha256.update(data)

    return sha256.hexdigest()


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload():

    uploaded_file = request.files.get("file")

    if not uploaded_file or uploaded_file.filename == "":
        flash("Please select a file!")
        return redirect(url_for("home"))

    filename = secure_filename(uploaded_file.filename)

    if not filename:
        flash("Invalid filename!")
        return redirect(url_for("home"))

    file_hash = calculate_hash(uploaded_file.stream)

    con = get_connection()

    con.execute(
        "INSERT INTO files (filename, file_hash) VALUES (?, ?)",
        (filename, file_hash)
    )

    con.commit()
    con.close()

    flash("File uploaded and original hash saved!")
    return redirect(url_for("files"))


@app.route("/dashboard")
def dashboard():

    con = get_connection()

    total = con.execute(
        "SELECT COUNT(*) FROM files"
    ).fetchone()[0]

    verified = con.execute(
        "SELECT COUNT(*) FROM history WHERE status = 'Verified'"
    ).fetchone()[0]

    modified = con.execute(
        "SELECT COUNT(*) FROM history WHERE status = 'Modified'"
    ).fetchone()[0]

    recent = con.execute("""
        SELECT history.*, files.filename
        FROM history
        JOIN files ON history.file_id = files.id
        ORDER BY history.id DESC
        LIMIT 5
    """).fetchall()

    con.close()

    return render_template(
        "dashboard.html",
        total=total,
        verified=verified,
        modified=modified,
        recent=recent
    )


@app.route("/files")
def files():

    con = get_connection()

    all_files = con.execute("""
        SELECT * FROM files
        ORDER BY id DESC
    """).fetchall()

    con.close()

    return render_template("files.html", files=all_files)


@app.route("/verify/<int:file_id>", methods=["POST"])
def verify(file_id):

    uploaded_file = request.files.get("file")

    if not uploaded_file or uploaded_file.filename == "":
        flash("Please select a file to verify!")
        return redirect(url_for("files"))

    current_hash = calculate_hash(uploaded_file.stream)

    con = get_connection()

    original = con.execute(
        "SELECT * FROM files WHERE id = ?",
        (file_id,)
    ).fetchone()

    if original is None:
        con.close()
        flash("File record not found!")
        return redirect(url_for("files"))

    if current_hash == original["file_hash"]:
        status = "Verified"
    else:
        status = "Modified"

    con.execute("""
        INSERT INTO history (file_id, current_hash, status)
        VALUES (?, ?, ?)
    """, (file_id, current_hash, status))

    con.commit()
    con.close()

    if status == "Verified":
        flash("SUCCESS: File integrity verified!")
    else:
        flash("WARNING: File has been modified!")

    return redirect(url_for("history"))


@app.route("/history")
def history():

    con = get_connection()

    records = con.execute("""
        SELECT history.*, files.filename
        FROM history
        JOIN files ON history.file_id = files.id
        ORDER BY history.id DESC
    """).fetchall()

    con.close()

    return render_template("history.html", records=records)


@app.errorhandler(413)
def file_too_large(error):
    flash("File size must not exceed 10 MB!")
    return redirect(url_for("home"))


if __name__ == "__main__":
    create_database()
    app.run(debug=True)
