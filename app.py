import os, json, secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import wraps
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests
from flask import (Flask, abort, g, jsonify, redirect, render_template, request, session,
                   url_for, Response)
from markupsafe import Markup, escape
from sqlalchemy import select, func
from werkzeug.middleware.proxy_fix import ProxyFix

import ai
from db import Session, User, Interview, Turn, AILog, VoiceSample, Ignored, now
from measures import measure, FILLER_RE
from voice import only_candidate

PROD = bool(os.environ.get("RENDER"))
if PROD and not os.environ.get("SECRET_KEY"):
    raise RuntimeError("SECRET_KEY is required")
DEV_LOGIN = os.environ.get("DEV_LOGIN") == "1" and not PROD
TZ = ZoneInfo(os.environ.get("APP_TZ", "America/New_York"))
DAILY_CAP = 3

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY", "local-dev-only"),
                  SESSION_COOKIE_SECURE=PROD, SESSION_COOKIE_SAMESITE="Lax",
                  MAX_CONTENT_LENGTH=12 * 1024 * 1024,
                  PERMANENT_SESSION_LIFETIME=timedelta(days=14))

def emails(var):
    return {e.strip().lower() for e in os.environ.get(var, "").split(",") if e.strip()}

def staff(user):
    return user.role in ("team", "instructor")

def local(dt):
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(TZ)

def day(d):    # no %-d here: it crashes on Windows
    return f"{local(d):%b} {local(d).day}"

def when(d):
    t = local(d)
    return f"{day(d)}, {t.year} {t.hour % 12 or 12}:{t:%M %p}"

app.jinja_env.filters["when"] = when

@app.template_filter("highlight")
def highlight(text):
    return Markup(FILLER_RE.sub(lambda m: f"<mark>{m.group(0)}</mark>", str(escape(text))))

@app.before_request
def load_user():
    g.db = Session()
    g.user = g.db.get(User, session["uid"]) if "uid" in session else None
    if g.user:   # role follows the env lists, so changing them needs no code change
        e = g.user.email.lower()
        g.user.role = ("instructor" if e in emails("INSTRUCTOR_EMAILS")
                       else "team" if e in emails("TEAM_EMAILS") else "user")
    if request.method == "POST":
        sent = request.headers.get("X-CSRF") or request.form.get("csrf")
        if not sent or sent != session.get("csrf"):
            return fail("Your session expired. Reload the page and try again.", 400)

@app.teardown_request
def close_db(_):
    if "db" in g:
        g.db.close()

@app.context_processor
def inject():
    session.setdefault("csrf", secrets.token_hex(16))
    return {"user": g.get("user"), "csrf": session["csrf"], "staff": staff,
            "dev_login": DEV_LOGIN,
            "contact": os.environ.get("CONTACT_EMAIL", ""),
            "site_verification": os.environ.get("GOOGLE_SITE_VERIFICATION", "")}

def fail(message, code=400, **extra):
    if request.path.startswith("/api/"):
        return jsonify(error=message, **extra), code
    return render_template("error.html", message=message, code=code), code

@app.errorhandler(404)
def e404(_):
    return fail("We couldn't find that page.", 404)

@app.errorhandler(413)
def e413(_):
    return fail("That recording is too large. Answers can be up to 3 minutes.", 413)

@app.errorhandler(500)
def e500(_):
    return fail("Something went wrong on our side. Please try again.", 500)

def signed_in(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if not g.user:
            if request.path.startswith("/api/"):
                return fail("Please sign in again.", 401)
            return redirect(url_for("home"))
        if not g.user.accepted_at:
            if request.path.startswith("/api/"):
                return fail("Accept the recording notice first.", 403)
            return redirect(url_for("notice"))
        return view(*a, **kw)
    return wrapped

# ---------- sign-in ----------
def sign_in(sub, email, name):
    user = g.db.scalar(select(User).where(User.sub == sub))
    if not user:
        user = User(sub=sub, email=email, name=name)
        g.db.add(user)
    user.email, user.name = email, name
    g.db.commit()
    session.clear()
    session.permanent = True
    session["uid"] = user.id
    return redirect(url_for("setup"))

@app.route("/")
def home():
    if g.user:
        return redirect(url_for("setup"))
    return render_template("home.html", configured=bool(os.environ.get("GOOGLE_CLIENT_ID")))

@app.route("/login")
def login():
    if not os.environ.get("GOOGLE_CLIENT_ID"):
        return fail("Google sign-in isn't set up on this server yet.", 503)
    session["state"] = secrets.token_urlsafe(24)
    return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "response_type": "code",
        "redirect_uri": url_for("callback", _external=True), "scope": "openid email profile",
        "state": session["state"], "prompt": "select_account"}))

@app.route("/auth/callback")
def callback():
    state = session.pop("state", None)
    if not state or request.args.get("state") != state or "code" not in request.args:
        return fail("Sign-in didn't finish. Go to the home page and try again.")
    try:
        tok = requests.post("https://oauth2.googleapis.com/token", timeout=15, data={
            "code": request.args["code"], "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "redirect_uri": url_for("callback", _external=True),
            "grant_type": "authorization_code"})
        tok.raise_for_status()
        info = requests.get("https://openidconnect.googleapis.com/v1/userinfo", timeout=15,
                            headers={"Authorization": "Bearer " + tok.json()["access_token"]})
        info.raise_for_status()
        info = info.json()
    except Exception:
        return fail("Google sign-in failed. Please try again.", 502)
    return sign_in(info["sub"], info["email"], info.get("name") or info["email"])

@app.route("/dev-login")
def dev_login():
    if not DEV_LOGIN:
        abort(404)
    email = request.args.get("email", "student@example.com")
    return sign_in("dev:" + email, email, email.split("@")[0])

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/notice", methods=["GET", "POST"])
def notice():
    if not g.user:
        return redirect(url_for("home"))
    if request.method == "POST":
        g.user.accepted_at = now()
        g.db.commit()
        return redirect(url_for("setup"))
    return render_template("notice.html")

# ---------- pages ----------
def quota(user):
    start = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    used = g.db.scalar(select(func.count()).select_from(Interview).where(
        Interview.user_id == user.id, Interview.status != "failed",
        Interview.started_at >= start.astimezone(timezone.utc)))
    left = None if staff(user) else max(0, DAILY_CAP - used)
    return left, (start + timedelta(days=1)).strftime("%A at 12:00 AM %Z")

@app.route("/setup")
@signed_in
def setup():
    left, reset = quota(g.user)
    return render_template("setup.html", left=left, reset=reset)

def visible(interview_id, owner_only=False):
    it = g.db.get(Interview, interview_id)
    if it:
        if it.user_id == g.user.id and not it.deleted:
            return it
        if staff(g.user) and not owner_only:
            return it
    abort(404)

@app.route("/interview/<iid>")
@signed_in
def interview_page(iid):
    it = visible(iid, owner_only=True)
    if it.ended_at:
        return redirect(url_for("report_page", iid=iid))
    return render_template("interview.html", it=it, turn=turn_json(it, it.turns[-1]),
                           has_voice=g.db.get(VoiceSample, iid) is not None)

@app.route("/report/<iid>")
@signed_in
def report_page(iid):
    it = visible(iid)
    answered = [t for t in it.turns if t.transcript]
    logs = g.db.scalars(select(AILog).where(AILog.interview_id == iid).order_by(AILog.id)
                        ).all() if staff(g.user) else []
    ignored = {i.turn_id: i.text for i in g.db.scalars(
        select(Ignored).where(Ignored.turn_id.in_([t.id for t in answered])))}
    return render_template("report.html", it=it, turns=answered, logs=logs, ignored=ignored,
                           mine=it.user_id == g.user.id)

@app.route("/audio/<int:turn_id>")
@signed_in
def audio(turn_id):
    t = g.db.get(Turn, turn_id) or abort(404)
    visible(t.interview_id)
    if not t.audio:
        abort(404)
    resp = Response(t.audio, mimetype=(t.mime or "audio/webm").split(";")[0])
    resp.headers["Cache-Control"] = "private, no-store"
    # Safari needs range requests to play audio
    return resp.make_conditional(request, accept_ranges=True, complete_length=len(t.audio))

@app.route("/history")
@signed_in
def history():
    items = g.db.scalars(select(Interview).where(
        Interview.user_id == g.user.id, Interview.deleted.is_(False))
        .order_by(Interview.started_at.desc())).all()
    trend = []
    for it in reversed(items):
        if it.report:
            m = [a["measures"] for a in it.report["answers"]]
            trend.append({"date": day(it.started_at),
                          "value": round(sum(x["fillers_per_min"] for x in m)/len(m), 1)})
    trend = trend[-10:]
    top = max([p["value"] for p in trend] + [5])
    return render_template("history.html", items=items, trend=trend, top=top)

@app.post("/delete/<iid>")
@signed_in
def delete(iid):
    visible(iid, owner_only=True).deleted = True
    g.db.commit()
    return redirect(url_for("history"))

@app.route("/privacy")
def privacy():
    return render_template("privacy.html")

@app.route("/terms")
def terms():
    return render_template("terms.html")

@app.route("/help")
def help_page():
    return render_template("help.html")

def require_staff():
    if not staff(g.user):
        abort(404)

@app.route("/team")
@signed_in
def team():
    require_staff()
    items = g.db.scalars(select(Interview).order_by(Interview.started_at.desc())).all()
    rated = [i.rating for i in items if i.rating]
    total_cost = g.db.scalar(select(func.sum(AILog.cost))) or 0
    stats = {"started": len(items),
             "completed": sum(i.status == "completed" for i in items),
             "failed": sum(i.status == "failed" for i in items),
             "rating": round(sum(rated)/len(rated), 1) if rated else "none yet",
             "cost": f"${total_cost/len(items):.4f}" if items else "none yet"}
    return render_template("team.html", items=items, stats=stats)

@app.route("/team/export")
@signed_in
def export():
    require_staff()
    logs = {}
    for l in g.db.scalars(select(AILog).order_by(AILog.id)):
        logs.setdefault(l.interview_id, []).append(
            {k: getattr(l, k) for k in ("step", "prompt_version", "model", "input", "output",
                                        "ms", "cost", "error")})
    data = [{
        "id": i.id, "owner": i.user.email, "target_role": i.target_role, "length": i.length,
        "started_at": i.started_at.isoformat(), "status": i.status, "deleted_by_user": i.deleted,
        "ended_at": i.ended_at and i.ended_at.isoformat(),
        "turns": [{"order": t.seq, "question": t.question, "transcript": t.transcript,
                   "words": t.words, "time_to_start": t.time_to_start,
                   "ignored_other_voice": getattr(g.db.get(Ignored, t.id), "text", ""),
                   "answer_length": t.duration} for t in i.turns],
        "report": i.report, "rating": i.rating, "comment": i.comment,
        "ai_calls": logs.get(i.id, [])}
        for i in g.db.scalars(select(Interview).order_by(Interview.started_at))]
    return Response(json.dumps(data, indent=2), mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=interviews.json"})

# ---------- interview API ----------
def turn_json(it, t):
    label = f"Question {t.main_index+1} of {it.length}" + (" (follow-up)" if t.followup else "")
    return {"id": t.id, "text": t.question, "label": label}

def mark_failed(it):
    it.status, it.ended_at = "failed", now()
    g.db.commit()
    return fail("The AI service failed twice, so this interview was stopped. What you recorded "
                "is saved, and it doesn't count toward your daily limit.", 502,
                report=url_for("report_page", iid=it.id))

@app.post("/api/interviews")
@signed_in
def start():
    data = request.get_json(silent=True) or {}
    length = data.get("length")
    role = " ".join(str(data.get("role") or "").split())[:100]
    if length not in (3, 5):
        return fail("Pick Short or Standard.")
    g.db.scalar(select(User).where(User.id == g.user.id).with_for_update())  # no double starts
    left, reset = quota(g.user)
    if left == 0:
        return fail(f"You've used today's {DAILY_CAP} interviews. Resets {reset}.", 429)
    it = Interview(user_id=g.user.id, target_role=role, length=length)
    g.db.add(it)
    g.db.commit()
    try:
        it.questions = ai.questions(it.id, role, length)
    except ai.AIError:
        return mark_failed(it)
    g.db.add(Turn(interview_id=it.id, seq=1, main_index=0, question=it.questions[0]))
    g.db.commit()
    return jsonify(url=url_for("interview_page", iid=it.id))

def next_turn(it, t):
    history = "\n".join(f"Interviewer: {x.question}\nCandidate: {x.transcript}"
                        for x in it.turns if x.main_index == t.main_index)
    question, main, depth = "", t.main_index, t.followup + 1
    if t.followup < 2:
        question = ai.followup(it.id, it.target_role, history, optional=t.followup == 1)
    if not question:
        main, depth = t.main_index + 1, 0
        if main >= it.length:
            return None
        question = it.questions[main]
    new = Turn(interview_id=it.id, seq=t.seq+1, main_index=main, followup=depth,
               question=question)
    g.db.add(new)
    g.db.commit()
    return new

def finish(it):
    if not it.ended_at:
        done = it.turns and all(t.transcript for t in it.turns) and \
               it.turns[-1].main_index == it.length - 1
        it.status, it.ended_at = "completed" if done else "ended early", now()
        g.db.commit()

@app.post("/api/interviews/<iid>/voice")
@signed_in
def voice_sample(iid):
    it = visible(iid, owner_only=True)
    f = request.files.get("audio")
    blob = f.read() if f else b""
    if it.ended_at or not 1000 <= len(blob) <= 1_000_000:
        return fail("We couldn't use that recording. Please try again.", 422)
    g.db.merge(VoiceSample(interview_id=iid, audio=blob, mime=(f.mimetype or "audio/webm")[:80]))
    g.db.commit()
    return jsonify(ok=True)

def hear(it, blob, mime):
    """Transcribe one answer, leaving out voices that don't match the intro."""
    sample = g.db.get(VoiceSample, it.id)
    if not sample:
        return ai.transcribe(it.id, blob, mime), ""
    with ThreadPoolExecutor(2) as pool:    # in parallel, so the interviewer isn't slower
        words = pool.submit(ai.transcribe, it.id, blob, mime)
        who = pool.submit(ai.speakers, it.id, blob, mime, sample.audio, sample.mime)
        r = words.result()
        try:
            segments = who.result()
        except ai.AIError:
            return r, ""      # an extra feature must never stop the interview
    r["text"], r["words"], ignored = only_candidate(r["text"], r["words"], segments)
    return r, ignored

@app.post("/api/turns/<int:turn_id>/answer")
@signed_in
def answer(turn_id):
    t = g.db.get(Turn, turn_id) or abort(404)
    it = visible(t.interview_id, owner_only=True)
    if it.ended_at or t.id != it.turns[-1].id:
        return fail("This question is already closed. Reload the page.", 409)
    if not t.transcript:      # a retry after a lost response skips straight to the next question
        f = request.files.get("audio")
        blob = f.read() if f else b""
        if len(blob) < 1000:
            return fail("We didn't get any audio. Please answer again.", 422, repeat=True)
        t.audio, t.mime = blob, (f.mimetype or "audio/webm")[:80]
        g.db.commit()         # save the recording before calling the AI
        try:
            r, ignored = hear(it, blob, t.mime)
        except ai.AIError:
            return mark_failed(it)
        if not r["text"]:
            return fail("We couldn't hear any words. Please answer again.", 422, repeat=True)
        recorded = min(max(request.form.get("recorded", 0, float), 0), 200)
        first = r["words"][0]["s"] if r["words"] else 0
        t.transcript, t.words = r["text"], r["words"]
        t.time_to_start, t.duration = first, max(recorded - first, 0)
        if ignored:
            g.db.merge(Ignored(turn_id=t.id, text=ignored))
        g.db.commit()
    try:
        new = next_turn(it, t)
    except ai.AIError:
        return mark_failed(it)
    body = {"transcript": t.transcript, "ignored": g.db.get(Ignored, t.id) is not None}
    if new:
        body["turn"] = turn_json(it, new)
    else:
        finish(it)
        body["report"] = url_for("report_page", iid=it.id)
    return jsonify(body)

@app.post("/api/interviews/<iid>/end")
@signed_in
def end(iid):
    it = visible(iid, owner_only=True)
    finish(it)
    return jsonify(report=url_for("report_page", iid=iid))

@app.post("/api/interviews/<iid>/report")
@signed_in
def make_report(iid):
    it = visible(iid, owner_only=True)
    if it.report:
        return jsonify(ok=True)
    answered = [t for t in it.turns if t.transcript]
    if not answered:
        return fail("There are no answers to report on.")
    finish(it)
    answers = [{"number": n, "question": t.question, "transcript": t.transcript}
               for n, t in enumerate(answered, 1)]
    try:
        raw = ai.report(it.id, it.target_role, answers)
        by_num = {a["number"]: a for a in raw["answers"]}
        out = []
        for n, t in enumerate(answered, 1):
            a = by_num[n]
            if a["quote"].strip(" \"'") not in t.transcript or not a["quote"].strip():
                a["quote"] = t.transcript[:140]     # never show a made-up quote
            if a["rambling_quote"].strip(" \"'") not in t.transcript:
                a["rambling_quote"] = a["quote"]
            a["measures"] = measure(t.transcript, t.words or [], t.duration or 0,
                                    t.time_to_start or 0, a["filler_like_count"])
            out.append(a)
        fixes = raw["fixes"][:3]
        if len(fixes) != 3 or any(f["answer"] not in by_num for f in fixes):
            raise ValueError("bad fixes")
    except (ai.AIError, KeyError, ValueError):
        return fail("We couldn't build the report. Your interview is saved.", 502)
    it.report = {"answers": out, "fixes": fixes}
    g.db.commit()
    return jsonify(ok=True)

@app.post("/api/interviews/<iid>/rating")
@signed_in
def rate(iid):
    it = visible(iid, owner_only=True)
    data = request.get_json(silent=True) or {}
    if data.get("score") not in (1, 2, 3, 4, 5) or not it.report:
        return fail("Pick a score from 1 to 5.")
    it.rating, it.comment = data["score"], str(data.get("comment") or "")[:1000]
    g.db.commit()
    return jsonify(ok=True)

@app.route("/healthz")
def healthz():
    return "ok"
