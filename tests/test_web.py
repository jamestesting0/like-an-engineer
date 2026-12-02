"""The web app server (web-app.md §2): who may read and change the records, and what the owner's clicks write."""

import http.client
import json
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from conftest import SESSION, check_cmd, deliver


@pytest.fixture
def server(repo):
    from http.server import ThreadingHTTPServer
    from lae.web.server import Handler
    token = "test-token-0123456789"
    handler = type("H", (Handler,), {"root": repo.root, "token": token, "port": 0})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield repo, handler.port, token
    httpd.shutdown()


def request(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers or {})
    res = conn.getresponse()
    return res.status, res.read(), dict(res.getheaders())


def auth(port, token, post=False):
    h = {"Cookie": f"lae{port}={token}"}
    if post:
        h.update({"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"})
    return h


def test_nothing_is_readable_without_the_token(server):
    _repo, port, _token = server
    assert request(port, "GET", "/api/state")[0] == 401
    assert request(port, "GET", "/")[0] == 401


def test_another_site_cannot_reach_it_through_dns_rebinding(server):
    _repo, port, token = server
    assert request(port, "GET", "/api/state", headers={**auth(port, token), "Host": f"evil.example:{port}"})[0] == 400


def test_another_site_cannot_post_with_the_owners_cookie(server):
    _repo, port, token = server
    headers = {**auth(port, token), "Origin": "https://evil.example", "Content-Type": "application/json"}
    assert request(port, "POST", "/api/act", {"action": "seen"}, headers)[0] == 403
    no_origin = auth(port, token)
    assert request(port, "POST", "/api/act", {"action": "seen"}, no_origin)[0] == 403


def test_login_sets_an_http_only_cookie(server):
    _repo, port, token = server
    status, _body, headers = request(port, "GET", f"/login?t={token}&r=features")
    assert status == 303 and headers["Location"] == "/#/features"
    assert "HttpOnly" in headers["Set-Cookie"] and "SameSite=Strict" in headers["Set-Cookie"]
    assert request(port, "GET", "/login?t=wrong")[0] == 401


def test_state_has_server_computed_statuses(server):
    repo, port, token = server
    deliver(repo)
    status, body, _ = request(port, "GET", "/api/state", headers=auth(port, token))
    state = json.loads(body)
    reqs = {r["id"]: r for f in state["features"] for r in f["reqs"]}
    assert status == 200 and reqs["ORD-1"]["status"] == "evidence" and reqs["ORD-2"]["status"] == "notstarted"


def test_the_owners_problem_report_is_recorded_committed_and_queued_for_the_agent(server):
    repo, port, token = server
    before = repo.git("rev-parse", "HEAD")
    status, body, _ = request(port, "POST", "/api/act", {"action": "problem", "id": "ORD-1", "text": "The page is blank"},
                              auth(port, token, post=True))
    assert status == 200, body
    assert repo.status("ORD-1") == "problem"
    assert repo.git("rev-parse", "HEAD") != before
    inbox = repo.lae("inbox", "list")
    assert "The page is blank" in inbox
    line = repo.store().feature("ORD").reqs()[0].items("confirmations")[-1]
    assert " via app " in line and " recorded " not in line, "the owner's own click needs no acknowledgement"


def test_a_clients_answer_relayed_by_the_owner_names_its_channel(server):
    repo, port, token = server
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace("  - requirements\n", "  - requirements\n- id: dana\n  name: Dana Weber\n  role: client\n", 1), encoding="utf-8")
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## Open questions\n", "## Open questions\n### ORD-Q1 · How many days ahead?\n"
                                                   "- for: dana\n- status: open\n- options:\n    - 1 day | Fast.\n    - 2 days | Safer. | recommended\n"), encoding="utf-8")
    status, body, _ = request(port, "POST", "/api/act", {"action": "answer", "id": "ORD-Q1", "answer": "2 days", "who": "dana",
                                                         "via": "email"}, auth(port, token, post=True))
    assert status == 200, body
    q = repo.store().feature("ORD").questions()[0]
    assert " dana via email " in q.get("answered")
    from lae.statements import unacknowledged
    assert not [w for w in unacknowledged(repo.store()) if w["kind"] == "answer"], \
        "the owner entered it themselves, so there's nothing for them to check"


def test_an_action_the_records_refuse_comes_back_in_plain_words(server):
    repo, port, token = server
    deliver(repo)
    status, body, _ = request(port, "POST", "/api/act", {"action": "withdraw-agree", "key": "ORD"}, auth(port, token, post=True))
    assert status == 409 and "already started" in json.loads(body)["error"]


def test_agreeing_to_a_spec_that_changed_since_the_page_loaded_is_refused(server):
    repo, port, token = server
    state = json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])
    seen = next(f for f in state["features"] if f["key"] == "ORD")["rev"]
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("The bakery gets an email", "The bakery gets a text message"), encoding="utf-8")
    status, body, _ = request(port, "POST", "/api/act", {"action": "agree", "key": "ORD", "rev": seen}, auth(port, token, post=True))
    assert status == 409 and "changed since you opened it" in json.loads(body)["error"]
    assert len(list((repo.root / ".lae/features/order-a-cake/versions").glob("spec-v*.md"))) == 1


def test_the_client_update_names_a_failing_check_everywhere_and_is_kept_exactly_as_copied(server):
    """The page used to build its own copy of the update, which left out a check that now fails, while the download
    and the sent archive were built differently again."""
    repo, port, token = server
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace("  - requirements\n", "  - requirements\n- id: dana\n  name: Dana Weber\n  role: client\n", 1), encoding="utf-8")
    deliver(repo)
    repo.write("shop/orders.py", "def summary(cake):\n    return 'broken'\n")
    repo.lae("verify", "--covers", "ORD-1", *check_cmd(), ok=False)
    title = repo.store().feature("ORD").reqs()[0].title
    report = json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])["report"]
    assert f"- {title}" in report["text"].split("Known problems, being fixed:")[1]
    assert title in request(port, "GET", "/api/report.html", headers=auth(port, token))[1].decode().split("Known problems")[1]
    status, body, _ = request(port, "POST", "/api/act", {"action": "report-sent", "via": "email", "to": "dana", "text": report["text"]},
                              auth(port, token, post=True))
    assert status == 200, body
    sent = next((repo.root / ".lae/reports").glob("REP-*.md")).read_text(encoding="utf-8")
    assert sent.rstrip().endswith(report["text"].rstrip())
    report = json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])["report"]
    assert f"- {title}" in report["text"].split("Known problems, being fixed:")[1], "the next update still names it"


def test_the_client_update_greets_the_client_by_first_name_and_says_where_it_is_live(server):
    """The update moved to the server and began "Hi Dana Weber," with "Live: version 0.1.0" and no address, under a
    "Live now" heading."""
    import re
    repo, port, token = server
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace("  - requirements\n", "  - requirements\n- id: dana\n  name: Dana Weber\n  role: client\n", 1), encoding="utf-8")
    settings = repo.root / ".lae/lae.yaml"
    settings.write_text(settings.read_text(encoding="utf-8").replace("places: []", "places:\n- {name: live, url: 'https://cornerbakery.example', branch: main}"), encoding="utf-8")
    deliver(repo)
    repo.lae("release", "0.1.0", "--place", "live")
    report = json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])["report"]
    assert report["text"].startswith("Hi Dana,\n")
    live = r"ersion 0\.1\.0 at https://cornerbakery\.example, since \d{1,2} [A-Z][a-z]{2} \(reported, not checked\)"
    assert re.search(rf"\nLive now: v{live}\.\n", report["text"])
    assert re.fullmatch(f"V{live}", report["live"]), "the page shows it under its own Live now heading"


def test_a_plan_with_nothing_in_it_waits_for_the_agent_and_cannot_be_approved(server):
    repo, port, token = server
    repo.lae("new", "plan", "--feature", "ORD")
    plan = next(p for p in json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])["plans"] if p["key"] == "ORD")
    assert plan["status"] == "drafting" and "its steps" in plan["missing"]
    status, body, _ = request(port, "POST", "/api/act", {"action": "approve-plan", "key": "ORD", "rev": plan["rev"]}, auth(port, token, post=True))
    assert status == 409 and "isn't finished" in json.loads(body)["error"]


def test_study_demo_is_served_sandboxed(server):
    repo, port, token = server
    folder = repo.root / ".lae/studies/how-it-works"
    folder.mkdir(parents=True)
    (folder / "demo.html").write_text("<p>demo</p>", encoding="utf-8")
    status, _body, headers = request(port, "GET", "/api/demo/how-it-works", headers=auth(port, token))
    assert status == 200 and "sandbox allow-scripts" in headers["Content-Security-Policy"]
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert request(port, "GET", "/api/demo/..%2F..%2Flae.yaml", headers=auth(port, token))[0] == 404


BROWSER_TESTS = Path(__file__).parent / "browser"


def busy_map(root):
    """Five more parts, each using the sample's parts, so the whole-system map has more than 8 connections."""
    import sys
    parts = root / ".lae/map/parts"
    existing = [p.stem for p in parts.glob("*.md")]
    for i in range(5):
        subprocess.run([sys.executable, "-m", "lae", "new", "part", f"Extra part {i + 1}"], cwd=root, capture_output=True, check=True)
        page = parts / f"extra-part-{i + 1}.md"
        page.write_text(page.read_text(encoding="utf-8").replace("depends_on: []", "depends_on:\n" + "".join(f"- {e}\n" for e in existing[:2])), encoding="utf-8")


@pytest.mark.browser
@pytest.mark.skipif(not shutil.which("node"), reason="node isn't installed")
def test_every_page_renders_and_every_owner_action_works_in_a_real_browser(tmp_path, monkeypatch):
    """The full sample project in headless Chrome: every route, then the owner's actions end to end."""
    import sys
    from sample_project import build
    monkeypatch.setenv("LAE_HOME", str(tmp_path / "home"))
    root = build(tmp_path / "corner")
    out = subprocess.run([sys.executable, "-m", "lae", "open", "--no-browser"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    url = out.stdout.split()[-1]
    try:
        study = "how-should-the-bakery-get-new-orders"
        source = next((root / ".lae/sources").rglob("SRC-*.md")).name[:15]
        log = next((root / ".lae/log").rglob("LOG-*.md")).name[:15]
        f = "#/features/order-a-cake"
        routes = ["#/home", "#/guide", "#/needs", "#/features", "#/features/all", "#/features/new", f, f + "/questions",
                  f + "/plan", f + "/activity", f + "/versions", f + "/req/ORD-1", "#/plans", "#/plans/ORD", "#/notes",
                  f"#/notes/{source}", "#/activity", f"#/activity/{log}", "#/decisions", "#/decisions/review",
                  "#/map/root", "#/map/flows", "#/map/flows/someone-orders-a-cake", "#/map/flows/the-bakery-packs-the-morning-orders", "#/map/flows/the-bakery-cancels-an-order", "#/map/flows/the-bakery-moves-a-pickup-day",
                  "#/report", "#/settings", "#/studies",
                  f"#/studies/{study}", f"#/studies/{study}/try", "#/studies/should-the-bakery-take-card-payments", "#/problem", "#/guide/playbook", "#/search/order"]
        (tmp_path / "routes.json").write_text(json.dumps(routes), encoding="utf-8")
        smoke = subprocess.run(["node", str(BROWSER_TESTS / "app_smoke.mjs"), url, str(tmp_path / "routes.json")],
                               capture_output=True, text=True, timeout=300, encoding="utf-8")
        if "SKIP" in smoke.stdout:
            pytest.skip("Chrome isn't installed")
        assert smoke.returncode == 0, smoke.stdout + smoke.stderr
        actions = subprocess.run(["node", str(BROWSER_TESTS / "app_actions.mjs"), url], capture_output=True, text=True, timeout=300, encoding="utf-8")
        assert actions.returncode == 0, actions.stdout + actions.stderr
        # Real mouse input on the map and a flow. A busy map (more than 8 connections) redraws when a part is
        # selected, which once left dragging, zoom and Fit moving a detached copy.
        busy_map(root)
        moves = subprocess.run(["node", str(BROWSER_TESTS / "app_interact.mjs"), url], capture_output=True, text=True, timeout=300, encoding="utf-8")
        assert moves.returncode == 0, moves.stdout + moves.stderr
    finally:
        subprocess.run([sys.executable, "-m", "lae", "open", "--stop"], cwd=root, capture_output=True)


def test_the_page_only_runs_its_own_script(server):
    """Record text that reached the page as markup can't run: scripts need this load's nonce."""
    repo, port, token = server
    status, body, headers = request(port, "GET", "/", headers=auth(port, token))
    csp = headers["Content-Security-Policy"]
    nonce = csp.split("'nonce-")[1].split("'")[0]
    assert "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert f'<script nonce="{nonce}">'.encode() in body


def test_ids_that_could_carry_markup_never_reach_the_page(server):
    repo, port, token = server
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## Open questions\n", "## Open questions\n### ORD-Q1 · Which day?\n"
                                                   "- for: owner\n- status: open\n- affects: ORD-1, <img/src=x/onerror=alert(1)>\n"), encoding="utf-8")
    body = request(port, "GET", "/api/state", headers=auth(port, token))[1].decode()
    assert "onerror" not in body and "invalid-id" in body
