import os, random, json, urllib.request
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename

cloudinary_url = os.environ.get("CLOUDINARY_URL", "").strip()
if cloudinary_url and not cloudinary_url.startswith("cloudinary://"):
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
if db_url.startswith("postgresql://"):
    db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = os.path.join("static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
if cloudinary_url:
    cloudinary.config(cloudinary_url=cloudinary_url)
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
db = SQLAlchemy(app)

MAX_PLAYERS, ENTRY_FEE, FIRST_PRIZE = 24, 100, 1400
SECOND_PRIZE, THIRD_PRIZE = 700, 400
FREEFIRE_MAX_PLAYERS, FREEFIRE_ENTRY_FEE = 48, 100
FREEFIRE_FIRST_PRIZE, FREEFIRE_SECOND_PRIZE, FREEFIRE_THIRD_PRIZE = 2400, 1440, 960
ALLOWED = {"png", "jpg", "jpeg", "webp"}

class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    game_id = db.Column(db.String(80), nullable=False)
    whatsapp = db.Column(db.String(30))
    proof = db.Column(db.Text)
    status = db.Column(db.String(20), default="pending", nullable=False)
    group_no = db.Column(db.Integer)
    played = db.Column(db.Integer, default=0, nullable=False)
    wins = db.Column(db.Integer, default=0, nullable=False)
    draws = db.Column(db.Integer, default=0, nullable=False)
    losses = db.Column(db.Integer, default=0, nullable=False)
    points = db.Column(db.Integer, default=0, nullable=False)
    goals_for = db.Column(db.Integer, default=0, nullable=False)
    goals_against = db.Column(db.Integer, default=0, nullable=False)
    goal_difference = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class FreeFirePlayer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    game_id = db.Column(db.String(80), nullable=False)
    whatsapp = db.Column(db.String(30))
    proof = db.Column(db.Text)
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

class SiteSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    payment_qr = db.Column(db.Text)
    site_logo = db.Column(db.Text)
    sponsor_uucc = db.Column(db.Text)
    sponsor_mobile_clinic = db.Column(db.Text)
    google_sheet_webhook = db.Column(db.Text)

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

def setting():
    item = SiteSetting.query.first()
    if not item:
        item = SiteSetting(payment_qr=None)
        db.session.add(item)
        db.session.commit()
    return item

def sync_google_sheet(game=None, player=None, event="SYNC"):
    """Publish a complete snapshot of both tournaments to the connected Google Sheet."""
    endpoint = setting().google_sheet_webhook
    if not endpoint:
        return
    try:
        efootball = Player.query.order_by(Player.created_at.asc()).all()
        freefire = FreeFirePlayer.query.order_by(FreeFirePlayer.created_at.asc()).all()
        matches = Match.query.order_by(Match.id.asc()).all()
        efootball_rows = [{
            "Registration ID": p.id, "Name": p.name, "Phone": p.phone,
            "WhatsApp": p.whatsapp or "", "eFootball Game ID": p.game_id,
            "Payment Proof": p.proof or "", "Payment Status": p.status,
            "Group": ("Group " + chr(64+p.group_no)) if p.group_no else "",
            "Registered At": p.created_at.isoformat() if p.created_at else ""
        } for p in efootball]
        freefire_rows = [{
            "Registration ID": p.id, "Name": p.name, "Phone": p.phone,
            "WhatsApp": p.whatsapp or "", "Free Fire UID": p.game_id,
            "Payment Proof": p.proof or "", "Payment Status": p.status,
            "Registered At": p.created_at.isoformat() if p.created_at else ""
        } for p in freefire]
        match_rows = [{
            "Match ID": m.id, "Stage": m.round_name, "Match": m.slot,
            "Player 1": m.p1.name if m.p1 else "TBD",
            "Player 1 Game ID": m.p1.game_id if m.p1 else "",
            "Player 2": m.p2.name if m.p2 else "TBD",
            "Player 2 Game ID": m.p2.game_id if m.p2 else "",
            "Score 1": m.score1 if m.score1 is not None else "",
            "Score 2": m.score2 if m.score2 is not None else "",
            "Winner": m.winner.name if m.winner else "",
            "Status": m.status
        } for m in matches]
        standing_rows = []
        for group_no in range(1, 9):
            for rank, item in enumerate(group_standings(group_no), 1):
                p = item["player"]
                standing_rows.append({
                    "Group": "Group " + chr(64+group_no), "Rank": rank,
                    "Player": p.name, "Game ID": p.game_id,
                    "Played": p.played, "Wins": p.wins, "Draws": p.draws,
                    "Losses": p.losses, "Points": p.points,
                    "Goals For": p.goals_for, "Goals Against": p.goals_against,
                    "Goal Difference": p.goal_difference
                })
        final_match = Match.query.filter_by(round_name="Final", status="completed").first()
        summary_rows = [
            {"Metric": "eFootball confirmed", "Value": Player.query.filter_by(status="confirmed").count()},
            {"Metric": "eFootball pending", "Value": Player.query.filter_by(status="pending").count()},
            {"Metric": "eFootball total registrations", "Value": len(efootball)},
            {"Metric": "Free Fire confirmed", "Value": FreeFirePlayer.query.filter_by(status="confirmed").count()},
            {"Metric": "Free Fire pending", "Value": FreeFirePlayer.query.filter_by(status="pending").count()},
            {"Metric": "Free Fire total registrations", "Value": len(freefire)},
            {"Metric": "eFootball champion", "Value": final_match.winner.name if final_match and final_match.winner else "Not decided"},
            {"Metric": "eFootball 1st prize (NPR)", "Value": FIRST_PRIZE},
            {"Metric": "eFootball 2nd prize (NPR)", "Value": SECOND_PRIZE},
            {"Metric": "eFootball 3rd prize (NPR)", "Value": THIRD_PRIZE},
            {"Metric": "Free Fire 1st prize (NPR)", "Value": FREEFIRE_FIRST_PRIZE},
            {"Metric": "Free Fire 2nd prize (NPR)", "Value": FREEFIRE_SECOND_PRIZE},
            {"Metric": "Free Fire 3rd prize (NPR)", "Value": FREEFIRE_THIRD_PRIZE},
            {"Metric": "Payment QR URL", "Value": setting().payment_qr or ""},
            {"Metric": "Last sync event", "Value": event}
        ]
        payload = {
            "event": event, "updated_at": datetime.utcnow().isoformat() + "Z",
            "sheets": {
                "eFootball Registrations": efootball_rows,
                "Free Fire Registrations": freefire_rows,
                "Groups & Standings": standing_rows,
                "Matches & Results": match_rows,
                "Tournament Summary": summary_rows
            }
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(endpoint, data=data, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=15) as response:
            response.read()
    except Exception as exc:
        app.logger.warning("Google Sheets full sync failed: %s", exc)

def assign_group(player):
    """Assign each newly confirmed player to the least-filled group immediately."""
    if player.group_no:
        return
    counts = {n: Player.query.filter_by(status="confirmed", group_no=n).count() for n in range(1, 9)}
    available = [n for n, count in counts.items() if count < 3]
    if available:
        player.group_no = min(available, key=lambda n: (counts[n], n))


def group_players(group_no):
    return Player.query.filter_by(status="confirmed", group_no=group_no).order_by(Player.name).all()

def group_standings(group_no):
    players = group_players(group_no)
    stats = [{
        "player": p, "pts": p.points, "played": p.played,
        "wins": p.wins, "draws": p.draws, "losses": p.losses,
        "gf": p.goals_for, "ga": p.goals_against, "gd": p.goal_difference
    } for p in players]
    return sorted(stats, key=lambda s: (s["pts"], s["gd"], s["gf"], s["player"].name), reverse=True)

def advance_tournament():
    """Progression is deliberately admin-controlled; scoring never creates fixtures."""
    return



@app.context_processor
def inject_settings():
    return dict(max_players=MAX_PLAYERS, entry_fee=ENTRY_FEE, first_prize=FIRST_PRIZE, freefire_max_players=FREEFIRE_MAX_PLAYERS, freefire_entry_fee=FREEFIRE_ENTRY_FEE, freefire_first_prize=FREEFIRE_FIRST_PRIZE, freefire_second_prize=FREEFIRE_SECOND_PRIZE, freefire_third_prize=FREEFIRE_THIRD_PRIZE, site_setting=setting())

@app.route("/")
def index():
    confirmed = Player.query.filter_by(status="confirmed").count()
    booked = Player.query.filter(Player.status.in_(["pending", "confirmed"])).count()
    matches = Match.query.order_by(Match.id).all()
    qr = setting().payment_qr
    players = Player.query.filter(Player.status.in_(["pending", "confirmed"])).order_by(Player.created_at.asc()).all()
    return render_template("index.html", approved=confirmed, pending=Player.query.filter_by(status="pending").count(), booked=booked, matches=matches, payment_qr=qr, players=players)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        flash("eFootball registration is closed. All registered players will receive their entry fee refund by the end of today.", "error")
        return redirect(url_for("index"))
    occupied = Player.query.filter(Player.status.in_(["pending", "confirmed"])).count()
    qr = setting().payment_qr
    if request.method == "POST":
        if occupied >= MAX_PLAYERS:
            flash("All 24 slots are full.", "error")
            return redirect(url_for("register"))
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        game_id = request.form.get("game_id", "").strip()
        whatsapp = request.form.get("whatsapp", "").strip()
        if not all([name, phone, game_id]):
            flash("Please complete all required fields.", "error")
            return redirect(url_for("register"))
        if Player.query.filter(Player.phone == phone, Player.status.in_(["pending", "confirmed"])).first():
            flash("This phone number has already been used.", "error")
            return redirect(url_for("register"))
        proof = request.files.get("proof")
        proof_name = None
        if not proof or not proof.filename:
            flash("Upload your payment screenshot to book a slot.", "error")
            return redirect(url_for("register"))
        if proof and proof.filename:
            ext = proof.filename.rsplit(".", 1)[-1].lower()
            if ext not in ALLOWED:
                flash("Payment proof must be PNG, JPG or WEBP.", "error")
                return redirect(url_for("register"))
            if cloudinary_url:
                uploaded = cloudinary.uploader.upload(proof, folder="uucc-efootball/payment-proofs", resource_type="image")
                proof_name = uploaded["secure_url"]
            elif os.environ.get("VERCEL"):
                flash("Screenshot storage is not configured. Contact the organizer.", "error")
                return redirect(url_for("register"))
            else:
                proof_name = secure_filename(f"{datetime.utcnow().timestamp()}_{proof.filename}")
                proof.save(os.path.join(app.config["UPLOAD_FOLDER"], proof_name))
        player = Player(name=name, phone=phone, game_id=game_id, whatsapp=whatsapp,
                        proof=proof_name, status="pending")
        db.session.add(player)
        db.session.commit()
        sync_google_sheet("eFootball", player, "REGISTERED")
        flash("Your slot is booked and awaiting admin payment verification.", "success")
        return redirect(url_for("index"))
    return render_template("register.html", occupied=occupied, payment_qr=qr)


@app.route("/freefire")
def freefire():
    booked = FreeFirePlayer.query.filter(FreeFirePlayer.status.in_(["pending", "confirmed"])).count()
    players = FreeFirePlayer.query.filter(FreeFirePlayer.status.in_(["pending", "confirmed"])).order_by(FreeFirePlayer.created_at.asc()).all()
    return render_template("freefire.html", booked=booked, pending=FreeFirePlayer.query.filter_by(status="pending").count(), confirmed=FreeFirePlayer.query.filter_by(status="confirmed").count(), players=players)

@app.route("/freefire/register", methods=["GET", "POST"])
def freefire_register():
    occupied = FreeFirePlayer.query.filter(FreeFirePlayer.status.in_(["pending", "confirmed"])).count()
    qr = setting().payment_qr
    if request.method == "POST":
        if occupied >= FREEFIRE_MAX_PLAYERS:
            flash("All 48 Free Fire slots are full.", "error")
            return redirect(url_for("freefire_register"))
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        game_id = request.form.get("game_id", "").strip()
        whatsapp = request.form.get("whatsapp", "").strip()
        if not all([name, phone, game_id]):
            flash("Please complete all required fields.", "error")
            return redirect(url_for("freefire_register"))
        if FreeFirePlayer.query.filter(FreeFirePlayer.phone == phone, FreeFirePlayer.status.in_(["pending", "confirmed"])).first():
            flash("This phone number has already been used for Free Fire.", "error")
            return redirect(url_for("freefire_register"))
        proof = request.files.get("proof")
        if not proof or not proof.filename:
            flash("Upload your payment screenshot to book a slot.", "error")
            return redirect(url_for("freefire_register"))
        ext = proof.filename.rsplit(".", 1)[-1].lower()
        if ext not in ALLOWED:
            flash("Payment proof must be PNG, JPG or WEBP.", "error")
            return redirect(url_for("freefire_register"))
        if cloudinary_url:
            proof_name = cloudinary.uploader.upload(proof, folder="uucc-freefire/payment-proofs", resource_type="image")["secure_url"]
        elif os.environ.get("VERCEL"):
            flash("Screenshot storage is not configured. Contact the organizer.", "error")
            return redirect(url_for("freefire_register"))
        else:
            proof_name = secure_filename(f"freefire_{datetime.utcnow().timestamp()}_{proof.filename}")
            proof.save(os.path.join(app.config["UPLOAD_FOLDER"], proof_name))
        player = FreeFirePlayer(name=name, phone=phone, game_id=game_id, whatsapp=whatsapp, proof=proof_name, status="pending")
        db.session.add(player)
        db.session.commit()
        sync_google_sheet("Free Fire", player, "REGISTERED")
        flash("Free Fire slot booked. Awaiting admin payment verification.", "success")
        return redirect(url_for("freefire"))
    return render_template("freefire_register.html", occupied=occupied, payment_qr=qr)

@app.post("/admin/freefire/<int:player_id>/<string:action>")
@admin_required
def admin_freefire_action(player_id, action):
    player = FreeFirePlayer.query.get_or_404(player_id)
    if player.status != "pending" or action not in ("approve", "reject"):
        flash("This Free Fire registration cannot be changed.", "error")
        return redirect(url_for("admin"))
    if action == "approve":
        if FreeFirePlayer.query.filter_by(status="confirmed").count() >= FREEFIRE_MAX_PLAYERS:
            flash("All 48 confirmed Free Fire slots are full.", "error")
            return redirect(url_for("admin"))
        player.status = "confirmed"
        flash(f"Payment approved for {player.name}. Free Fire slot confirmed.", "success")
    else:
        player.status = "rejected"
        flash(f"Free Fire registration rejected for {player.name}. Slot released.", "success")
    db.session.commit()
    sync_google_sheet("Free Fire", player, "STATUS_UPDATED")
    return redirect(url_for("admin"))

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/payment-policy")
def payment_policy():
    return render_template("payment_policy.html")

@app.route("/privacy-policy")
def privacy_policy():
    return render_template("privacy_policy.html")

@app.route("/refund-policy")
def refund_policy():
    return render_template("refund_policy.html")

@app.route("/bracket")
def bracket():
    matches = Match.query.order_by(Match.id).all()
    groups = [{"number": n, "letter": chr(64+n), "players": group_players(n), "standings": group_standings(n)} for n in range(1,9)]
    champion = Match.query.filter_by(round_name="Final", status="completed").first()
    return render_template("bracket.html", matches=matches, groups=groups, champion=champion.winner if champion else None)

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = os.environ.get("ADMIN_USERNAME")
        password = os.environ.get("ADMIN_PASSWORD")
        if not username or not password:
            flash("Admin credentials are not configured.", "error")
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
    players = Player.query.order_by(Player.created_at.asc()).all()
    matches = Match.query.order_by(Match.id).all()
    groups = [{"number": n, "letter": chr(64+n), "standings": group_standings(n)} for n in range(1,9)]
    return render_template("admin.html", players=players, matches=matches, groups=groups, payment_qr=setting().payment_qr, site_setting=setting(), freefire_players=FreeFirePlayer.query.order_by(FreeFirePlayer.created_at.asc()).all())

@app.post("/admin/google-sheet")
@admin_required
def save_google_sheet():
    endpoint = request.form.get("google_sheet_webhook", "").strip()
    if endpoint and not endpoint.startswith("https://script.google.com/macros/s/"):
        flash("Paste the Google Apps Script Web App URL (https://script.google.com/macros/s/...).", "error")
        return redirect(url_for("admin"))
    item = setting()
    item.google_sheet_webhook = endpoint or None
    db.session.commit()
    if endpoint:
        sync_google_sheet(event="INITIAL_SYNC")
    flash("Google Sheets integration URL saved." if endpoint else "Google Sheets integration disconnected.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/qr")
@admin_required
def upload_qr():
    file = request.files.get("qr")
    if not file or not file.filename:
        flash("Choose a QR image first.", "error")
        return redirect(url_for("admin"))
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED:
        flash("QR must be PNG, JPG or WEBP.", "error")
        return redirect(url_for("admin"))
    if cloudinary_url:
        url = cloudinary.uploader.upload(file, folder="uucc-efootball/payment-qr", resource_type="image")["secure_url"]
    elif os.environ.get("VERCEL"):
        flash("Cloudinary is not configured, so QR upload is unavailable.", "error")
        return redirect(url_for("admin"))
    else:
        name = secure_filename(f"payment_qr_{datetime.utcnow().timestamp()}.{ext}")
        file.save(os.path.join(app.config["UPLOAD_FOLDER"], name))
        url = url_for("static", filename="uploads/" + name)
    item = setting()
    item.payment_qr = url
    db.session.commit()
    sync_google_sheet(event="PAYMENT_QR_UPDATED")
    flash("Payment QR updated and now visible on the registration page.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/branding/<string:asset>")
@admin_required
def upload_brand_asset(asset):
    allowed_fields = {
        "site-logo": "site_logo",
        "uucc": "sponsor_uucc",
        "mobile-clinic": "sponsor_mobile_clinic"
    }
    field = allowed_fields.get(asset)
    if not field:
        flash("Unknown branding asset.", "error")
        return redirect(url_for("admin"))
    file = request.files.get("image")
    if not file or not file.filename:
        flash("Choose an image first.", "error")
        return redirect(url_for("admin"))
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED:
        flash("Image must be PNG, JPG or WEBP.", "error")
        return redirect(url_for("admin"))
    if cloudinary_url:
        url = cloudinary.uploader.upload(file, folder="uucc-efootball/branding", resource_type="image")["secure_url"]
    elif os.environ.get("VERCEL"):
        flash("Cloudinary is not configured, so image upload is unavailable.", "error")
        return redirect(url_for("admin"))
    else:
        name = secure_filename(f"{asset}_{datetime.utcnow().timestamp()}.{ext}")
        file.save(os.path.join(app.config["UPLOAD_FOLDER"], name))
        url = url_for("static", filename="uploads/" + name)
    item = setting()
    setattr(item, field, url)
    db.session.commit()
    flash("Branding image updated.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/player/<int:player_id>/approve")
@admin_required
def approve_player(player_id):
    player = Player.query.get_or_404(player_id)
    if player.status != "pending":
        flash("Only pending bookings can be approved.", "error")
        return redirect(url_for("admin"))
    if Player.query.filter_by(status="confirmed").count() >= MAX_PLAYERS:
        flash("All 24 confirmed slots are full.", "error")
        return redirect(url_for("admin"))
    player.status = "confirmed"
    assign_group(player)
    db.session.commit()
    sync_google_sheet("eFootball", player, "STATUS_UPDATED")
    flash(f"Payment approved for {player.name}. Booking confirmed.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/player/<int:player_id>/reject")
@admin_required
def reject_player(player_id):
    player = Player.query.get_or_404(player_id)
    if player.status != "pending":
        flash("Only pending bookings can be rejected.", "error")
        return redirect(url_for("admin"))
    player.status = "rejected"
    db.session.commit()
    sync_google_sheet("eFootball", player, "STATUS_UPDATED")
    flash(f"Booking rejected for {player.name}; slot released.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/player/<int:player_id>/remove")
@admin_required
def remove_player(player_id):
    player = Player.query.get_or_404(player_id)
    if Match.query.filter((Match.player1_id == player.id) | (Match.player2_id == player.id)).count():
        flash("Cannot remove a player after fixtures are generated. Clear tournament fixtures first.", "error")
        return redirect(url_for("admin"))
    player.status = "removed"
    db.session.commit()
    sync_google_sheet("eFootball", player, "PLAYER_REMOVED")
    flash(f"{player.name} removed. The slot is open again.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/generate")
@admin_required
def generate():
    players = Player.query.filter_by(status="confirmed").order_by(Player.created_at.asc()).all()
    if len(players) != MAX_PLAYERS:
        flash("You need exactly 24 confirmed players before generating groups.", "error")
        return redirect(url_for("admin"))
    if Match.query.count():
        flash("Fixtures already exist.", "error")
        return redirect(url_for("admin"))
    # Keep live group assignments already shown to players; fill only missing assignments.
    for p in players:
        assign_group(p)
    for group_no in range(1, 9):
        group = [p for p in players if p.group_no == group_no]
        if len(group) == 3:
            pairs = [(0,1),(0,2),(1,2)]
            for slot, (left,right) in enumerate(pairs, 1):
                db.session.add(Match(round_name=f"Group {group_no}", slot=slot,
                    player1_id=group[left].id, player2_id=group[right].id))
    db.session.commit()
    sync_google_sheet(event="GROUPS_GENERATED")
    flash("8 groups created. Each group has 3 players; top player advances to quarter-finals.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/group-standing/<int:player_id>")
@admin_required
def update_group_standing(player_id):
    player = Player.query.get_or_404(player_id)
    if not player.group_no:
        flash("This player has not been assigned to a group yet.", "error")
        return redirect(url_for("admin"))
    fields = {
        "played": "played", "wins": "wins", "draws": "draws",
        "losses": "losses", "points": "points", "goals_for": "goals_for",
        "goals_against": "goals_against", "goal_difference": "goal_difference"
    }
    try:
        values = {attr: int(request.form.get(key, "0")) for key, attr in fields.items()}
        if any(value < 0 for key, value in values.items() if key != "goal_difference"):
            raise ValueError()
        for attr, value in values.items():
            setattr(player, attr, value)
        db.session.commit()
        sync_google_sheet(event="STANDINGS_UPDATED")
        flash(f"Group {player.group_no} standings updated for {player.name}.", "success")
    except (TypeError, ValueError):
        db.session.rollback()
        flash("Enter whole numbers. Only goal difference may be negative.", "error")
    return redirect(url_for("admin") + f"#group-{player.group_no}")

@app.post("/admin/generate-next-round")
@admin_required
def generate_next_round():
    group_matches = Match.query.filter(Match.round_name.like("Group %")).all()
    qfs = Match.query.filter_by(round_name="Quarter-final").order_by(Match.slot).all()
    sfs = Match.query.filter_by(round_name="Semi-final").order_by(Match.slot).all()
    final = Match.query.filter_by(round_name="Final").first()

    if len(group_matches) != 24 or not all(m.status == "completed" for m in group_matches):
        flash("Complete all 24 group-stage matches before generating quarter-finals.", "error")
        return redirect(url_for("admin"))

    if not qfs:
        qualifiers = []
        for group_no in range(1, 9):
            standings = group_standings(group_no)
            if len(standings) != 3:
                flash("Each group must have 3 confirmed players before qualification.", "error")
                return redirect(url_for("admin"))
            qualifiers.append(standings[0]["player"])
        random.shuffle(qualifiers)
        for i in range(4):
            db.session.add(Match(round_name="Quarter-final", slot=i + 1,
                player1_id=qualifiers[i * 2].id, player2_id=qualifiers[i * 2 + 1].id))
        db.session.commit()
        sync_google_sheet(event="QUARTER_FINAL_FIXTURES_GENERATED")
        flash("Quarter-final fixtures generated. All 8 group toppers qualified automatically.", "success")
        return redirect(url_for("admin"))

    if len(qfs) == 4 and all(m.status == "completed" for m in qfs) and not sfs:
        winners = [m.winner for m in qfs]
        if any(winner is None for winner in winners):
            flash("Every quarter-final must have a winner before generating semi-finals.", "error")
            return redirect(url_for("admin"))
        for i in range(2):
            db.session.add(Match(round_name="Semi-final", slot=i + 1,
                player1_id=winners[i * 2].id, player2_id=winners[i * 2 + 1].id))
        db.session.commit()
        sync_google_sheet(event="SEMI_FINAL_FIXTURES_GENERATED")
        flash("Semi-final fixtures generated. All quarter-final winners advanced automatically.", "success")
        return redirect(url_for("admin"))

    if len(sfs) == 2 and all(m.status == "completed" for m in sfs) and not final:
        winners = [m.winner for m in sfs]
        if any(winner is None for winner in winners):
            flash("Every semi-final must have a winner before generating the final.", "error")
            return redirect(url_for("admin"))
        db.session.add(Match(round_name="Final", slot=1,
            player1_id=winners[0].id, player2_id=winners[1].id))
        losers = []
        for match in sfs:
            losers.append(match.player2_id if match.winner_id == match.player1_id else match.player1_id)
        if not Match.query.filter_by(round_name="Third-place").first():
            db.session.add(Match(round_name="Third-place", slot=1,
                player1_id=losers[0], player2_id=losers[1]))
        db.session.commit()
        sync_google_sheet(event="FINAL_FIXTURES_GENERATED")
        flash("Final and third-place fixtures generated. Semi-final winners advanced automatically.", "success")
        return redirect(url_for("admin"))

    if final and final.status == "completed":
        flash("Tournament is complete. The champion has been decided.", "success")
    else:
        flash("The current round is not complete yet, or its next fixtures already exist.", "error")
    return redirect(url_for("admin"))


@app.post("/admin/match/<int:match_id>")
@admin_required
def update_match(match_id):
    match = Match.query.get_or_404(match_id)
    try:
        s1, s2 = int(request.form.get("score1")), int(request.form.get("score2"))
        if s1 < 0 or s2 < 0: raise ValueError()
        if match.round_name != "Group" and match.round_name[:6] != "Group " and s1 == s2: raise ValueError()
    except (TypeError, ValueError):
        flash("Enter valid scores. Knockout matches cannot end in a draw.", "error")
        return redirect(url_for("admin"))
    match.score1, match.score2 = s1, s2
    match.status = "completed"
    if s1 > s2: match.winner_id = match.player1_id
    elif s2 > s1: match.winner_id = match.player2_id
    else: match.winner_id = None
    db.session.commit()
    advance_tournament()
    sync_google_sheet(event="MATCH_RESULT_UPDATED")
    flash("Score saved. Tournament progression updated automatically when a round is complete.", "success")
    return redirect(url_for("admin"))

with app.app_context():
    db.create_all()
    # Safe additive migration for databases created by the previous version.
    from sqlalchemy import inspect, text
    inspector = inspect(db.engine)
    cols = [c["name"] for c in inspector.get_columns("player")]
    additions = {
        "group_no": "INTEGER",
        "played": "INTEGER NOT NULL DEFAULT 0",
        "wins": "INTEGER NOT NULL DEFAULT 0",
        "draws": "INTEGER NOT NULL DEFAULT 0",
        "losses": "INTEGER NOT NULL DEFAULT 0",
        "points": "INTEGER NOT NULL DEFAULT 0",
        "goals_for": "INTEGER NOT NULL DEFAULT 0",
        "goals_against": "INTEGER NOT NULL DEFAULT 0",
        "goal_difference": "INTEGER NOT NULL DEFAULT 0"
    }
    for column, definition in additions.items():
        if column not in cols:
            db.session.execute(text(f"ALTER TABLE player ADD COLUMN {column} {definition}"))
    # Branding fields belong to site_setting, not player.
    setting_cols = [c["name"] for c in inspect(db.engine).get_columns("site_setting")]
    setting_additions = {
        "site_logo": "TEXT",
        "sponsor_uucc": "TEXT",
        "sponsor_mobile_clinic": "TEXT",
        "google_sheet_webhook": "TEXT"
    }
    for column, definition in setting_additions.items():
        if column not in setting_cols:
            db.session.execute(text(f"ALTER TABLE site_setting ADD COLUMN {column} {definition}"))
    db.session.commit()
    # Carry forward registrations from the previous approval-based version.
    db.session.execute(text("UPDATE player SET status = :new WHERE status = :old"), {"new": "confirmed", "old": "approved"})
    if db.engine.dialect.name == "postgresql":
        db.session.execute(text("ALTER TABLE player ALTER COLUMN proof TYPE TEXT"))
    db.session.commit()
    for existing_player in Player.query.filter_by(status="confirmed").order_by(Player.created_at.asc()).all():
        if not existing_player.group_no:
            assign_group(existing_player)
    db.session.commit()

if __name__ == "__main__":
    app.run(debug=True)
