"""Drives the real pages in Chromium with a fake mic and fake AI."""
import os, sys, threading, tempfile
os.environ.update(DATABASE_URL="sqlite:///" + tempfile.mktemp(), DEV_LOGIN="1")
sys.path.insert(0, os.getcwd())
import ai, app as web
from playwright.sync_api import sync_playwright
T = "Um so at Acme I, you know, fixed forty bugs and the release shipped on time."
ai.questions = lambda i, r, n: ["Tell me about a time you solved a hard problem."] * n
ai.followup = lambda i, r, h, optional: "" if optional else "You mentioned Acme. What did you do first?"
ai.transcribe = lambda i, a, m: {"text": T, "words": [{"w": "Um", "s": 2, "e": 2.3}]}
ai.report = lambda i, r, ans: {"answers": [{"number": a["number"], "note": "Clear action, thin result.",
    "quote": "fixed forty bugs", "rambling": False, "rambling_quote": "", "filler_like_count": 0,
    "situation": True, "task": False, "action": True, "result": True,
    "stronger_opening": "At Acme I cleared forty bugs before release."} for a in ans],
    "fixes": [{"title": f"Fix {n}", "detail": "State the measurable result first.", "answer": 1} for n in (1,2,3)]}
ai.speakers = lambda *a: [{"speaker": "candidate", "start": 0, "end": 60}]
threading.Thread(target=lambda: web.app.run(port=5055), daemon=True).start()
with sync_playwright() as p:
    br = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
    for name, vp in (("phone", {"width": 390, "height": 844}), ("laptop", {"width": 1280, "height": 800})):
        pg = br.new_context(viewport=vp, permissions=["microphone"]).new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("dialog", lambda d: d.accept())
        def shot(s):
            wide = pg.evaluate("document.documentElement.scrollWidth - innerWidth")
            assert wide <= 0, (s, wide)
            pg.screenshot(path=f"/tmp/{name}-{s}.png")
        pg.goto("http://localhost:5055/"); shot("home")
        pg.goto(f"http://localhost:5055/dev-login?email={name}@x.com")
        pg.click("text=I accept")
        pg.click("#mic"); pg.wait_for_selector("#start:not([disabled])", timeout=15000); shot("setup")
        pg.click("#start"); pg.wait_for_url("**/interview/**"); pg.click("#main")
        pg.wait_for_timeout(3500); shot("intro"); pg.click("#main")
        for k in range(6):
            pg.wait_for_selector("#main:has-text('Done answering')", timeout=30000)
            pg.wait_for_timeout(1500)
            if k == 1: shot("interview")
            pg.click("#main")
        pg.wait_for_selector("text=Top 3 things to fix", timeout=30000); shot("report")
        pg.click("[data-score='4']"); pg.click("#saveRating"); pg.wait_for_selector("text=Saved")
        pg.goto("http://localhost:5055/history"); shot("history")
        print(name, "flow ok, js errors:", errors)
    br.close()
