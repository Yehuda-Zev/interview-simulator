"""Acceptance checks with OpenAI faked. Run: python -m pytest -q"""
import io, os, sys, tempfile
os.environ.update(DATABASE_URL="sqlite:///" + tempfile.mktemp(), DEV_LOGIN="1",
                  TEAM_EMAILS="team@x.com")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest, ai, app as web

TEXT = "Um um um um um at Acme I fixed 40 bugs and the release shipped on time."

@pytest.fixture(autouse=True)
def fake(monkeypatch):
    monkeypatch.setattr(ai, "questions", lambda i, r, n: [f"Q{k}?" for k in range(n)])
    monkeypatch.setattr(ai, "followup", lambda i, r, h, optional: "" if optional else "About Acme?")
    monkeypatch.setattr(ai, "transcribe", lambda i, a, m: {"text": TEXT, "words": [
        {"w": "Um", "s": 1.0, "e": 1.2}, {"w": "um", "s": 16.2, "e": 16.4}]})
    monkeypatch.setattr(ai, "report", lambda i, r, ans: {
        "answers": [{"number": a["number"], "note": "ok", "quote": "invented quote",
                     "rambling": False, "rambling_quote": "", "filler_like_count": 0,
                     "situation": True, "task": True, "action": True, "result": False,
                     "stronger_opening": "At Acme..."} for a in ans],
        "fixes": [{"title": "t", "detail": "d", "answer": 1}] * 3})

def login(email):
    c = web.app.test_client()
    c.get(f"/dev-login?email={email}")
    c.get("/notice")
    with c.session_transaction() as s:
        c.token = s["csrf"]
    return c

def post(c, url, **kw):
    return c.post(url, headers={"X-CSRF": c.token}, **kw)

def accept(email):
    c = login(email)
    post(c, "/notice")
    return c

def start(c):
    return post(c, "/api/interviews", json={"length": 3, "role": "<b>Intern</b>"})

def answer(c, turn):
    return post(c, f"/api/turns/{turn}/answer", content_type="multipart/form-data",
                data={"audio": (io.BytesIO(b"x" * 2000), "a.webm", "audio/webm"), "recorded": "40"})

def turn_of(c, iid):
    with web.Session() as s:
        return s.get(web.Interview, iid).turns[-1].id

def test_signed_out_and_notice():
    c = web.app.test_client()
    assert c.get("/setup").status_code == 302 and c.get("/history").status_code == 302
    c = login("new@x.com")
    assert c.get("/setup").headers["Location"].endswith("/notice")

def test_full_flow_privacy_delete_and_team():
    a, b, team = accept("a@x.com"), accept("b@x.com"), accept("team@x.com")
    iid = start(a).json["url"].split("/")[-1]
    first = turn_of(a, iid)
    for _ in range(6):           # 3 questions, one follow-up each
        body = answer(a, turn_of(a, iid)).json
    assert "report" in body
    assert post(a, f"/api/interviews/{iid}/report").status_code == 200
    with web.Session() as s:
        it = s.get(web.Interview, iid)
        assert it.status == "completed" and len(it.report["fixes"]) == 3
        assert it.report["answers"][0]["measures"]["fillers"] == 5
        assert it.report["answers"][0]["measures"]["pauses"] == 1
        assert it.report["answers"][0]["quote"] in TEXT
    page = a.get(f"/report/{iid}").text
    assert "Top 3" in page and "<mark>Um</mark>" in page and "<b>Intern</b>" not in page
    assert a.get(f"/audio/{first}").status_code == 200
    assert a.get(f"/audio/{first}", headers={"Range": "bytes=0-9"}).status_code == 206
    for url in (f"/report/{iid}", f"/audio/{first}", "/team", "/team/export"):
        assert b.get(url).status_code == 404
    assert post(a, f"/api/interviews/{iid}/rating", json={"score": 5}).status_code == 200
    post(a, f"/delete/{iid}")
    assert a.get(f"/report/{iid}").status_code == 404
    assert a.get(f"/audio/{first}").status_code == 404
    assert "deleted by user" in team.get("/team").text
    assert team.get("/team/export").json[0]["deleted_by_user"]

def test_daily_cap_and_end_early():
    c = accept("cap@x.com")
    ids = [start(c).json["url"].split("/")[-1] for _ in range(3)]
    assert start(c).status_code == 429
    assert "No interviews left" in c.get("/setup").text
    answer(c, turn_of(c, ids[0]))
    post(c, f"/api/interviews/{ids[0]}/end")
    assert post(c, f"/api/interviews/{ids[0]}/report").status_code == 200

def test_ai_failure_is_reported_and_not_counted(monkeypatch):
    def boom(*a, **k): raise ai.AIError("x")
    c = accept("f@x.com")
    iid = start(c).json["url"].split("/")[-1]
    monkeypatch.setattr(ai, "transcribe", boom)
    assert answer(c, turn_of(c, iid)).status_code == 502
    with web.Session() as s:
        assert s.get(web.Interview, iid).status == "failed"
    assert "3 of 3" in c.get("/setup").text

def test_empty_answer_and_csrf(monkeypatch):
    c = accept("e@x.com")
    iid = start(c).json["url"].split("/")[-1]
    monkeypatch.setattr(ai, "transcribe", lambda *a: {"text": "", "words": []})
    r = answer(c, turn_of(c, iid))
    assert r.status_code == 422 and r.json["repeat"]
    assert c.post("/api/interviews", json={"length": 3}).status_code == 400

def test_real_ai_retries_once_then_fails(monkeypatch):
    monkeypatch.undo()
    calls = []
    def down(*a, **k):
        calls.append(1); raise OSError("down")
    monkeypatch.setattr(ai.requests, "post", down)
    with pytest.raises(ai.AIError):
        ai.questions("id", "", 3)
    assert len(calls) == 2

def test_other_voice_is_left_out(monkeypatch):
    monkeypatch.setattr(ai, "transcribe", lambda *a: {"text": "I fixed it. Dinner is ready! Then we shipped.",
        "words": [{"w": w, "s": i, "e": i + 0.5} for i, w in
                  enumerate("I fixed it Dinner is ready Then we shipped".split())]})
    monkeypatch.setattr(ai, "speakers", lambda *a: [
        {"speaker": "candidate", "start": 0, "end": 2.9}, {"speaker": "A", "start": 3, "end": 5.9},
        {"speaker": "candidate", "start": 6, "end": 9}])
    c = accept("v@x.com")
    iid = start(c).json["url"].split("/")[-1]
    r = post(c, f"/api/interviews/{iid}/voice", content_type="multipart/form-data",
             data={"audio": (io.BytesIO(b"x" * 2000), "i.webm", "audio/webm")})
    assert r.status_code == 200
    body = answer(c, turn_of(c, iid)).json
    assert body["transcript"] == "I fixed it. Then we shipped." and body["ignored"]
    assert "Dinner is ready!" in c.get(f"/report/{iid}").text

def test_voice_match_problems_keep_everything(monkeypatch):
    from voice import only_candidate
    words = [{"w": "hi", "s": 0, "e": 1}]
    assert only_candidate("hi", words, [{"speaker": "A", "start": 0, "end": 1}]) == ("hi", words, "")
    def boom(*a): raise ai.AIError("x")
    monkeypatch.setattr(ai, "speakers", boom)
    c = accept("w@x.com")
    iid = start(c).json["url"].split("/")[-1]
    post(c, f"/api/interviews/{iid}/voice", content_type="multipart/form-data",
         data={"audio": (io.BytesIO(b"x" * 2000), "i.webm", "audio/webm")})
    assert answer(c, turn_of(c, iid)).json["transcript"] == TEXT

def test_legal_pages_are_public():
    c = web.app.test_client()
    for url in ("/privacy", "/terms", "/static/logo.png"):
        assert c.get(url).status_code == 200
    assert 'href="/privacy"' in c.get("/").text
