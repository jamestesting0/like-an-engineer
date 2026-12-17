"""The web app server (web-app.md §2): who may read and change the records, and what the owner's clicks write."""

import http.client
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from conftest import SESSION, check_cmd, deliver, new_log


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


def test_a_copied_project_opens_its_own_app_not_the_originals(repo, tmp_path):
    """Copying a project folder copies its local state in `.git/lae`, the running app's address and sign-in included:
    `lae open` in the copy reused the original's running app, so the copy's page showed the original's records."""
    from urllib.parse import parse_qs, urlparse

    def opened(root) -> tuple[int, str]:
        url = urlparse(repo.lae("-C", str(root), "open", "--no-browser").split()[-1])
        return url.port, parse_qs(url.query)["t"][0]

    def shown_name(port, token) -> str:
        return json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])["project"]["name"]
    copy = tmp_path / "copy"
    original = opened(repo.root)
    try:
        shutil.copytree(repo.root, copy, symlinks=True)
        project = copy / ".lae/project.md"
        project.write_text(project.read_text(encoding="utf-8").replace("name: Test shop", "name: Copied shop"), encoding="utf-8")
        assert shown_name(*opened(copy)) == "Copied shop"
        assert shown_name(*original) == "Test shop"
    finally:
        if copy.exists():
            repo.lae("-C", str(copy), "open", "--stop")
        repo.lae("-C", str(repo.root), "open", "--stop")


def test_an_app_started_before_an_update_is_stopped_not_left_running(repo, monkeypatch):
    """An app started by the LAE before an update can't say which folder it serves, so `lae open --stop` said "isn't
    running" and left it running, and `lae open` started a second app beside it."""
    from urllib.parse import parse_qs, urlparse
    from lae.paths import read_json, write_json
    from lae.web import server as web_server
    url = urlparse(repo.lae("-C", str(repo.root), "open", "--no-browser").split()[-1])
    port, token = url.port, parse_qs(url.query)["t"][0]
    saved = repo.store().p.local / "web.json"
    write_json(saved, {k: v for k, v in read_json(saved, {}).items() if k != "root"})
    monkeypatch.setattr(web_server, "_ping", lambda *a: False)  # the older app has no /api/served
    try:
        assert "Stopped the web app." in repo.lae("-C", str(repo.root), "open", "--stop")
        for _ in range(30):
            if not web_server._answers(port, token):
                break
            time.sleep(0.1)
        assert not web_server._answers(port, token)
    finally:
        monkeypatch.undo()
        repo.lae("-C", str(repo.root), "open", "--stop")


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
    # S14: a problem seen on the live version reached the agent like any other, so it fixed it as a bug instead of
    # stabilising the live site first. Where it was seen now travels with it.
    status, body, _ = request(port, "POST", "/api/act", {"action": "problem", "id": "ORD-1", "text": "Prices show wrong",
                                                         "on": "live"}, auth(port, token, post=True))
    assert status == 200, body
    assert "Prices show wrong (seen on the live version)" in repo.lae("inbox", "list", "--json")


def test_an_incident_is_acknowledged_with_its_id_and_keeps_impact_separate_from_delivery(server):
    repo, port, token = server
    status, result = post_act(port, token, action="incident", text="The order did not appear", on="live")
    assert status == 200
    log_id = result["record"]
    doc = repo.store().find_doc(log_id)
    assert doc.section("What happened") == "The order did not appear"
    def incident():
        state = json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])
        return next(row for row in state["log"] if row["id"] == log_id)

    log = incident()
    assert log["incident"]["on"] == "live"
    assert log["incident"]["diagnosis"] == "unknown" and not log["incident"]["closed"]
    # S14: it reached the agent as a plain "problem", so the agent fixed it as a bug and left the live site broken
    # meanwhile; and the digest called it work a cut-off session left unfinished.
    assert "Incident on the live version: The order did not appear" in repo.lae("inbox", "list", "--json")
    assert "Unfinished" not in repo.lae("digest")
    doc.meta.update(type=["bug-fix", "incident"], affected_requirements=["ORD-1"], affected_flow="orders@v1",
                    diagnosis="supported", outcome="inconclusive")
    doc.set_section("Who was affected and for how long", "Two customers did not see the receipt.")
    doc.set_section("Why it happened", "The email queue stalled.")
    doc.save()
    log = incident()
    assert log["incident"]["diagnosis"] == "suspected" and log["incident"]["closed"]
    doc.set_section("Evidence for the cause", "The local worker log shows a stalled attempt.")
    doc.save()
    log = incident()
    assert log["incident"]["diagnosis"] == "supported"
    assert log["incident"]["impact"] == "Two customers did not see the receipt."
    assert log["incident"]["affectedFlow"] == "orders@v1"
    assert log["incident"]["requirements"] == ["ORD-1"]
    assert log["delivers"] == [] and repo.status("ORD-1") == "notstarted"


def test_every_web_action_reaches_the_agent_even_one_that_needs_nothing(repo):
    """S10: the owner's "It works" and a confirmed learned item were recorded, but nothing told the agent, so its
    next reply said it had handled "three of your five updates" when the owner had made seven."""
    import json as _json
    from conftest import deliver
    from lae.web.actions import run
    deliver(repo)
    run(repo.store(), {"action": "confirm", "id": "ORD-1", "note": "works on my phone"})
    items = _json.loads(repo.lae("inbox", "list", "--json"))["items"]
    assert any(i["request"] == "works" and "It works: A customer can pick a cake (works on my phone)" in i["text"] for i in items), items
    # Taken back before the agent handled it: the agent hears of the take back, never of a works that no longer stands.
    run(repo.store(), {"action": "takeback", "id": "ORD-1"})
    items = _json.loads(repo.lae("inbox", "list", "--json"))["items"]
    assert [i["request"] for i in items if i["ref"] == "ORD-1"] == ["takeback"], items


def test_an_incident_is_saved_even_when_its_checkpoint_is_deferred(server, monkeypatch):
    from lae.paths import LaeError, read_json
    from lae.web import actions

    repo, port, token = server

    def locked_index(*args):
        raise LaeError("The index is locked.")

    monkeypatch.setattr(actions, "record_commit", locked_index)
    status, result = post_act(port, token, action="incident", text="The order did not appear")
    assert status == 200 and result["message"] == "Report saved · checkpoint pending"
    store = repo.store()
    doc = store.find_doc(result["record"])
    assert doc.section("What happened") == "The order did not appear"
    assert store.p.rel(doc.path) in read_json(store.p.local / "pending-records.json", [])


def test_new_idea_resumes_its_notice_and_confirms_the_same_feature(server, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from lae import statements
    from lae.paths import LaeError

    repo, port, cookie = server
    data = {"action": "idea", "text": "Add a saved pickup window", "submission": "a" * 32}
    with monkeypatch.context() as transient:
        def unavailable(*_):
            raise LaeError("Notice could not be written")
        transient.setattr(statements, "inbox_add", unavailable)
        assert post_act(port, cookie, **data)[0] == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: post_act(port, cookie, **data), range(2)))
    assert all(code == 200 for code, _ in results)
    key = results[0][1]["record"]
    assert results[1][1]["record"] == key
    assert len([f for f in repo.store().features if f.doc.meta.get("idea_submission") == "a" * 32]) == 1
    assert len([n for n in repo.store().inbox if n.meta.get("request") == "idea" and n.meta.get("ref") == key]) == 1
    assert post_act(port, cookie, **(data | {"text": "Another idea"}))[0] == 409
    assert post_act(port, cookie, **(data | {"submission": "not-a-token"}))[0] == 409
    assert post_act(port, cookie, **(data | {"text": "A different idea", "submission":"b" * 32}))[0] == 200


def test_retrying_an_incident_returns_the_same_receipt_and_notifies_once(server):
    from concurrent.futures import ThreadPoolExecutor

    repo, port, token = server
    report = {"action": "incident", "text": "The original report", "on": "local", "submission": "a" * 32}
    with ThreadPoolExecutor(max_workers=2) as pool:
        submits = list(pool.map(lambda _: post_act(port, token, **report), range(2)))
    assert [code for code, _ in submits] == [200, 200]
    one = submits[0][1]["record"]
    assert submits[1][1]["record"] == one
    assert len([d for d in repo.store().log if d.meta.get("incident_submission") == "a" * 32]) == 1
    assert len([d for d in repo.store().inbox if d.meta.get("ref") == one]) == 1
    state = request(port, "GET", "/api/state", headers=auth(port, token))[1]
    assert b"incident_submission" not in state
    conflict, _ = post_act(port, token, **(report | {"text": "An edited report"}))
    assert conflict == 409
    code, separate = post_act(port, token, **(report | {"submission": "b" * 32}))
    assert code == 200 and separate["record"] != one


def test_retry_can_complete_a_report_saved_before_its_inbox_notice(server, monkeypatch):
    from lae import statements
    from lae.paths import LaeError

    repo, port, token = server
    report = {"action": "incident", "text": "Report awaiting its notice", "submission": "c" * 32}
    original = statements.inbox_add

    def unavailable(*args):
        raise LaeError("Could not save the notification.")

    monkeypatch.setattr(statements, "inbox_add", unavailable)
    code, _ = post_act(port, token, **report)
    assert code == 409
    initial = next(d for d in repo.store().log if d.meta.get("incident_submission") == "c" * 32)
    assert initial.section("What happened") == report["text"]
    assert not any(d.meta.get("ref") == initial.meta["id"] for d in repo.store().inbox)
    monkeypatch.setattr(statements, "inbox_add", original)
    code, caught_up = post_act(port, token, **report)
    assert code == 200 and caught_up["record"] == initial.meta["id"]
    assert len([d for d in repo.store().inbox if d.meta.get("ref") == initial.meta["id"]]) == 1


def test_incident_evidence_keeps_output_out_of_the_state_until_requested(server):
    from conftest import check_cmd, write_code

    repo, port, token = server
    write_code(repo)
    ev = repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]
    status, result = post_act(port, token, action="incident", text="A customer did not see the order")
    assert status == 200
    doc = repo.store().find_doc(result["record"])
    doc.meta["evidence"] = [ev]
    doc.save()
    state = json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])
    log = next(row for row in state["log"] if row["id"] == result["record"])
    assert log["evidence"][0]["id"] == ev and log["evidence"][0]["out"] is None
    path = f"/api/evidence-output/{ev}"
    assert request(port, "GET", path)[0] == 401
    status, output, _ = request(port, "GET", path, headers=auth(port, token))
    assert status == 200 and b"1 passed" in output


def test_reopening_a_learned_answer_withdraws_only_its_pending_correction(server):
    repo, port, token = server
    headers = auth(port, token, post=True)
    ids = [
        json.loads(repo.lae("new", "learned", title, "--plain", title, "--json"))["id"]
        for title in ("Orders close at five", "Pickup closes at six")
    ]
    for item in ids:
        status, body, _ = request(port, "POST", "/api/act", {
            "action": "learn", "id": item, "to": "corrected", "note": "The closing time changed.",
        }, headers)
        assert status == 200, body
    status, body, _ = request(port, "POST", "/api/act", {
        "action": "learn", "id": ids[0], "to": "open",
    }, headers)
    assert status == 200, body
    _, body, _ = request(port, "GET", "/api/state", headers=headers)
    state = json.loads(body)
    learned = {item["id"]: item["state"] for item in state["adoption"]["learned"]}
    assert learned == {ids[0]: "open", ids[1]: "corrected"}
    assert [item["ref"] for item in state["pending"] if item["request"] == "learned-corrected"] == ids[1:]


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
    from lae.web.state import build
    assert next(x for f in build(repo.store())["features"] for x in f["questions"] if x["id"] == "ORD-Q1")["by"] == "dana"
    # Gate B: the owner answering it for Dana in chat showed as "Dana's answer (chat)".
    repo.lae("answer", "ORD-Q1", "1 day", "--by", "owner", *SESSION)
    assert next(x for f in build(repo.store())["features"] for x in f["questions"] if x["id"] == "ORD-Q1")["by"] == "owner"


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


PLAN = "## In short\nAn order page.\n", "## Cost\n{cost}\n", "## Steps\n### ORD-S1 · Order page\n- covers: ORD-1\n- size: small\n"


def fill_plan(path: Path, cost="None.") -> Path:
    """The agent fills in a plan template, so it can be approved."""
    text = path.read_text(encoding="utf-8")
    for section in PLAN:
        text = text.replace(section.split("\n", 1)[0] + "\n", section.format(cost=cost), 1)
    path.write_text(text, encoding="utf-8")
    return path


def ready_plan(repo, cost="None.") -> Path:
    repo.lae("new", "plan", "--feature", "ORD")
    return fill_plan(repo.root / ".lae/features/order-a-cake/plan.md", cost)


def plan_of(repo, key="ORD") -> dict:
    from lae.web.state import build
    return next(p for p in build(repo.store())["plans"] if p["key"] == key)


def act(repo, **data) -> str:
    from lae.web.actions import run
    return run(repo.store(), data)


def test_a_just_approved_plan_offers_withdraw_and_approve_names_the_version_freeze_writes(repo):
    """Withdraw approval never showed (the page waited for a flag the state never sent), and after a withdrawal the
    button said "Approve version 1" while the click wrote version 2."""
    ready_plan(repo)
    act(repo, action="approve-plan", key="ORD")
    assert plan_of(repo)["justApproved"] == 1
    act(repo, action="withdraw-plan", key="ORD", v=1)
    plan = plan_of(repo)
    assert plan["status"] == "waiting" and plan["next"] == 2 and plan["justApproved"] is None
    act(repo, action="approve-plan", key="ORD")
    assert plan_of(repo)["version"] == 2
    # Without a version named, withdrawing takes the latest one still standing, not the one withdrawn before.
    act(repo, action="withdraw-plan", key="ORD")
    assert plan_of(repo)["next"] == 3


def test_a_withdrawn_approval_reaches_the_agent_as_stop_not_go(repo):
    """Trial 2: the owner approved a plan, then withdrew it in the web app; the agent's inbox still held "You approved
    the plan" and nothing about the withdrawal, so the agent would have started work the owner had taken back. The
    feature also kept saying "Agreeing what to build" after its version was agreed and its plan approved."""
    import json
    ready_plan(repo)
    act(repo, action="agree", key="ORD")
    act(repo, action="approve-plan", key="ORD")
    assert "Order a cake (ORD) · Approved · not started" in repo.lae("status"), repo.lae("status")
    act(repo, action="withdraw-plan", key="ORD", v=1)
    assert "Order a cake (ORD) · Agreed" in repo.lae("status")
    items = json.loads(repo.lae("inbox", "list", "--json"))["items"]
    requests = [i["request"] for i in items if i["ref"] == "ORD"]
    assert "plan-approved" not in requests and "withdrawn" in requests, items
    assert "stop and ask" in next(i for i in items if i["request"] == "withdrawn")["text"]


def test_the_feature_menu_pauses_drops_and_brings_back_with_a_reason(repo):
    """Trial 2: web-app.md promised a feature menu (pause, drop, delete an idea), but the app had none; and a deleted
    idea's "draft this" request stayed open for the agent."""
    import json
    import pytest
    from lae.paths import LaeError
    act(repo, action="idea", text="Gift cards customers can buy online")
    key = next(f.key for f in repo.store().features if f.title.startswith("Gift cards"))
    act(repo, action="feature-stage", key=key, to="drop", why="Not this year")
    assert repo.store().feature(key).stage == "dropped"
    assert "Not this year" in repo.store().feature(key).doc.section("Change log")
    open_items = json.loads(repo.lae("inbox", "list", "--json"))["items"]
    assert [i["request"] for i in open_items if i["ref"] == key] == ["feature-drop"], open_items
    act(repo, action="feature-stage", key=key, to="bring-back")
    assert repo.store().feature(key).stage == "idea"
    with pytest.raises(LaeError):
        act(repo, action="feature-stage", key="ORD", to="pause", why="")
    act(repo, action="feature-stage", key="ORD", to="pause", why="The kitchen is closed in August")
    assert repo.store().feature("ORD").stage == "paused"
    assert "kitchen is closed in August" in repo.store().feature("ORD").doc.section("Change log")


def test_the_page_names_the_branch_it_shows(repo):
    """Trial 2: on a side branch nothing said so, though what the owner saves there reaches the main project only
    when it's merged (web-app.md, Another branch)."""
    from lae.web.state import build
    assert build(repo.store())["project"]["branch"] is None
    repo.git("checkout", "-q", "-b", "try-gift-cards")
    assert build(repo.store())["project"]["branch"] == "try-gift-cards"


def test_withdraw_is_offered_only_until_the_agent_starts_on_it(repo):
    from lae.web.state import build
    feature = next(f for f in build(repo.store())["features"] if f["key"] == "ORD")
    assert feature["justAgreed"] == 1 and feature["nextVersion"] == 2
    ready_plan(repo)
    act(repo, action="approve-plan", key="ORD")
    log = new_log(repo, "Order page", steps=["ORD-S1"])
    assert log and plan_of(repo)["justApproved"] is None
    assert next(f for f in build(repo.store())["features"] if f["key"] == "ORD")["justAgreed"] is None


def test_a_withdrawn_flow_approval_numbers_the_next_draft_as_freeze_will(repo):
    from lae.web.state import build
    repo.lae("new", "flow", "Someone orders")
    flow = repo.root / ".lae/map/flows/someone-orders.md"
    flow.write_text(flow.read_text(encoding="utf-8").replace("## Steps\n", "## Steps\n1. Picks a cake.\n2. Pays.\n"), encoding="utf-8")
    act(repo, action="approve-flow", id="someone-orders")
    assert build(repo.store())["flows"][0]["justApproved"] == 1
    act(repo, action="withdraw-flow", id="someone-orders", v=1)
    shown = build(repo.store())["flows"][0]
    assert shown["draft"]["v"] == 2 and shown["justApproved"] is None
    act(repo, action="approve-flow", id="someone-orders")
    assert build(repo.store())["flows"][0]["versions"][0]["v"] == 2
    new_log(repo, "Order page", flow="someone-orders@v2")  # the agent works from it: too late to withdraw
    assert build(repo.store())["flows"][0]["justApproved"] is None


def test_a_plan_waits_from_when_it_became_ready_not_from_its_empty_template(repo):
    """A template left for days and filled in today used to show "waiting 3 days" at once, and never appeared under
    "Since you last looked" for an owner who looked in between."""
    import os
    from datetime import datetime, timedelta
    import yaml
    repo.lae("new", "plan", "--feature", "ORD")
    path = repo.root / ".lae/features/order-a-cake/plan.md"
    days_ago = (datetime.now().astimezone() - timedelta(days=3)).isoformat(timespec="seconds")
    _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
    path.write_text("---\n" + yaml.safe_dump({**yaml.safe_load(front), "created": days_ago}, sort_keys=False) + "---\n" + body,
                    encoding="utf-8")
    repo.git("add", ".lae")
    subprocess.run(["git", "commit", "-qm", "the empty template"], cwd=repo.root, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_DATE": days_ago, "GIT_COMMITTER_DATE": days_ago})
    today = datetime.now().strftime("%Y-%m-%d")
    fill_plan(path)  # today, not committed yet
    plan = plan_of(repo)
    assert plan["status"] == "waiting" and plan["draftedAt"].startswith(today), plan["draftedAt"]
    repo.git("add", ".lae")
    repo.git("commit", "-qm", "the plan")
    assert plan_of(repo)["draftedAt"].startswith(today)


def test_the_plan_cost_on_the_approval_row_is_the_whole_line(repo):
    ready_plan(repo, cost="About €15 a month plus 1.5 % per order.\n\nThe payment service bills monthly.")
    assert plan_of(repo)["costShort"] == "About €15 a month plus 1.5 % per order."


def test_asking_for_changes_shows_on_the_plan_until_the_agent_takes_it_up(repo):
    ready_plan(repo)
    act(repo, action="plan-changes", key="ORD", text="Keep a copy for 30 days, not 7")
    assert plan_of(repo)["asked"] == ["Keep a copy for 30 days, not 7"]
    request = next(d for d in repo.store().inbox if d.meta.get("request") == "plan-changes")
    repo.lae("inbox", "done", request.meta["id"])
    assert plan_of(repo)["asked"] == []


def workflow_of(port, token, wf_id) -> dict:
    return next(w for w in json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])["workflows"] if w["id"] == wf_id)


def test_approving_a_workflow_on_its_page_is_bound_to_what_the_page_showed(server):
    """Approve sends back what the page showed. Once the project moved on (here another click in the app), or from
    another checkout, it is refused in plain words and nothing is installed; the page's latest binding installs it.
    The refusal says what moved: other work saved meanwhile isn't "this workflow changed", which sent the owner
    looking for a difference that wasn't there."""
    from test_workflows import WF, new_workflow
    repo, port, token = server
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    shown = workflow_of(port, token, WF)
    head = repo.git("rev-parse", "HEAD")
    post = lambda body: request(port, "POST", "/api/act", body, auth(port, token, post=True))  # noqa: E731
    assert post({"action": "workflow-changes", "id": WF, "text": "Say which tests run"})[0] == 200
    assert repo.git("rev-parse", "HEAD") != head, "the request was committed, so the page's commit is out of date"
    status, body, _ = post({"action": "workflow-approve", "id": WF, "binding": shown["binding"]})
    error = json.loads(body)["error"]
    assert status == 409 and "Other work was saved" in error and "review it again" in error and "changed since" not in error
    status, body, _ = post({"action": "workflow-approve", "id": WF, "binding": {**shown["binding"], "skill": "0" * 64}})
    error = json.loads(body)["error"]
    assert status == 409 and "This workflow changed since you opened it" in error and "look at it again" in error
    latest = workflow_of(port, token, WF)
    assert latest["asked"] == ["Say which tests run"]
    status, body, _ = post({"action": "workflow-approve", "id": WF, "binding": {**latest["binding"], "root": str(repo.root.parent / "another-clone")}})
    assert status == 409 and "another copy of the project" in json.loads(body)["error"]
    assert not (repo.root / ".claude/skills" / WF).exists()
    status, body, _ = post({"action": "workflow-approve", "id": WF, "binding": latest["binding"]})
    assert status == 200 and json.loads(body)["message"] == "Version 1 approved."
    approved = workflow_of(port, token, WF)
    assert approved["installed"] is None and approved["latestApproved"] == 1
    assert not (repo.root / ".claude/skills" / WF).exists()
    version = approved["versions"][0]
    assert version["exportText"] == (repo.root / f".lae/workflows/{WF}/versions/v1/SKILL.md").read_text(encoding="utf-8")
    assert post({"action": "workflow-install", "id": WF, "version": 1, "binding": shown["binding"]})[0] == 409
    assert post({"action": "workflow-install", "id": WF, "version": 1, "binding": version["binding"]})[0] == 200
    installed = workflow_of(port, token, WF)
    assert installed["installed"]["version"] == 1 and installed["waiting"] is None
    assert (repo.root / ".claude/skills" / WF / "SKILL.md").is_file()


def test_a_click_in_the_app_commits_only_what_it_wrote(server):
    """Every action committed the whole `.lae` folder: approving a workflow swept an unsaved sentence in an unrelated
    study into the app's commit. Someone else's unsaved and staged edits stay as they were, outside the commit."""
    from test_studies import SLUG, ready_study
    from test_workflows import WF, new_workflow
    repo, port, token = server
    ready_study(repo)
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    study = f".lae/studies/{SLUG}/study.md"
    assert (repo.root / study).is_file()
    (repo.root / study).write_text((repo.root / study).read_text(encoding="utf-8") + "\nAn unsaved sentence.\n", encoding="utf-8")
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8") + "\nA staged line.\n", encoding="utf-8")
    repo.git("add", ".lae/project.md")
    before = repo.git("rev-parse", "HEAD").strip()
    assert post_act(port, token, action="workflow-changes", id=WF, text="Say which tests run")[0] == 200
    assert post_act(port, token, action="workflow-approve", id=WF, binding=workflow_of(port, token, WF)["binding"])[0] == 200
    committed = repo.git("diff", "--name-only", before, "HEAD").split()
    assert study not in committed and ".lae/project.md" not in committed, committed
    assert any(f.startswith(".lae/inbox/") for f in committed) and not any(f.startswith(".claude/skills/") for f in committed)
    assert "An unsaved sentence." in (repo.root / study).read_text(encoding="utf-8")
    assert repo.git("diff", "--name-only").split() == [study]
    assert repo.git("diff", "--cached", "--name-only").split() == [".lae/project.md"]


def test_a_workflows_page_data_reads_the_way_the_owner_sees_it(repo):
    """The sentence reads on from "when" ("when you ask…", not "when: You ask…"); the check against real runs
    survives the page's ID cleaning (as `checked` it became "invalid-id"); and each approved version keeps its own
    steps, for the read-only view."""
    from lae.records import load
    from lae.web.state import safe_build
    from test_workflows import STEPS, WF, approved, lae_dir
    approved(repo)
    doc = load(lae_dir(repo) / "workflow.md")
    doc.set_section("Steps", STEPS + "6. [Your agent] Records the release.\n")
    doc.set_section("Notes", "- Checked against the last 3 times: same steps.")
    doc.save()
    w = next(x for x in safe_build(repo.store())["workflows"] if x["id"] == WF)
    assert w["sentence"] == "Your agent uses this when you ask to release or put the latest version live."
    assert w["checkedRuns"] == "Checked against the last 3 times: same steps."
    assert len(w["versions"][0]["steps"]) == 5 and len(w["steps"]) == 6, "version 1 as approved, the draft as written"


def test_a_waiting_version_shows_what_is_in_force_and_exactly_what_would_change(repo):
    """With an automatic version 1 installed and an on-request version 2 waiting, the line under the title said
    "Your agent uses this only when you ask for it by name", version 2's setting, not the one in force; and the
    page showed version 1's instructions only, never the wording the owner was approving."""
    from test_workflows import SKILL, WF, approved, write_workflow
    receipt = repo.root.parent / "home" / ".lae" / "receipts" / "antigravity.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text("{}", encoding="utf-8")
    approved(repo)
    v2 = (SKILL.format(extra="disable-model-invocation: true\n")
          .replace("Clear the build cache first, or the old pages go live.", "Clear the build cache and the CDN first, or the old pages go live."))
    write_workflow(repo, on_request=True, skill=v2, run="on-request")
    repo.lae("workflows", "propose", WF)
    w = wf_page(repo, WF)
    assert w["waiting"]["version"] == 2 and w["installed"]["version"] == 1
    assert w["sentence"] == "Your agent uses this when you ask to release or put the latest version live."
    assert w["run"] == "auto", "the list and the cards say when the version in use applies"
    assert not w["antigravity"], "the version in use is used on its own anyway; no warning that Antigravity may"
    assert w["trigger"] == "From now on, your agent uses this only when you ask for it by name."
    wording = w["wording"]
    assert (wording["added"], wording["removed"]) == (2, 1)
    lines = [line for hunk in wording["hunks"] for line in hunk]
    assert ["+", "disable-model-invocation: true"] in lines
    assert ["-", "Clear the build cache first, or the old pages go live."] in lines
    assert ["+", "Clear the build cache and the CDN first, or the old pages go live."] in lines
    assert all(op in (" ", "-", "+") for op, _ in lines) and len(lines) < len(v2.splitlines()), "only the changes, with a little context"
    # The same trigger, new wording: no trigger line, but the wording still shows; nothing waiting, neither.
    write_workflow(repo, skill=SKILL.format(extra="").replace("Clear the build cache first", "Always clear the build cache first"), run="auto")
    repo.lae("workflows", "propose", WF)
    w = wf_page(repo, WF)
    assert w["trigger"] is None and w["wording"]["added"] == 1
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    w = wf_page(repo, WF)
    assert w["trigger"] is None and w["wording"] is None


def test_setting_aside_declining_and_retiring_from_the_page(repo):
    """Each button calls the workflow's own command as the owner; the agent hears about a decline and a retirement,
    and retiring needs a reason."""
    import shutil
    from lae.paths import LaeError
    from lae.workflows import find
    from test_workflows import WF, approved, new_workflow
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    act(repo, action="workflow-not-now", id=WF)
    assert find(repo.store(), WF).meta.get("aside") and not find(repo.store(), WF).meta.get("proposed")
    repo.lae("workflows", "propose", WF)
    act(repo, action="workflow-decline", id=WF)
    assert find(repo.store(), WF).status == "declined"
    assert "workflow-declined" in {d.meta.get("request") for d in repo.store().inbox}
    shutil.rmtree(repo.root / ".lae/workflows" / WF)
    approved(repo)
    with pytest.raises(LaeError, match="Say why"):
        act(repo, action="workflow-retire", id=WF, why=" ")
    act(repo, action="workflow-retire", id=WF, why="We release from the hosting dashboard now")
    assert find(repo.store(), WF).status == "retired" and not (repo.root / ".claude/skills" / WF).exists()
    assert "workflow-retired" in {d.meta.get("request") for d in repo.store().inbox}


def test_an_old_part_id_never_takes_work_from_the_part_that_has_that_id_now(repo):
    """Final review: after `form` was renamed `sender-form`, a new part called `form` was made (before LAE refused
    that), and work logged against `form` showed `sender-form` as being built."""
    from lae.web.state import safe_build
    for pid, aliases in (("sender-form", ["form"]), ("form", [])):
        repo.write(f".lae/map/parts/{pid}.md", f"---\nkind: part\nid: {pid}\ntitle: {pid}\nparent: ''\nrole: internal\n"
                   f"aliases: {aliases}\npaths: []\ndepends_on: []\n---\n## What it does\n")
    repo.lae("new", "log", "Reword the form")
    path = max((repo.root / ".lae/log").rglob("LOG-*.md"), key=lambda p: p.stat().st_mtime_ns)
    text = path.read_text(encoding="utf-8")
    assert "outcome: in-progress" in text
    path.write_text(text.replace("parts: []", "parts: [form]"), encoding="utf-8")
    comps = safe_build(repo.store())["comps"]
    assert comps["form"]["building"] and not comps["sender-form"]["building"]


def test_a_workflow_no_run_backs_tells_the_page_it_is_not_tried_here(repo):
    """Gate review: only a workflow the owner asked for said "not tried here yet"; one written from history or an
    offer with no verified run read as proven. The page gets both facts, and asked-for wins the wording."""
    from lae.records import load
    from lae.web.state import safe_build
    from test_workflows import WF, lae_dir, new_workflow
    new_workflow(repo)
    w = next(x for x in safe_build(repo.store())["workflows"] if x["id"] == WF)
    assert w["untried"] and w["notTried"], "asked for: the page says 'Requested by you · not tried here yet'"
    doc = load(lae_dir(repo) / "workflow.md")
    doc.meta["started"] = "offered"
    doc.save()
    w = next(x for x in safe_build(repo.store())["workflows"] if x["id"] == WF)
    assert w["untried"] and not w["notTried"], "offered with no run behind it: the page says 'Not tried here yet'"


@pytest.mark.parametrize("on_request, said", [
    (True, "Your agent no longer uses this, even when you ask for it by name."),
    (False, "Your agent no longer uses this when you ask to release or put the latest version live.")])
def test_a_retired_workflow_says_the_agent_no_longer_uses_it(repo, on_request, said):
    """A retired on-request workflow read "For when you ask for it by name.", as if it still worked (gate review, item 9)."""
    from test_workflows import WF, approved
    approved(repo, on_request=on_request)
    act(repo, action="workflow-retire", id=WF, why="We release from the hosting dashboard now")
    assert wf_page(repo, WF)["sentence"] == said


def test_retiring_over_a_copy_edited_by_hand_is_refused_in_the_owners_words(repo):
    """LAE never removes an edited copy. The owner is told so without file paths or a terminal command, and what
    to do instead."""
    from lae.paths import LaeError
    from test_workflows import WF, approved
    approved(repo)
    copy = repo.root / f".agents/skills/{WF}/SKILL.md"
    copy.write_text(copy.read_text(encoding="utf-8") + "\nAlways ask twice.\n", encoding="utf-8")
    with pytest.raises(LaeError) as refused:
        act(repo, action="workflow-retire", id=WF, why="Not needed")
    said = str(refused.value)
    assert "changed outside LAE" in said and "Ask your agent" in said and "`" not in said and "SKILL.md" not in said
    assert copy.is_file()


def wf_page(repo, wf_id: str) -> dict:
    from lae.web.state import safe_build
    return next(x for x in safe_build(repo.store())["workflows"] if x["id"] == wf_id)


def test_a_change_set_aside_stays_on_the_page_and_can_be_brought_back(repo):
    """Not now on a new version of a workflow in use used to leave no trace of that version on the page or in the
    list. It stays, numbered, and Bring back puts it in front of the owner again."""
    from test_workflows import GOOD, WF, approved, write_workflow
    approved(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    repo.lae("workflows", "propose", WF)
    act(repo, action="workflow-not-now", id=WF)
    w = wf_page(repo, WF)
    assert w["installed"]["version"] == 1 and w["waiting"] is None
    assert w["aside"]["version"] == 2 and w["statusWords"] == "In use · version 1 · version 2 set aside"
    assert act(repo, action="workflow-bring-back", id=WF) == "Waiting for you again"
    w = wf_page(repo, WF)
    assert w["waiting"]["version"] == 2 and w["aside"] is None


@pytest.mark.parametrize("case", ["only-approval", "earlier-version-in-use", "copy-edited-by-hand"])
def test_taking_back_a_chat_approval_says_what_it_did(repo, case):
    """After "That's not right" on an approval the agent recorded, the page said the agent was "still writing" the
    workflow and the toast only "Saved". Now both say the approval was taken back and what is installed, and the
    note that Antigravity may use it goes with the copies. The line under the title said "Your agent uses this…"
    with nothing installed, and the toast said "your agent no longer uses it" though a copy edited by hand stays
    where the coding apps read it."""
    from lae.statements import unacknowledged
    from test_workflows import SESSION, SKILL, WF, new_workflow, write_workflow
    receipt = repo.root.parent / "home" / ".lae" / "receipts" / "antigravity.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text("{}", encoding="utf-8")
    new_workflow(repo, on_request=True)
    repo.lae("workflows", "propose", WF)
    if case == "earlier-version-in-use":
        act(repo, action="workflow-approve", id=WF, binding=wf_page(repo, WF)["binding"])
        v1 = wf_page(repo, WF)["versions"][0]
        act(repo, action="workflow-install", id=WF, version=1, binding=v1["binding"])
        write_workflow(repo, on_request=True, skill=SKILL.format(extra="disable-model-invocation: true\n")
                       .replace("Clear the build cache", "Wipe the build cache"))
        repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    v = wf_page(repo, WF)["versions"][0]
    act(repo, action="workflow-install", id=WF, version=v["version"], binding=v["binding"])
    assert wf_page(repo, WF)["antigravity"]
    copy = repo.root / f".claude/skills/{WF}/SKILL.md"
    if case == "copy-edited-by-hand":
        copy.write_text(copy.read_text(encoding="utf-8") + "\nAlways ask twice.\n", encoding="utf-8")
    said = next(a for a in unacknowledged(repo.store()) if a["kind"] == "workflow-approve")
    message = act(repo, action="ack-wrong", id=said["id"])
    w = wf_page(repo, WF)
    if case == "earlier-version-in-use":
        assert message == "Approval taken back · version 1 is in use again"
        assert w["installed"]["version"] == 1 and w["takenBack"]["version"] == 2 and w["antigravity"]
        assert w["sentence"] == "Your agent uses this only when you ask for it by name."
        return
    assert w["installed"] is None and w["takenBack"]["version"] == 1
    assert w["statusWords"] == "Approval taken back" and not w["antigravity"]
    assert w["sentence"] == "For when you ask for it by name."
    if case == "only-approval":
        assert message == "Approval taken back · your agent no longer uses it"
        assert not w["takenBack"]["kept"] and not w["copies"]
    else:
        assert copy.is_file() and message == "Approval taken back · a copy edited by hand is still installed"
        assert w["takenBack"]["kept"] and w["changedOutside"]
        assert w["copies"] == [{"path": f".claude/skills/{WF}/SKILL.md", "state": "changed"}]


@pytest.mark.parametrize("end", ["retire", "decline"])
def test_a_workflow_retired_or_declined_after_not_now_says_so_and_offers_nothing_to_bring_back(repo, end):
    """Retiring or declining leaves the set-aside mark, so the page showed only "Version 2 · set aside" with Bring
    back, never that the workflow was retired or declined, and "Your agent uses this when …"."""
    from test_workflows import GOOD, WF, approved, new_workflow, write_workflow
    if end == "retire":
        approved(repo)
        write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    else:
        new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    act(repo, action="workflow-not-now", id=WF)
    if end == "retire":
        act(repo, action="workflow-retire", id=WF, why="We release from the hosting dashboard now")
    else:
        act(repo, action="workflow-decline", id=WF)
    w = wf_page(repo, WF)
    assert w["aside"] is None and w["statusWords"] == ("Retired" if end == "retire" else "Declined")
    assert w["sentence"] == ("Your agent no longer uses this" if end == "retire" else "For") + " when you ask to release or put the latest version live."
    if end == "retire":
        assert w["retired"]["version"] == 1, "the page shows the steps of the version it retired, not the draft set aside"


def test_the_project_guide_reads_what_adoption_read_and_the_accounts_as_written(repo):
    """An acceptance trial's guide said "learned from 45 files, 1 commits", and showed an account written as a list
    item, `- **Shop email account** (owned by …): what it's for`, with its asterisks."""
    from lae.web.state import build
    repo.lae("survey")
    repo.lae("adopt", "plan", "standard")
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace("## Accounts and costs\n", "## Accounts and costs\n"
                     "- **Shop email account** (owned by Sam): sends the confirmation emails. No extra cost.\n"
                     "- Card payments account (`PAY_KEY`, `PAY_SECRET`).\n- Web host for the shop; a domain name if it moves.\n\n"
                     "All logins live in `.env`, kept out of git.\n"), encoding="utf-8")
    state = build(repo.store())
    assert [a[:2] for a in state["guide"]["accounts"]] == [
        ["Shop email account (owned by Sam)", "Sends the confirmation emails. No extra cost."],
        # Owner reviews found lines without a colon shown wholly in bold, the note after the list missing, and two
        # accounts joined by a semicolon shown as one name with the other as its description.
        ["Card payments account", "`PAY_KEY`, `PAY_SECRET`"], ["Web host for the shop", ""], ["A domain name if it moves", ""]]
    assert state["guide"]["accountsNote"] == "All logins live in `.env`, kept out of git."
    assert state["adoption"]["read"] == "1 file and 1 saved change (not counting merges)"


def test_the_pages_scripts_never_declare_one_name_twice():
    """The page's scripts are classic scripts sharing one scope: a name declared at the top of two files (a helper
    added to one page that another already has) stops the whole page at load."""
    import re
    from importlib import resources
    names = []
    for f in sorted((resources.files("lae") / "web" / "static" / "app").iterdir()):
        if f.name.endswith(".js"):
            names += [(m.group(1), f.name) for m in re.finditer(r"^(?:const|let|var|function|async function|class) ([\w$]+)", f.read_text(encoding="utf-8"), re.M)]
    from collections import Counter
    twice = sorted({(n, f) for n, f in names if Counter(x for x, _ in names)[n] > 1})
    assert not twice, twice


def test_the_guide_keeps_a_hyphenated_word_whole_in_words_we_use(repo):
    """An owner's guide showed "War | style match**: each player…": the word list split a bold term at its hyphen and
    left the asterisks in its meaning."""
    from lae.web.state import build
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace("## Words we use\n", "## Words we use\n"
                     "- **Same-day cake**: a cake ordered before 9 am for that afternoon. **Next-day cake**: any other.\n"
                     "- Pickup slot - half an hour at the counter.\n- Tray-bake: a cake sold by the slice.\n"), encoding="utf-8")
    words = build(repo.store())["guide"]["words"]
    assert ["Same-day cake", "a cake ordered before 9 am for that afternoon. **Next-day cake**: any other."] in words
    assert ["Pickup slot", "half an hour at the counter."] in words and ["Tray-bake", "a cake sold by the slice."] in words


def test_a_flow_reads_as_whole_steps_and_every_branch(repo):
    """The swimlane cut steps to three lines and drew one branch. The list shows each step whole, a file path aside
    as its technical detail, and every branch, a "back to n" one as a loop."""
    from sample_project import set_meta
    from test_flows import write_flow

    from lae.web.state import Baseline, flow_state

    path = write_flow(repo, "Someone orders", "1. [order-pages] Picks a cake by its `cake_id`.\n"
                      "2. [order-server] Saves the order (shop/orders.py) in one go.\n"
                      "   - if the shop is closed → [order-pages] Shows \"We're closed\".\n   - if the day is full → back to 1\n"
                      "3. [email-sender] Emails the bakery.\n")
    set_meta(path, group="Orders & pickup")
    store = repo.store()
    flow = flow_state(store, next(d for d in store.flows if d.meta["id"] == "someone-orders"), Baseline(store))
    assert flow["group"] == "Orders & pickup"
    assert [(s["text"], s["tech"]) for s in flow["steps"]] == [
        ("Picks a cake by its `cake_id`.", []), ("Saves the order in one go.", ["shop/orders.py"]), ("Emails the bakery.", [])]
    assert [(b["after"], b["c"], b["t"], b["back"]) for b in flow["branches"]] == [
        (1, "order-pages", "Shows \"We're closed\".", None), (1, "", "back to 1", 1)]


def test_work_links_only_to_decisions_that_exist_and_keeps_proposals_unapproved(repo):
    from lae.web.state import build

    decision = json.loads(repo.lae("new", "decision", "Offer two pickup times", "--feature", "ORD",
                                   "--status", "proposed", "--why", "One time fills up.", "--json"))
    did = decision["id"]
    linked = new_log(repo, "Compare pickup times", decisions=[did, "DEC-260101-MISS", did])
    other = new_log(repo, "Another question about pickup times")
    data = build(repo.store())
    entries = {e["id"]: e for e in data["log"]}
    assert entries[linked]["decisions"] == [did]
    assert "decisions" not in entries[other]
    assert next(d for d in data["decisions"] if d["id"] == did)["status"] == "proposed"

    Path(decision["path"]).unlink()
    current = next(e for e in build(repo.store())["log"] if e["id"] == linked)
    assert "decisions" not in current


def test_history_distinguishes_an_unavailable_check_from_a_failing_one(repo):
    import sys
    from conftest import set_log
    from lae.web.state import build

    log = new_log(repo, "Run both checks")
    repo.write("missing.py", "import missing_package_for_this_test\n")
    repo.write("fail.py", "raise SystemExit(1)\n")
    runs = [repo.lae("verify", "--covers", "ORD-1", "--", sys.executable, name, ok=False).split(":")[0]
            for name in ("missing.py", "fail.py")]
    set_log(repo, log, evidence=runs)
    entry = next(e for e in build(repo.store())["log"] if e["id"] == log)
    unavailable, failed = entry["evidence"]
    assert unavailable["exit"] and unavailable["unrun"]
    assert failed["exit"] and not failed.get("unrun")


def test_a_piece_of_work_checked_in_several_runs_says_what_every_run_showed(repo):
    """The adoption baseline cited three test runs and the page said "22 automated tests passed": the first run's
    result only, though 32 tests had run across the three."""
    import sys
    from lae.web.state import build
    from conftest import set_log, write_code
    write_code(repo)
    repo.write("tests_shop/test_prices.py", "".join(f"def test_price_{i}():\n    assert {i} >= 0\n\n\n" for i in range(3)))
    log = new_log(repo, "LAE learned this project")
    runs = [repo.lae("verify", "--covers", rid, "--", sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", path).split(":")[0]
            for rid, path in (("ORD-1", "tests_shop/test_orders.py"), ("ORD-2", "tests_shop/test_prices.py"))]
    set_log(repo, log, outcome="done", delivers=["ORD-1", "ORD-2"], checked=["ORD-1", "ORD-2"], evidence=runs)
    entry = next(e for e in build(repo.store())["log"] if e["id"] == log)
    assert entry["evidencePlain"] == "2 test runs passed: 1 and 3 automated tests"


def test_two_screenshots_in_the_same_second_keep_their_own_files(repo, monkeypatch):
    """Every incident screenshot was named after the second it arrived, so a second report overwrote the first one's."""
    import base64
    from datetime import datetime
    import lae.web.actions as actions

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 2, 15, 12, 20)
    monkeypatch.setattr(actions, "datetime", Frozen)
    red, blue = b"red-png-bytes", b"blue-png-bytes"
    for title, raw in (("Red banner on checkout", red), ("Blue page on login", blue)):
        act(repo, action="incident", text=title, image="data:image/png;base64," + base64.b64encode(raw).decode())
    shots = {d.meta["title"]: d.meta["image"] for d in repo.store().log if d.meta.get("image")}
    folder = repo.root / ".lae/attachments"
    assert (folder / shots["Red banner on checkout"]).read_bytes() == red
    assert (folder / shots["Blue page on login"]).read_bytes() == blue


def test_the_saved_update_file_is_built_from_the_text_the_page_shows(server):
    repo, port, token = server
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace("  - requirements\n", "  - requirements\n- id: dana\n  name: Dana Weber\n  role: client\n", 1), encoding="utf-8")
    from lae.views import to_html
    report = json.loads(request(port, "GET", "/api/state", headers=auth(port, token))[1])["report"]
    assert report["html"] == to_html("Progress report", report["text"])


def test_guide_download_keeps_headings_first_bullet_and_cost_table(server):
    repo, port, token = server
    doc = repo.store().project_doc
    doc.set_section("How to run it", "Run `shop --open`.\n- **First**: <shop>\n- Second")
    doc.set_section("Accounts and costs", "| What | Cost |\n|---|---|\n| Domain | €12 & tax |")
    doc.save()
    status, content, headers = request(port, "GET", "/api/guide.html", headers=auth(port, token))
    assert status == 200 and "project-guide.html" in headers["Content-Disposition"]
    guide = content.decode()
    assert "<h2>How to run it</h2>" in guide and "<code>shop --open</code>" in guide
    assert "<ul><li><strong>First</strong>: &lt;shop&gt;</li><li>Second</li></ul>" in guide
    assert '<th scope="col">What</th>' in guide and "<td>€12 &amp; tax</td>" in guide


def test_a_state_build_asks_git_each_question_once(repo, monkeypatch):
    """A save on a busy project took over two seconds: the build asked git the same questions over 160 times."""
    deliver(repo)
    from lae.web.state import build
    calls = []
    real = subprocess.run

    def counting(args, *a, **k):
        if args and args[0] == "git":
            calls.append(tuple(args))
        return real(args, *a, **k)
    monkeypatch.setattr(subprocess, "run", counting)
    build(repo.store())
    repeated = {c for c in calls if calls.count(c) > 1}
    assert not repeated, repeated


def test_a_state_build_runs_git_a_fixed_number_of_times_however_long_the_history(repo, monkeypatch):
    """Saving felt slow: the page waits for a fresh state after each save, and each build ran git for every history
    entry's commit date (15 ms a run) and again for questions whose answers hadn't changed since the last build. Now a
    build runs git a fixed number of times whatever the number of entries, and the next one only for what the
    working tree holds."""
    from lae.web.state import build
    shas = []
    for i in range(12):
        repo.write(f"shop/step{i}.py", f"STEP = {i}\n")
        repo.git("add", "-A")
        repo.git("commit", "-qm", f"step {i}")
        shas.append(repo.git("rev-parse", "--short", "HEAD").strip())
    for i, sha in enumerate(shas):
        entry = new_log(repo, f"Step {i} was added", origin="history", outcome="done", type=["feature"])
        path = next((repo.root / ".lae/log").rglob(f"{entry}*.md"))
        path.write_text(path.read_text(encoding="utf-8").replace(
            "## Technical details\n", f"## Technical details\n- Commit: {sha}.\n"), encoding="utf-8")
    # Files written in the second git last wrote its index are ones git can't trust by their time, so every `git
    # status` rewrites the index; an owner's files are older than that. Dated a minute back, as they would be.
    import os
    import time
    for path in repo.root.rglob("*"):
        if path.is_file() and ".git" not in path.parts:
            os.utime(path, (time.time() - 60, time.time() - 60))
    repo.git("status")
    calls = []
    real = subprocess.run

    def counting(args, *a, **k):
        if args and args[0] == "git":
            calls.append(" ".join(args))
        return real(args, *a, **k)
    monkeypatch.setattr(subprocess, "run", counting)
    first = build(repo.store())
    cold = list(calls)
    calls.clear()
    second = build(repo.store())
    assert len(cold) <= 14, cold  # 12 entries: it was 35, one more for each entry
    assert len(calls) <= 2, calls  # only what the working tree holds: changed files, files not added yet
    dates = {e["title"]: e["at"] for e in first["log"] if e["title"].startswith("Step ")}
    assert len(dates) == 12 and dates == {e["title"]: e["at"] for e in second["log"] if e["title"].startswith("Step ")}
    from lae.ids import parse_time
    when = repo.git("show", "-s", "--format=%cI", shas[4]).strip()
    assert parse_time(dates["Step 4 was added"]) == parse_time(when)


def test_study_demo_is_served_sandboxed(server):
    repo, port, token = server
    folder = repo.root / ".lae/studies/how-it-works"
    folder.mkdir(parents=True)
    (folder / "demo.html").write_text("<p>demo</p>", encoding="utf-8")
    status, _body, headers = request(port, "GET", "/api/demo/how-it-works", headers=auth(port, token))
    assert status == 200 and "sandbox allow-scripts" in headers["Content-Security-Policy"]
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert request(port, "GET", "/api/demo/..%2F..%2Flae.yaml", headers=auth(port, token))[0] == 404


def test_a_step_picture_from_the_studys_figures_is_served_as_an_image_and_nothing_else(server):
    """`picture: image figures/screen.png` reached the page as nothing at all. Only a picture type in the study's
    `figures/` folder is served; a path that climbs out, another file type, or a link out of the folder is not."""
    from test_studies import PNG, SLUG, with_picture, with_budget, write_study
    repo, port, token = server
    with_budget(repo)
    path = write_study(repo, with_picture("image figures/screen.png"))
    figures = path.parent / "figures"
    figures.mkdir()
    (figures / "screen.png").write_bytes(PNG)
    (figures / "page.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", encoding="utf-8")
    (figures / "notes.html").write_text("<script>alert(1)</script>", encoding="utf-8")
    (repo.root / "outside.png").write_bytes(PNG)
    try:
        (figures / "linked.png").symlink_to(repo.root / "outside.png")
    except OSError:  # Windows without the right to make links
        pass
    step = study_page(repo)["steps"][1]
    assert step["image"] == f"/api/figure/{SLUG}/screen.png" and step["flowId"] is None
    status, body, headers = request(port, "GET", step["image"], headers=auth(port, token))
    assert status == 200 and body == PNG and headers["Content-Type"] == "image/png"
    assert headers["X-Content-Type-Options"] == "nosniff" and "default-src 'none'" in headers["Content-Security-Policy"]
    for bad in ("page.svg", "notes.html", "linked.png", "..%2Fstudy.md", "%2E%2E%2Fstudy.md", "missing.png"):
        assert request(port, "GET", f"/api/figure/{SLUG}/{bad}", headers=auth(port, token))[0] == 404, bad
    assert request(port, "GET", f"/api/figure/..%2F..%2Fproject.md/screen.png", headers=auth(port, token))[0] == 404
    assert request(port, "GET", step["image"])[0] != 200, "the token is needed, as for everything else"


def study_page(repo, slug="which-payment-provider-should-the-shop-use"):
    from lae.web.state import build
    return next(s for s in build(repo.store())["studies"] if s["slug"] == slug)


def post_act(port, token, **body):
    status, out, _ = request(port, "POST", "/api/act", body, auth(port, token, post=True))
    return status, json.loads(out)


def test_a_study_in_the_new_format_reaches_the_page_whole(repo):
    """The page read the older fields (`for_you`, `recommended: true`), so new-format option cells were empty and no
    option was recommended; `docs` evidence had no label, which crashed the Evidence tab."""
    from test_studies import TODAY, ready_study
    ready_study(repo)
    page = study_page(repo)
    shown = [o for o in page["options"] if not o["ruledOut"]]
    assert [o["id"] for o in shown] == ["O1", "O2", "O3"] and all(all(o["rows"].values()) for o in shown)
    assert [o["id"] for o in page["options"] if o["rec"]] == ["O1"] and shown[0]["rows"]["money"] == "About €9 a month at 40 orders."
    assert next(o for o in page["options"] if o["id"] == "O4")["ruledOut"].startswith("Fails C1")
    labels = {e["id"]: (e["label"], e["strength"], e["url"]) for e in page["evidence"]}
    assert labels == {"E1": (f"From the docs · opened {TODAY}", "docs", "https://stripe.com/en-de/pricing#pricing-details"),
                      "E2": ("Agent's reasoning", "reasoning", "")}
    sources = {c["id"]: c["source"] for c in page["criteria"]}
    assert sources["C1"] == {"kind": "req", "ref": "ORD-1", "text": "A customer can pick a cake"}
    assert sources["C2"] == {"kind": "brief", "text": "Must-haves and limits"} and sources["C3"] == {"kind": "agent"}
    assert page["undo"] == "Takes work" and page["researched"] == TODAY and page["adoptable"] == ["O1", "O2", "O3"]


def test_an_older_study_keeps_its_options_and_its_evidence_label(repo):
    """Studies written before the format had `for_you` and `cost`, and `kind: checked` evidence (studies.md §6)."""
    from test_studies import legacy
    legacy(repo, adopted=True)
    page = study_page(repo, "how-should-the-bakery-get-new-orders")
    assert page["legacy"] and page["options"][0]["rows"]["get"] == "Works on any phone." and page["options"][0]["rows"]["money"] == "None"
    assert page["options"][0]["rec"] and not page["options"][1]["rec"]
    ev = page["evidence"][0]
    assert (ev["label"], ev["url"], ev["source"]) == ("From the docs · date not recorded", "https://resend.com/docs", "Resend documentation")
    # The older `url:` reached the link as written, whatever its scheme.
    path = repo.root / ".lae/studies/how-should-the-bakery-get-new-orders/study.md"
    path.write_text(path.read_text(encoding="utf-8").replace("url: https://resend.com/docs", "url: javascript:alert(document.domain)"), encoding="utf-8")
    ev = study_page(repo, "how-should-the-bakery-get-new-orders")["evidence"][0]
    assert (ev["url"], ev["source"]) == ("", "Resend documentation")


@pytest.mark.parametrize("case", ["older-format", "answered-after-the-check"])
def test_what_holds_adoption_back_is_said_in_plain_words(repo, case):
    """The owner saw "it doesn't pass `lae study ready` now: … `size: light` …" and "runs `lae study ready …`"."""
    from test_studies import QUESTION, SLUG, legacy, parts, with_budget, write_study
    if case == "older-format":
        legacy(repo, adopted=False)
        slug = "how-should-the-bakery-get-new-orders"
    else:
        with_budget(repo)
        feature = repo.root / ".lae/features/order-a-cake/feature.md"
        feature.write_text(feature.read_text(encoding="utf-8").replace("## Open questions\n", "## Open questions\n"
                           "### ORD-Q1 · Do customers want to pay ahead?\n- for: owner\n- status: open\n"), encoding="utf-8")
        s = parts()
        s["meta"]["depends_on"] = ["ORD-Q1"]
        write_study(repo, s, question=QUESTION)
        repo.lae("study", "ready", SLUG)
        repo.lae("answer", "ORD-Q1", "Yes, most do.", "--by", "owner", *SESSION)
        slug = SLUG
    blockers = study_page(repo, slug)["blockers"]
    assert blockers and not any("`" in b or "lae " in b for b in blockers), blockers


def test_the_owner_adopts_any_option_as_the_page_showed_it(server):
    """Adopt names an option and carries the fingerprint of the study the page showed (studies.md §5)."""
    from test_studies import ready_study
    repo, port, token = server
    ready_study(repo)
    page = study_page(repo)
    status, out = post_act(port, token, action="study-adopt", id=page["id"], option="O3", fp="0" * 16)
    assert status == 409 and "changed since it was shown" in out["error"]
    assert post_act(port, token, action="study-adopt", id=page["id"], option="O3", fp=page["fp"])[0] == 200
    from lae.web.state import build
    state = build(repo.store())
    decision = next(d for d in state["decisions"] if d["study"] == page["id"])
    assert decision["title"] == "A card reader in the shop" and decision["reason"] == "study" and decision["reasonBy"] == "you"
    page = study_page(repo)
    assert page["status"] == "adopted" and page["decision"] == decision["id"]
    # The page told the owner they gave up the recommendation's trade-off, and the decision showed its signs as one
    # line with the list's dashes: the chosen option's own rows and signs belong there.
    chosen = next(o for o in page["options"] if o["id"] == "O3")
    assert page["adopted"] == "O3" and chosen["givesUp"] == "Orders still aren't paid ahead."
    assert chosen["revisit"] == decision["revisit"] == ["Customers ask to pay ahead.", "Card fees pass €40 a month."]
    # The decision is the chosen option: listed again under "Other options considered", it read as passed over.
    assert [o.split(" (")[0].split(":")[0] for o in decision["options"]] == ["Stripe", "Keep cash on pickup", "PayPal only"]


def test_a_study_that_depends_on_a_priority_says_which_answer_points_to_each_option(shop_study):
    """The page said "Depends on what matters more to you" and then gave no help choosing (gate review, finding 4)."""
    from test_studies import CHOOSE_IF
    page = study_page(shop_study)
    assert page["strength"] == "depends"
    assert {o["id"]: o["chooseIf"] for o in page["options"] if not o["ruledOut"]} == CHOOSE_IF


@pytest.fixture
def shop_study(repo):
    """A ready study that waits on the owner's priority."""
    from test_studies import ready, waiting_on_priority, with_budget, write_study
    with_budget(repo)
    write_study(repo, waiting_on_priority())
    ready(repo)
    return repo


def test_evidence_from_a_file_in_the_project_is_not_called_the_docs(repo):
    """"From the docs" labelled a file in the project (gate review, item 9)."""
    from test_studies import TODAY, parts, ready, write_study
    write_study(repo, parts("explain"), "explain")
    ready(repo)
    assert study_page(repo)["evidence"][0]["label"] == f"From the project's files · opened {TODAY}"


def test_setting_a_study_aside_sends_the_reason_and_asks_about_its_decision(server):
    """The app's Set aside sent no reason, so it was always refused; an adopted study also needs keep or withdraw."""
    from test_studies import ready_study
    repo, port, token = server
    ready_study(repo)
    page = study_page(repo)
    post_act(port, token, action="study-adopt", id=page["id"], fp=page["fp"])
    status, out = post_act(port, token, action="study-aside", id=page["id"], why="We take cash only for now")
    assert status == 409 and "Say whether it stays" in out["error"]
    assert post_act(port, token, action="study-aside", id=page["id"], why="We take cash only for now", decision="withdraw")[0] == 200
    from lae.web.state import build
    state = build(repo.store())
    decision = next(d for d in state["decisions"] if d["study"] == page["id"])
    assert decision["status"] == "withdrawn" and decision["withdrawn"]["why"] == "We take cash only for now" and decision["withdrawn"]["by"] == "you"
    page = study_page(repo)
    assert page["status"] == "aside" and page["aside"] == "We take cash only for now"
    assert page["decision"] == decision["id"] and page["adopted"] is None, "a withdrawn choice is no longer the owner's"
    assert any(p["request"] == "study-set-aside" for p in state["pending"])


def test_a_proposed_decision_is_the_agents_recommendation_waiting_for_the_owner(repo):
    """A proposed decision has no `decided_by` yet, and the app read that as "Agent decided"."""
    from lae.web.state import build
    repo.lae("new", "decision", "Keep the orders in SQLite", "--status", "proposed", "--why", "One file, no database bill.")
    d = next(x for x in build(repo.store())["decisions"] if x["title"] == "Keep the orders in SQLite")
    assert (d["by"], d["decided"], d["status"]) == ("proposed", "Your agent recommends this", "proposed")


def test_the_owner_accepts_a_recommended_decision_or_says_not_this_in_the_app(repo):
    """A proposed decision said "Waiting for your decision" with no way to decide in the app. Accept is the owner's yes,
    through the same core as `lae decision accept`, refused if the recommendation changed since the page loaded; Not
    this tells the agent why, and the decision stays proposed until the agent answers."""
    from lae.paths import LaeError
    from lae.web.state import build

    def dec(title):
        return next(x for x in build(repo.store())["decisions"] if x["title"] == title)
    repo.lae("new", "decision", "Keep the orders in SQLite", "--status", "proposed", "--why", "One file, no database bill.")
    repo.lae("new", "decision", "Close orders at 6 pm", "--status", "proposed", "--why", "The bakers plan the night before.")
    shown = dec("Keep the orders in SQLite")
    path = repo.store().find_doc(shown["id"]).path
    path.write_text(path.read_text(encoding="utf-8").replace("One file, no database bill.", "One file, and no bill."), encoding="utf-8")
    with pytest.raises(LaeError, match="changed since you opened it"):
        act(repo, action="decision-accept", id=shown["id"], rev=shown["rev"])
    assert dec("Keep the orders in SQLite")["status"] == "proposed"
    assert act(repo, action="decision-accept", id=shown["id"], rev=dec("Keep the orders in SQLite")["rev"]) == "Accepted · waiting for agent"
    accepted = dec("Keep the orders in SQLite")
    assert (accepted["status"], accepted["decided"]) == ("accepted", "You decided")
    assert any(d.meta.get("request") == "decision-accepted" and d.meta.get("ref") == shown["id"] for d in repo.store().inbox)
    other = dec("Close orders at 6 pm")
    with pytest.raises(LaeError, match="Say why not"):
        act(repo, action="decision-not-this", id=other["id"], why=" ")
    act(repo, action="decision-not-this", id=other["id"], why="Regulars order late in the evening")
    other = dec("Close orders at 6 pm")
    assert other["status"] == "proposed" and other["notThis"] == ["Regulars order late in the evening"]


def test_an_explain_study_is_marked_as_read_in_the_app(server):
    from test_studies import parts, write_study
    repo, port, token = server
    write_study(repo, parts("explain"), "explain", question="How do order emails go out?")
    repo.lae("study", "ready", "how-do-order-emails-go-out")
    page = study_page(repo, "how-do-order-emails-go-out")
    assert page["explain"] and page["status"] == "ready"
    assert post_act(port, token, action="study-read", id=page["id"])[0] == 200
    page = study_page(repo, "how-do-order-emails-go-out")
    assert page["status"] == "read" and page["readAt"]


BROWSER_TESTS = Path(__file__).parent / "browser"


def busy_map(root):
    """Five more top-level parts, two handing work to three that order through Ordering online, so the whole-system
    graph draws more than 8 lines: drawn on a large screen, in focus mode at 1440 px. Few enough use Ordering online that it
    stays in the graph rather than the shared row. The map's layers come off, so its whole system is the graph a map
    without layers draws (a layered one is drawn in lanes, which the map tests cover)."""
    import re
    import sys
    parts = root / ".lae/map/parts"
    for page in parts.glob("*.md"):
        page.write_text(re.sub(r"(?m)^layer: \w+\n", "", page.read_text(encoding="utf-8")), encoding="utf-8")
    uses = {1: [(3, "hands work to"), (4, "hands work to"), (5, "hands work to")], 2: [(3, "hands work to"), (4, "hands work to"), (5, "hands work to")]}
    for i in range(1, 6):
        subprocess.run([sys.executable, "-m", "lae", "new", "part", f"Extra part {i}"], cwd=root, capture_output=True, check=True)
    for i in range(1, 6):
        page = parts / f"extra-part-{i}.md"
        lines = [f"- {{id: extra-part-{j}, label: {label}}}\n" for j, label in uses.get(i, [])] or ["- {id: ordering-online, label: orders through}\n"]
        if i == 3:
            lines.append("- {id: pages, label: links from}\n")
        page.write_text(page.read_text(encoding="utf-8").replace("depends_on: []", "depends_on:\n" + "".join(lines)), encoding="utf-8")


def more_to_do(root):
    """An owner question that holds nothing up (so the Needs page and a by-urgency order would differ), a system
    plan waiting for approval, for the browser's plan steps, and two decisions the agent recommends: one the owner
    accepts, one they say "Not this" to."""
    import sys
    for title, why, summary in (("Send order emails from the shop's own mailbox", "Lena wants customers' replies in her inbox.",
                                 "Order emails come from the bakery's own address."),
                                ("Close online orders at 6 pm the day before", "The bakers plan the night before.",
                                 "Orders for tomorrow stop at 6 pm today.")):
        subprocess.run([sys.executable, "-m", "lae", "new", "decision", title, "--status", "proposed", "--why", why, "--summary", summary],
                       cwd=root, capture_output=True, check=True)
    feature = root / ".lae/features/pickup-reminders/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## Open questions\n", "## Open questions\n### REM-Q1 · Remind by text or by email?\n"
                       "- for: owner\n- status: open\n- options:\n    - Email | Free. | recommended\n    - Text message | A few cents each.\n"), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "lae", "new", "plan", "Back up the orders every night", "--key", "BU", "--scope", "project"],
                   cwd=root, capture_output=True, check=True)
    plan = root / ".lae/plans/back-up-the-orders-every-night/plan.md"
    text = plan.read_text(encoding="utf-8")
    for old, new in (("## In short\n", "## In short\nA copy of the orders is saved somewhere else each night.\n"),
                     ("## Cost\n", "## Cost\nAbout €1 a month plus 0.5 % of storage.\n"), ("## Steps\n", "## Steps\n### BU-S1 · Nightly copy\n- size: small\n")):
        text = text.replace(old, new, 1)
    plan.write_text(text, encoding="utf-8")


def more_studies(root):
    """Two more choices, from the sample's ready study: one to adopt as recommended (the sample's own is adopted with
    another option), and one that waits for a price list and recommends nothing yet."""
    import re
    import sys
    from sample_project import set_meta
    sample = (root / ".lae/studies/how-should-the-bakery-get-new-orders/study.md").read_text(encoding="utf-8")
    for question, waiting in (("Where should Lena see new orders?", None),
                              ("Which tablet should the shop buy?", "the price list from the tablet supplier, which arrives on Friday")):
        out = subprocess.run([sys.executable, "-m", "lae", "new", "study", question, "--size", "standard", "--feature", "ORD", "--json"],
                             cwd=root, capture_output=True, text=True, check=True, encoding="utf-8")
        path = Path(json.loads(out.stdout)["path"])
        fresh = path.read_text(encoding="utf-8")
        text = sample
        for key in ("id", "title"):
            text = re.sub(rf"^{key}: .*$", re.search(rf"^{key}: .*$", fresh, re.M).group(0).replace("\\", "\\\\"), text, count=1, flags=re.M)
        if waiting:  # nothing recommended yet, so the email option carries its own sign
            text = text.replace("- recommended: yes\n", "- revisit_if: An order email goes unread for a day.\n")
        path.write_text(text, encoding="utf-8")
        shutil.copytree(root / ".lae/studies/how-should-the-bakery-get-new-orders/figures", path.parent / "figures")
        if waiting:
            set_meta(path, waiting=waiting, **dict.fromkeys(("short", "strength", "confidence", "confidence_why", "give_up", "undo",
                                                             "undo_how", "revisit_if", "decided_by_criterion", "against")))
        subprocess.run([sys.executable, "-m", "lae", "study", "ready", path.parent.name], cwd=root, capture_output=True, check=True)


def pages_extras(root):
    """For the reworked pages: a client note nothing came from yet, a decision whose summary has inline code, a flow
    with inline code, a file path aside, a long step, a loop and a branch, and a study that depends on the owner's
    priority, each option saying which answer points to it."""
    import re
    import sys
    from sample_project import edit, set_meta
    lae = lambda *args: subprocess.run([sys.executable, "-m", "lae", *args], cwd=root, capture_output=True, text=True, check=True, encoding="utf-8").stdout
    src = json.loads(lae("new", "source", "Lena’s email about birthday cakes", "--type", "email",
                         "--summary", "Lena asks whether customers can have a name written on the cake.", "--json"))["id"]
    edit(next((root / ".lae/sources").rglob(f"{src}*.md")), "## What was said\n", "## What was said\n- \"Can people ask for a name on the cake?\" (Lena)\n")
    lae("new", "decision", "Keep the orders in one file", "--summary", "Orders are kept in `orders.db`, one file next to the code.",
        "--why", "One file is easy to back up.")
    # A reason that opens with where it came from, and the libraries kept under Technical details, no other option.
    lae("new", "decision", "Keep the orders in a hosted database", "--summary", "Orders move to a database the host runs.",
        "--why", "`docs/history.md`: the shop outgrew a file on one computer.")
    hosted = next(p for p in (root / ".lae/decisions").glob("DEC-*.md") if "Keep the orders in a hosted database" in p.read_text(encoding="utf-8"))
    edit(hosted, "## Technical details\n", "## Technical details\n- Cakebase 4 through the `crumbly` driver.\n- Its address is in `shop/settings.py`.\n")
    lae("new", "flow", "Lena changes a cake’s price")
    flow = next((root / ".lae/map/flows").glob("lena-changes-a-cake*.md"))
    set_meta(flow, parts=["order-pages", "order-server", "email-sender"], summary="How a new price reaches the order page and the bakery.")
    edit(flow, "## Steps\n", "## Steps\n1. [order-pages] Lena types the new price into the `Price` box on the cake's page and presses Save, which "
         "sends the price, the cake and the day it starts from to the order server, so nobody pays the old price by mistake after that day.\n"
         "2. [order-server] Checks the price with `parse_price` (shop/orders.py).\n   - if the price is empty → back to 1\n"
         "   - if the price is less than half the old one → [order-pages] Asks Lena to confirm the new price.\n"
         "3. [order-server] Saves the new price.\n4. [email-sender] Emails Lena a copy of the new price list.\n")
    sample = (root / ".lae/studies/how-should-the-bakery-get-new-orders/study.md").read_text(encoding="utf-8")
    path = Path(json.loads(lae("new", "study", "How should Lena hear about orders on her day off?", "--size", "standard", "--feature", "ORD", "--json"))["path"])
    fresh = path.read_text(encoding="utf-8")
    for key in ("id", "title"):
        sample = re.sub(rf"^{key}: .*$", re.search(rf"^{key}: .*$", fresh, re.M).group(0).replace("\\", "\\\\"), sample, count=1, flags=re.M)
    for oid, answer in (("O1", "Lena wants to hear about every order at once."), ("O2", "Lena would rather keep her day off free."),
                        ("O3", "Lena only looks at orders in the shop.")):
        sample = re.sub(rf"(### {oid} · [^\n]*\n)", rf"\1- choose_if: {answer}\n", sample)
    path.write_text(sample, encoding="utf-8")
    shutil.copytree(root / ".lae/studies/how-should-the-bakery-get-new-orders/figures", path.parent / "figures")
    set_meta(path, strength="depends", turns_on="whether Lena wants to hear about orders on her day off")
    lae("study", "ready", path.parent.name)
    # One reply of the owner's that settled two things: the agent records both, in the same words.
    from datetime import timedelta
    from sample_project import SESSION
    for text in ("Pickup slots are half an hour", "Orders close at 6 pm the day before"):
        lae("pref", "add", text, "--by", "owner", "--via", "chat", "--session", SESSION, "--quote", "Yes to both: half-hour slots, and orders close at 6 pm.")
    # A cost written as a list.
    edit(root / ".lae/plans/back-up-the-orders-every-night/plan.md", "## Cost\nAbout €1 a month plus 0.5 % of storage.\n",
         "## Cost\n- Money: about €1 a month.\n- Time: an hour of agent work.\n")
    # The playbook in force, and the project adopted after a first version built without LAE.
    proposal = next((root / ".lae/playbook/proposals").glob("PB-*.md")).name[:14]
    lae("playbook", "approve", proposal, "--by", "owner", "--via", "chat", "--session", SESSION, "--quote", "Yes, use those rules.")
    lae("playbook", "apply", proposal)
    lae("survey")
    lae("adopt", "plan", "standard")
    learned = json.loads(lae("new", "log", "LAE learned this project", "--json"))
    set_meta(Path(learned["path"]), outcome="no-code-change", type=["research"])
    lae("checkpoint", learned["id"], "--adopt")
    from lae.ids import parse_time
    import yaml
    joined = parse_time(str(yaml.safe_load((root / ".lae/adoption.md").read_text(encoding="utf-8").split("---\n")[1])["joined"]))
    history = json.loads(lae("new", "log", "Built the first version of the order site", "--json"))
    # Written up after LAE joined, as an adoption does: its date is later, though the work came first.
    set_meta(Path(history["path"]), outcome="done", origin="history", type=["feature"], started=(joined + timedelta(minutes=2)).isoformat())


@pytest.mark.browser
def test_the_reworked_pages_work_in_a_real_browser(sample_app):
    """History, client notes inside Features, a flow as a numbered list, and the gate review's page findings."""
    root, url = sample_app
    pages_extras(root)
    needs_to_run(root)
    long_not_checked(root)
    pages = subprocess.run(["node", str(BROWSER_TESTS / "app_pages.mjs"), url], capture_output=True, text=True, timeout=300, encoding="utf-8")
    if "SKIP" in pages.stdout:
        pytest.skip("Chrome isn't installed")
    assert pages.returncode == 0, pages.stdout + pages.stderr


@pytest.fixture
def sample_app(tmp_path, monkeypatch):
    """A fresh sample project served by `lae open`: (root, url). Each browser test gets its own, so the two run in
    parallel and neither depends on what the other's clicks changed."""
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    import sys
    from sample_project import build
    monkeypatch.setenv("LAE_HOME", str(tmp_path / "home"))
    root = build(tmp_path / "corner")
    more_to_do(root)
    more_studies(root)
    out = subprocess.run([sys.executable, "-m", "lae", "open", "--no-browser"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    url = out.stdout.split()[-1]
    try:
        yield root, url
    finally:
        subprocess.run([sys.executable, "-m", "lae", "open", "--stop"], cwd=root, capture_output=True)


@pytest.mark.browser
def test_every_page_renders_in_a_real_browser_at_desktop_and_phone_width(sample_app, tmp_path):
    """Every route renders without script errors, leaked placeholders or sideways scrolling, at 1440, 720 and 390 px."""
    root, url = sample_app
    study = "how-should-the-bakery-get-new-orders"
    source = next((root / ".lae/sources").rglob("SRC-*.md")).name[:15]
    log = next((root / ".lae/log").rglob("LOG-*.md")).name[:15]
    f = "#/features/order-a-cake"
    routes = ["#/home", "#/guide", "#/needs", "#/features", "#/features/all", "#/features/new", f, f + "/questions",
          f + "/plan", f + "/activity", f + "/versions", f + "/req/ORD-1", f + "/client", "#/plans", "#/plans/ORD", "#/notes",
          f"#/notes/{source}", "#/history", "#/history/work", "#/history/incidents", "#/history/decisions", "#/activity", f"#/activity/{log}", "#/decisions",
          "#/decisions/review", "#/decisions/preferences",
          "#/map/root", "#/map/ordering-online", "#/map/order-pages", "#/map/files", "#/map/files/order-list", "#/map/flows", "#/map/flows/someone-orders-a-cake", "#/map/flows/someone-orders-a-cake/2", "#/map/flows/the-bakery-packs-the-morning-orders", "#/map/flows/the-bakery-cancels-an-order", "#/map/flows/the-bakery-moves-a-pickup-day",
          "#/workflows", "#/workflows/put-it-live", "#/workflows/add-a-cake", "#/workflows/add-a-cake/activity",
          "#/workflows/add-a-cake/versions", "#/workflows/add-a-cake/versions/1", "#/workflows/weekly-order-summary",
          "#/workflows/the-bakery-packs-the-morning-orders",
          "#/report", "#/settings", "#/studies",
          f"#/studies/{study}", f"#/studies/{study}/try", f"#/studies/{study}/evidence", "#/studies/should-the-bakery-take-card-payments",
          "#/studies/how-does-an-order-get-saved", "#/studies/which-service-should-send-the-order-emails",
          "#/studies/which-tablet-should-the-shop-buy", "#/problem", "#/guide/playbook", "#/search/order"]
    (tmp_path / "routes.json").write_text(json.dumps(routes), encoding="utf-8")
    # Also at phone width (the Studies list once scrolled sideways there, and only there), and at 720: a 1440 window
    # at 200 % browser zoom, which the page must reflow to without losing anything.
    for width in ("1440", "720", "390"):
        smoke = subprocess.run(["node", str(BROWSER_TESTS / "app_smoke.mjs"), url, str(tmp_path / "routes.json"), "", width],
                               capture_output=True, text=True, timeout=300, encoding="utf-8")
        if "SKIP" in smoke.stdout:
            pytest.skip("Chrome isn't installed")
        assert smoke.returncode == 0, smoke.stdout + smoke.stderr


@pytest.mark.browser
def test_the_map_and_workflow_views_work_in_a_real_browser(sample_app):
    """The map's levels, files and Files tab work by mouse, keyboard and at phone width on the sample; and the
    Workflows section's views work. (A large map and a phone project are their own test, below, so each CI job stays
    well inside its time.)"""
    import sys
    root, url = sample_app
    map_run = subprocess.run(["node", str(BROWSER_TESTS / "app_map.mjs"), url], capture_output=True, text=True, timeout=300, encoding="utf-8")
    if "SKIP" in map_run.stdout:
        pytest.skip("Chrome isn't installed")
    assert map_run.returncode == 0, map_run.stdout + map_run.stderr
    flows = subprocess.run(["node", str(BROWSER_TESTS / "app_workflows.mjs"), url, str(root), sys.executable],
                           capture_output=True, text=True, timeout=300, encoding="utf-8")
    assert flows.returncode == 0, flows.stdout + flows.stderr


@pytest.mark.browser
def test_a_large_map_works_in_a_real_browser(tmp_path, monkeypatch):
    """A large map's levels stay readable (79 parts, about 320 connections), its Files tab works, and a fresh project's
    first map works on a phone."""
    import sys
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    monkeypatch.setenv("LAE_HOME", str(tmp_path / "home"))
    from phone_map import build as phone_map
    from synthetic_map import build as large_map
    maps = [large_map(tmp_path / "large"), phone_map(tmp_path / "phone")]
    links = [subprocess.run([sys.executable, "-m", "lae", "open", "--no-browser"], cwd=m, capture_output=True, text=True, encoding="utf-8").stdout.split()[-1]
             for m in maps]
    try:
        map_run = subprocess.run(["node", str(BROWSER_TESTS / "app_map.mjs"), "-", *links], capture_output=True, text=True,
                                 timeout=300, encoding="utf-8")
    finally:
        for m in maps:
            subprocess.run([sys.executable, "-m", "lae", "open", "--stop"], cwd=m, capture_output=True)
    if "SKIP" in map_run.stdout:
        pytest.skip("Chrome isn't installed")
    assert map_run.returncode == 0, map_run.stdout + map_run.stderr


@pytest.mark.browser
def test_every_owner_action_works_in_a_real_browser(sample_app):
    """The owner's actions end to end through clicks and forms."""
    root, url = sample_app
    actions = subprocess.run(["node", str(BROWSER_TESTS / "app_actions.mjs"), url, str(root)], capture_output=True, text=True, timeout=300, encoding="utf-8")
    if "SKIP" in actions.stdout:
        pytest.skip("Chrome isn't installed")
    assert actions.returncode == 0, actions.stdout + actions.stderr


def needs_to_run(root):
    """The brief's What it needs to run, as an agent writes it: bold labels, a list with a nested list, settings by
    name with and without backticks."""
    from sample_project import edit
    brief = root / ".lae/project.md"
    # A new project's brief has the heading already, empty.
    brief.write_text(brief.read_text(encoding="utf-8").replace("## What it needs to run\n\n", ""), encoding="utf-8")
    edit(brief, "## How to run it\n", "## What it needs to run\n"
         "- **Runtime:** Python 3.12, with the libraries in `requirements.txt` (Flask and SQLAlchemy).\n"
         "- **Settings**, in a `.env` file on this computer and on the server, never in git:\n"
         "  - RESEND_API_KEY: lets the order server send emails through Resend.\n"
         "  - `SHOP_SECRET_KEY`: signs the order pages' sessions.\n"
         "- **Outside services:** Resend for emails.\n"
         # A label whose sentence is all in brackets, then a list: it once showed a bare ":".
         "- **Test settings** (all in a `.env.test` file next to the code, never in git):\n"
         "  - `TEST_DATABASE_URL`: the throwaway database the tests use.\n"
         "- **Where it runs:** a small rented server; a release copies the code there and restarts it.\n\n## How to run it\n"
         # A block of commands as agents write them: one runs over three lines with "\", with long flags.
         "Run the database tests (this computer, with Docker):\n\n```sh\ndocker run --detach --rm --name corner-bakery-test-database \\\n"
         "  --publish 127.0.0.1:55432:5432 --env POSTGRES_PASSWORD=throwaway-password-for-tests \\\n"
         "  postgres:16-alpine --max-connections=200\npython -m pytest tests/integration --verbose --maxfail=1\n```\n\n")
    # A command the owner's customers type, written without backticks.
    edit(brief, "## Words we use\n", "## Words we use\n- **Order command**: customers type /order to start an order.\n")
    # An account whose key is named as code.
    edit(root / ".lae/project.md", "| Domain |", "| Email sending | order emails | Lena's account (`RESEND_API_KEY`) | Free | |\n| Domain |")


LONG_NOT_CHECKED = ("Not checked: the order page was not opened on a phone and nobody placed a real order; the emails "
                    "were not sent, so a change to their wording would go unnoticed until a customer orders. Lena has "
                    "not seen the new layout yet.")


def long_not_checked(root):
    """A piece of work whose note on what wasn't checked runs to several lines, as an agent writes it."""
    log = next((root / ".lae/log").rglob("*order-page.md"))
    text = log.read_text(encoding="utf-8")
    text = text.replace("## How it was checked\n", f"## How it was checked\n{LONG_NOT_CHECKED}\n", 1)
    log.write_text(text, encoding="utf-8")
    # The agent's own summary names the tools it ran and the code's functions, as agents do.
    import yaml
    from sample_project import set_meta
    summary = yaml.safe_load(text.split("---\n")[1])["summary"]
    set_meta(log, summary=summary + " `lae check` reports nothing, and `save_order` keeps each order.")


def lint(url):
    out = subprocess.run(["node", str(BROWSER_TESTS / "app_lint.mjs"), url], capture_output=True, text=True, timeout=600, encoding="utf-8")
    if "SKIP" in out.stdout:
        pytest.skip("Chrome isn't installed")
    return out


@pytest.mark.browser
def test_every_route_of_the_sample_meets_the_detail_standard(sample_app):
    """DESIGN.md's detail standard on every route the app links to, at 1440 and 390 px, light and dark: rendered
    record text, contrast, one control height per row, centred icons, no browser chrome, focus only for keyboards,
    breathing room, no silent truncation."""
    root, url = sample_app
    pages_extras(root)
    long_not_checked(root)
    needs_to_run(root)
    out = lint(url)
    assert out.returncode == 0, out.stdout[-20000:] + out.stderr


@pytest.mark.browser
def test_every_route_of_a_large_map_meets_the_detail_standard(tmp_path, monkeypatch):
    """The same on a large real-shaped map (79 parts), whose long names and many rows a sample can't show."""
    import sys
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    from synthetic_map import build
    monkeypatch.setenv("LAE_HOME", str(tmp_path / "home"))
    root = build(tmp_path / "large")
    url = subprocess.run([sys.executable, "-m", "lae", "open", "--no-browser"], cwd=root, capture_output=True, text=True, encoding="utf-8").stdout.split()[-1]
    try:
        out = lint(url)
    finally:
        subprocess.run([sys.executable, "-m", "lae", "open", "--stop"], cwd=root, capture_output=True)
    assert out.returncode == 0, out.stdout[-20000:] + out.stderr


@pytest.mark.browser
def test_real_mouse_input_on_the_map_and_a_flow_works_in_a_real_browser(sample_app):
    """Real mouse input on the map and a flow, on its own sample project so it runs beside the owner's actions. On a
    busy map (more than 8 lines), selecting a part once redrew the map, which left dragging, zoom and Fit moving a
    detached copy."""
    root, url = sample_app
    busy_map(root)
    moves = subprocess.run(["node", str(BROWSER_TESTS / "app_interact.mjs"), url], capture_output=True, text=True, timeout=300, encoding="utf-8")
    assert moves.returncode == 0, moves.stdout + moves.stderr


def test_the_page_only_runs_its_own_script(server):
    """Record text that reached the page as markup can't run: scripts need this load's nonce."""
    repo, port, token = server
    status, body, headers = request(port, "GET", "/", headers=auth(port, token))
    csp = headers["Content-Security-Policy"]
    nonce = csp.split("'nonce-")[1].split("'")[0]
    assert "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    # Every script the page loads (its own, one per area, and the map's layout scripts) runs with the same nonce, and
    # only for the signed-in owner; so does its stylesheet. A script file the page doesn't load would be dead code.
    import re
    from importlib import resources
    scripts = re.findall(rb'<script nonce="' + nonce.encode() + rb'" src="([^"]+)">', body)
    own = {f"static/app/{f.name}" for f in (resources.files("lae") / "web" / "static" / "app").iterdir() if f.name.endswith(".js")}
    assert {"static/vendor/dagre.min.js", "static/maplayout.js", "static/app/core.js"} <= {s.decode() for s in scripts}
    assert own == {s.decode() for s in scripts if s.startswith(b"static/app/")}
    assert body.count(b"<script") == len(scripts), "no script without the nonce and a file"
    assert b'<link rel="stylesheet" href="static/app.css">' in body
    for path, kind in [(s.decode(), "text/javascript") for s in scripts] + [("static/app.css", "text/css")]:
        status, script, headers = request(port, "GET", "/" + path, headers=auth(port, token))
        assert status == 200 and headers["Content-Type"].startswith(kind) and script, path
        assert request(port, "GET", "/" + path)[0] == 401
    assert request(port, "GET", "/static/app/nothing.js", headers=auth(port, token))[0] == 404


def test_ids_that_could_carry_markup_never_reach_the_page(server):
    repo, port, token = server
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## Open questions\n", "## Open questions\n### ORD-Q1 · Which day?\n"
                                                   "- for: owner\n- status: open\n- affects: ORD-1, <img/src=x/onerror=alert(1)>\n"), encoding="utf-8")
    body = request(port, "GET", "/api/state", headers=auth(port, token))[1].decode()
    assert "onerror" not in body and "invalid-id" in body


def test_the_maps_file_list_keeps_to_one_budget_with_every_described_file(repo, monkeypatch):
    """Each part kept at least 20 rows of its own, so a map of 3,142 files listed 3,001 against a budget of 3,000. The
    budget is shared by the whole map, the files the Key files describe first; a small part still lists all of its."""
    import yaml
    import lae.web.state as state
    monkeypatch.setattr(state, "FILES_SHOWN", 30)
    files = {"cakes": [f"cakes/c{i:02}.py" for i in range(20)], "orders": [f"orders/o{i:02}.py" for i in range(15)],
             "stock": [f"stock/s{i}.py" for i in range(5)]}
    for path in sum(files.values(), []):
        repo.write(path, "# code\n")
    repo.git("add", "-A")
    repo.git("commit", "-qm", "Shop code")
    for pid in files:
        repo.lae("new", "part", pid.title())
        path = repo.root / ".lae/map/parts" / f"{pid}.md"
        _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
        body = body.replace("## Key files\n", "## Key files\n- cakes/c19.py — the cake list\n") if pid == "cakes" else body
        path.write_text("---\n" + yaml.safe_dump({**yaml.safe_load(front), "paths": [f"{pid}/**"]}, sort_keys=False)
                        + "---\n" + body, encoding="utf-8")
    comps = state.build(repo.store())["comps"]
    shown = {pid: comps[pid]["files"] for pid in files}
    assert sum(len(v) for v in shown.values()) <= 30
    assert "cakes/c19.py" in shown["cakes"] and shown["stock"] == files["stock"]
    assert [comps[pid]["fileCount"] for pid in files] == [20, 15, 5]


def test_a_feature_belongs_to_the_parts_that_implement_it_not_every_part_a_log_entry_names(repo):
    """The adoption baseline named two parts and all eight features, so the area "Running the shop" claimed every
    feature, and each requirement's Linked row showed it. A part's features now come from what names it (a feature's
    or requirement's parts) and from the files a requirement's paths name, under their most specific owner; an area
    has the features of the parts inside it."""
    import yaml
    from lae.web.state import build
    from conftest import new_log, set_log, write_code
    write_code(repo)
    repo.write("shop/app.py", "def start():\n    pass\n")
    repo.git("add", "-A")
    repo.git("commit", "-qm", "Shop code")
    for pid, parent, paths in (("running", None, []), ("startup", "running", ["shop/app.py", "shop/__init__.py"]),
                               ("ordering", None, []), ("order-server", "ordering", ["shop/orders.py"]),
                               ("tests", None, ["tests_shop/**"])):
        meta = {"kind": "part", "id": pid, "title": pid.title(), "parent": parent, "role": "internal", "summary": "x.",
                "paths": paths, "depends_on": [], "reviewed": {}}
        repo.write(f".lae/map/parts/{pid}.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## What it does\n")
    block = repo.root / ".lae/features/order-a-cake/feature.md"
    block.write_text(block.read_text(encoding="utf-8").replace(
        "### ORD-2 · The bakery gets an email\n", "### ORD-2 · The bakery gets an email\n- paths: shop/orders.py\n"), encoding="utf-8")
    log = new_log(repo, "LAE learned this project")
    set_log(repo, log, parts=["startup", "order-server"], features=["order-a-cake"])
    state = build(repo.store())
    comps = state["comps"]
    assert "order-a-cake" not in comps["startup"]["features"] and "order-a-cake" not in comps["running"]["features"]
    assert "order-a-cake" in comps["order-server"]["features"] and "order-a-cake" in comps["ordering"]["features"]
    req = next(r for f in state["features"] for r in f["reqs"] if r["id"] == "ORD-2")
    assert req["inParts"] == ["order-server"]


def test_the_guide_counts_say_what_they_count(repo):
    """The guide said "Unsaved work · none" while LAE's own records had 34 unsaved changes, and "all 828 files are
    on the map" while git tracked 835 outside .lae/: it now counts unsaved records apart and the files that belong to
    no part by design (the README, settings, the licence)."""
    from lae.web.state import build
    from conftest import write_code
    write_code(repo)
    repo.git("add", "-A")
    repo.git("commit", "-qm", "Shop code")
    repo.write(".lae/notes-draft.md", "a record being written\n")
    cov = build(repo.store())["coverage"]
    assert cov["unsaved"] == 0 and cov["unsavedRecords"] == 1
    # README.md, .gitignore, and AGENTS.md and .gitattributes from `lae init`: files about the project, on no part.
    assert cov["filesTracked"] - cov["files"] == cov["filesOffMap"] == 4


def test_decision_date_preserves_timezone_and_leaves_undated_records_undated():
    from lae.web.state import decision_when

    assert decision_when("2026-12-17T00:15:00+02:00") == "2026-12-17T00:15:00+02:00"
    assert decision_when("2026-12-16T22:15:30Z") == "2026-12-16T22:15:30+00:00"
    assert decision_when("2026-12-01") == "2026-12-01"
    assert decision_when(None) is None
    assert decision_when("2026-02-30") is None
    assert decision_when("not recorded") is None


def test_a_decision_keeps_technical_detail_apart_and_its_reasons_source_said_once(repo):
    """Library names went under "Options we considered", which isn't another option, and reasons began with a file
    name written three ways ("`docs/history.md`: …"). A decision has a Technical details section, and a reason's
    leading source becomes "From your docs (docs/history.md)"."""
    from lae.web.state import build
    repo.lae("new", "decision", "Keep the orders in a hosted database", "--found", "--why",
             "`docs/history.md`: the shop outgrew a file on one computer.")
    path = next((repo.root / ".lae/decisions").glob("DEC-*.md"))
    assert "## Technical details" in path.read_text(encoding="utf-8")
    text = path.read_text(encoding="utf-8").replace("## Technical details\n", "## Technical details\nCakebase 4 through the crumbly driver.\n")
    path.write_text(text, encoding="utf-8")
    d = next(x for x in build(repo.store())["decisions"] if x["title"] == "Keep the orders in a hosted database")
    assert d["technical"] == "Cakebase 4 through the crumbly driver."
    assert d["why"] == "The shop outgrew a file on one computer." and d["whyFrom"] == "From your docs (docs/history.md)"


def test_each_file_is_listed_once_under_its_most_specific_part_with_the_maps_labels_and_roles(repo):
    """The map's Files tab and a part's files level list each file once: under the deepest part whose paths match it,
    not also under the area around it. Connections keep their labels and key files what they're responsible for."""
    import yaml
    from lae.web.state import build
    from conftest import write_code
    write_code(repo)
    repo.write("shop/templates/order.html", "<form></form>\n")
    repo.git("add", "shop", "tests_shop")
    repo.git("commit", "-qm", "Shop code")
    for title, extra in (("Shop", ["--summary", "Everything customers use."]), ("Order code", ["--parent", "shop"]),
                         ("Pages", ["--parent", "shop"]), ("Mailer", ["--role", "service"])):
        repo.lae("new", "part", title, *extra)
    meta = {"shop": {"paths": ["shop/**"]},
            "order-code": {"paths": ["shop/orders.py"], "depends_on": [{"id": "mailer", "label": "sends emails through"}]},
            "pages": {"paths": ["shop/templates/**"], "depends_on": ["order-code"]}}
    for pid, fields in meta.items():
        path = repo.root / ".lae/map/parts" / f"{pid}.md"
        _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
        data = {**yaml.safe_load(front), **fields}
        if pid == "order-code":
            body = body.replace("## Key files\n", "## Key files\n- `shop/orders.py` — checks the pickup day and builds the summary\n")
            body = body.replace("## How it works\n", "## How it works\nIt checks the day first.\n") + "\n## Design notes\nKept small on purpose.\n"
            body = body.replace("## What people can do here\n", "## What people can do here\n- `/orders today` — lists the day's orders\n")
            body = body.replace("## What it does\n", "## What it does\nChecks the pickup day. Builds the order summary.\n", 1)
        path.write_text("---\n" + yaml.safe_dump(data, sort_keys=False) + "---\n" + body, encoding="utf-8")
    state = build(repo.store())
    comps = state["comps"]
    assert {pid: comps[pid]["files"] for pid in ("shop", "order-code", "pages", "mailer")} == {
        "shop": ["shop/__init__.py"], "order-code": ["shop/orders.py"], "pages": ["shop/templates/order.html"], "mailer": []}
    assert comps["order-code"]["deps"] == [["mailer", "sends emails through"]] and comps["pages"]["deps"] == [["order-code", None]]
    assert comps["order-code"]["keyFiles"] == [["shop/orders.py", "checks the pickup day and builds the summary"]]
    # The page's own words for the details panel: How it works, and any other section under its own heading.
    assert comps["order-code"]["details"] == "It checks the day first." and comps["order-code"]["more"] == [["Design notes", "Kept small on purpose."]]
    assert comps["order-code"]["canDo"] == "- `/orders today` — lists the day's orders" and comps["pages"]["canDo"] is None
    assert comps["order-code"]["does"] == "Checks the pickup day. Builds the order summary." and comps["pages"]["does"] is None
    assert comps["pages"]["more"] == []
    assert comps["pages"]["kind"] == "Inside Shop" and "scopes" not in state
    assert "tests_shop/test_orders.py" in state["mapFiles"]["unmapped"]


def test_files_a_folder_line_covers_and_files_that_need_no_line_are_told_apart_from_undescribed_ones(repo):
    """The Files tab and a part's files say "Not described yet" only for the code files `lae map files` calls
    undescribed: a folder line covers a folder of 3 or more code files of one kind (in folders below it too), a folder
    line over less covers nothing, and a package file that only re-exports and files that aren't code need no line."""
    import json
    import yaml
    from lae.web.state import build
    repo.write("shop/__init__.py", "from shop.orders import summary\n\n__all__ = ['summary']\n")
    repo.write("shop/orders.py", "def summary(cake):\n    return cake\n")
    repo.write("shop/pricing.py", "PRICE = 3\n")
    repo.write("shop/logo.png", "not really a picture\n")
    for page in ("order.html", "summary.html", "mail/confirm.html"):
        repo.write(f"shop/templates/{page}", "<p></p>\n")
    repo.write("shop/templates/mail/confirm.txt", "Thanks for your order.\n")
    repo.write("shop/static/site.css", "body { margin: 0; }\n")
    repo.git("add", "shop")
    repo.git("commit", "-qm", "Shop code")
    repo.lae("new", "part", "Shop")
    path = repo.root / ".lae/map/parts/shop.md"
    _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
    body = body.replace("## Key files\n", "## Key files\n- `shop/orders.py` — builds the order summary\n"
                        "- `shop/templates/` — the pages and emails customers see\n- `shop/static/` — how the pages look\n")
    path.write_text("---\n" + yaml.safe_dump({**yaml.safe_load(front), "paths": ["shop/**"]}, sort_keys=False) + "---\n" + body,
                    encoding="utf-8")
    shop = build(repo.store())["comps"]["shop"]
    templates = ["shop/templates/mail/confirm.html", "shop/templates/mail/confirm.txt", "shop/templates/order.html", "shop/templates/summary.html"]
    assert shop["covered"] == dict.fromkeys(templates, "shop/templates/")
    assert shop["noLine"] == {"shop/__init__.py": "package file", "shop/logo.png": "not code"}
    # Described: its own line, or its folder's. One stylesheet is too few for its folder's line to cover it.
    assert shop["described"] == 5 and shop["fileCount"] == 9 and shop["needNone"] == 2
    waiting = [f for f in shop["files"] if f not in shop["covered"] and f not in shop["noLine"] and f != "shop/orders.py"]
    assert waiting == ["shop/pricing.py", "shop/static/site.css"]
    # The page and `lae map files` agree on which files still need a line.
    rows = json.loads(repo.lae("map", "files", "shop", "--json"))["files"]
    assert [r["path"] for r in rows if r["status"] == "undescribed"] == waiting


def test_the_guides_where_things_go_keeps_an_areas_note_apart_from_its_paths(repo):
    """Gate B: "How your agent works here" showed each area's note as code, its commas removed ("talks to the search
    email and translation services"), because the note was joined to the paths and the page split them on commas."""
    from lae import playbook
    from lae.web.state import build
    repo.write(".lae/map/parts/orders.md", "---\nkind: part\nid: orders\ntitle: Orders\nrole: internal\n"
               "summary: Takes orders, sends the email, and keeps the list.\npaths: ['shop/**']\ndepends_on: []\n---\n")
    doc = playbook.draft(repo.store())
    doc.meta["summary"] = "Agents follow the shop's rules."
    doc.save()
    playbook.set_status(repo.store(), doc.meta["id"], "approved")
    playbook.apply(repo.store(), doc.meta["id"])
    row = next(r for r in build(repo.store())["playbook"]["where"] if r[0] == "Orders")
    assert row[1] == "shop/**" and row[2] == "Takes orders, sends the email, and keeps the list.", row
