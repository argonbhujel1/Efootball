import os, random
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
cloudinary_url = os.environ.get("CLOUDINARY_URL", "").strip()
if cloudinary_url and not cloudinary_url.startswith("cloudinary://"):
    # Ignore malformed dashboard URLs so the website can still start.
    cloudinary_url = None
    os.environ.pop("CLOUDINARY_URL", None)
elif not cloudinary_url:
    cloudinary_url = None
    os.environ.pop("CLOUDINARY_URL", None)

import cloudinary
import cloudinary.uploader

app = Flask(__name__)
secret_key = os.environ.get("SECRET_KEY")
if os.environ.get("VERCEL") and not secret_key:
    raise RuntimeError("Set SECRET_KEY in Vercel Project Environment Variables.")
app.config["SECRET_KEY"] = secret_key or "local-development-only-change-me"
db_url = os.environ.get("DATABASE_URL")
if os.environ.get("VERCEL") and not db_url:
    raise RuntimeError("Set DATABASE_URL to your Neon PostgreSQL connection string in Vercel.")
db_url = db_url or "sqlite:///tournament.db"
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = os.path.join("static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
if cloudinary_url:
    cloudinary.config(cloudinary_url=cloudinary_url)
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
db = SQLAlchemy(app)

MAX_PLAYERS, ENTRY_FEE, FIRST_PRIZE = 24, 100, 1800
ALLOWED = {"png", "jpg", "jpeg", "webp"}

class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    game_id = db.Column(db.String(80), nullable=False)
    whatsapp = db.Column(db.String(30))
    proof = db.Column(db.String(255))
    status = db.Column(db.String(20), default="pending", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Match(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    round_name = db.Column(db.String(40), nullable=False)
    slot = db.Column(db.Integer, nullable=False)
    player1_id = db.Column(db.Integer, db.ForeignKey("player.id"))
    player2_id = db.Column(db.Integer, db.ForeignKey("player.id"))
    score1 = db.Column(db.Integer)
    score2 = db.Column(db.Integer)
    winner_id = db.Column(db.Integer, db.ForeignKey("player.id"))
    status = db.Column(db.String(20), default="scheduled")
    p1 = db.relationship("Player", foreign_keys=[player1_id])
    p2 = db.relationship("Player", foreign_keys=[player2_id])
    winner = db.relationship("Player", foreign_keys=[winner_id])

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

@app.context_processor
def inject_settings():
    return dict(max_players=MAX_PLAYERS, entry_fee=ENTRY_FEE, first_prize=FIRST_PRIZE)

@app.route("/")
def index():
    approved = Player.query.filter_by(status="approved").count()
    pending = Player.query.filter_by(status="pending").count()
    matches = Match.query.order_by(Match.id).all()
    return render_template("index.html", approved=approved, pending=pending, matches=matches)

@app.route("/register", methods=["GET", "POST"])
def register():
    approved = Player.query.filter_by(status="approved").count()
    pending = Player.query.filter_by(status="pending").count()
    if request.method == "POST":
        if approved + pending >= MAX_PLAYERS:
            flash("All 24 registration requests are received. Please contact the organizer.", "error")
            return redirect(url_for("register"))
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        game_id = request.form.get("game_id", "").strip()
        whatsapp = request.form.get("whatsapp", "").strip()
        if not all([name, phone, game_id]):
            flash("Please complete all required fields.", "error")
            return redirect(url_for("register"))
        if Player.query.filter_by(phone=phone).first():
            flash("This phone number has already been used.", "error")
            return redirect(url_for("register"))
        proof = request.files.get("proof")
        proof_name = None
        if proof and proof.filename:
            ext = proof.filename.rsplit(".", 1)[-1].lower()
            if ext not in ALLOWED:
                flash("Payment proof must be PNG, JPG or WEBP.", "error")
                return redirect(url_for("register"))
            if cloudinary_url:
                uploaded = cloudinary.uploader.upload(proof, folder="uucc-efootball/payment-proofs", resource_type="image")
                proof_name = uploaded["secure_url"]
            elif os.environ.get("VERCEL"):
                flash("Payment screenshot storage is not configured. Please contact the organizer.", "error")
                return redirect(url_for("register"))
            else:
                proof_name = secure_filename(f"{datetime.utcnow().timestamp()}_{proof.filename}")
                proof.save(os.path.join(app.config["UPLOAD_FOLDER"], proof_name))
        player = Player(name=name, phone=phone, game_id=game_id, whatsapp=whatsapp,
                        proof=proof_name, status="pending")
        db.session.add(player)
        db.session.commit()
        flash("Registration submitted. Your slot is pending admin payment verification.", "success")
        return redirect(url_for("index"))
    return render_template("register.html", occupied=approved + pending)

@app.route("/bracket")
def bracket():
    matches = Match.query.order_by(Match.id).all()
    return render_template("bracket.html", matches=matches)

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = os.environ.get("ADMIN_USERNAME")
        password = os.environ.get("ADMIN_PASSWORD")
        if not username or not password:
            flash("Admin credentials are not configured. Contact the site administrator.", "error")
            return render_template("login.html"), 503
        if request.form.get("username") == username and request.form.get("password") == password:
            session["admin"] = True
            return redirect(url_for("admin"))
        flash("Invalid login.", "error")
    return render_template("login.html")

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/admin")
@admin_required
def admin():
    players = Player.query.order_by(Player.created_at.desc()).all()
    matches = Match.query.order_by(Match.id).all()
    return render_template("admin.html", players=players, matches=matches)

@app.post("/admin/player/<int:player_id>/<action>")
@admin_required
def player_action(player_id, action):
    player = Player.query.get_or_404(player_id)
    if action == "approve":
        if Player.query.filter_by(status="approved").count() >= MAX_PLAYERS:
            flash("24 confirmed slots are already full.", "error")
        else:
            player.status = "approved"
            flash(f"{player.name} approved.", "success")
    elif action == "reject":
        player.status = "rejected"
        flash(f"{player.name} rejected.", "success")
    db.session.commit()
    return redirect(url_for("admin"))

@app.post("/admin/generate")
@admin_required
def generate():
    if Player.query.filter_by(status="approved").count() != MAX_PLAYERS:
        flash("You need exactly 24 approved players before generating the bracket.", "error")
        return redirect(url_for("admin"))
    if Match.query.count():
        flash("A bracket already exists. Clear it before generating another.", "error")
        return redirect(url_for("admin"))
    players = Player.query.filter_by(status="approved").all()
    random.shuffle(players)
    for i in range(8):
        db.session.add(Match(round_name="Preliminary", slot=i+1,
                             player1_id=players[i*2].id, player2_id=players[i*2+1].id))
    db.session.commit()
    flash("Preliminary fixtures generated. Eight players have first-round byes.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/match/<int:match_id>")
@admin_required
def update_match(match_id):
    match = Match.query.get_or_404(match_id)
    try:
        s1, s2 = int(request.form.get("score1")), int(request.form.get("score2"))
        if s1 < 0 or s2 < 0 or s1 == s2:
            raise ValueError()
    except (TypeError, ValueError):
        flash("Enter valid non-negative scores. Draws are not allowed in knockout matches.", "error")
        return redirect(url_for("admin"))
    match.score1, match.score2 = s1, s2
    match.winner_id = match.player1_id if s1 > s2 else match.player2_id
    match.status = "completed"
    db.session.commit()
    flash("Match result saved. Admin must arrange the next round manually.", "success")
    return redirect(url_for("admin"))

with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)
