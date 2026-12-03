"""A large map with the shape real projects reach (an online school, invented): 7 areas and 5 outside services at the
top, 79 parts, about 320 labelled connections between the smallest parts, and the skew real maps have: one
data-and-settings area nearly every part uses, one messaging service most parts post through, and a testing area
that checks everything. Generated the same way every time, for the map's layout test and its large-map browser test.

    python tests/synthetic_map.py /tmp/big-map    writes it into a new LAE project there
"""

from __future__ import annotations

import random
import subprocess
import sys
from pathlib import Path

AREAS = {
    "data-and-settings": ("Data and settings", "Keeps the stored data and the settings every other part reads.", {
        "stored-data": "Saves courses, students, classes and points.",
        "messaging-and-grading-links": ("Shared tools for the messaging service and the grading service.", {
            "message-tools": "Checks who may post, splits long lists and edits sent messages.",
            "grading-connection": "Sends work to the grading service and follows it."}),
        "settings-and-limits": "The limits, defaults and fixed lists every part reads."}),
    "classes": ("Classes", "Enrols students, runs each class, and records how it went.", {
        "class-commands": "What students type to enrol, wait and switch.",
        "class-running": ("Runs classes through the grading service, live or recorded.", {
            "live-classes": "Starts live classes and keeps their seats.",
            "study-groups": "Lets students run their own study groups and invites classmates.",
            "class-series": "Runs several classes one after another with a live status.",
            "timetable": "Shows the timetable and clears old class chats.",
            "lesson-plans": "Keeps prepared lesson plans so each class gets the right one.",
            "lab-sessions": "Runs lab sessions and keeps the work when they end."}),
        "enrolment": ("Puts students on the waiting list and into classes.", {
            "waiting-list": "The waiting list and direct invitations.",
            "class-discussions": "Opens a discussion for each class and follows it to the end."}),
        "marks-and-progress": "Records marks, corrections and progress."}),
    "exams-and-rewards": ("Exams and rewards", "Runs the term's exam and the points students earn and spend.", {
        "exam-commands": "The commands for the exam and for points.",
        "term-exam": ("The term's exam from setup to the certificates.", {
            "exam-papers": "Prints the papers and the certificates.",
            "exam-sittings": "Runs each sitting and records who passes.",
            "exam-setup": "Sets up the exam from the term's marks.",
            "practice-quizzes": "Sets practice quizzes and marks them."}),
        "rewards": ("Points students earn and spend.", {
            "badges": "Gives badges for milestones and takes them back.",
            "point-balances": "Each student's points and prizes."})}),
    "materials": ("Materials", "Collects, shows and searches the course materials.", {
        "material-commands": "The commands to add, search and review materials.",
        "material-finder": ("Finds material from a question or a scanned page.", {
            "material-search": "Searches materials by subject, level and format.",
            "page-scanning": "Reads the text of a scanned page."}),
        "material-library": "The list of materials with their files and details.",
        "material-submissions": "Takes new materials from teachers for review."}),
    "students-and-terms": ("Students and terms", "Student profiles, progress tables, terms and monthly letters.", {
        "student-commands": "The commands for profiles, progress and terms.",
        "profiles-and-progress": "Shows profiles and the term's progress table.",
        "monthly-letters": "Sends the monthly letter.",
        "terms": "Starts and ends terms and keeps their figures.",
        "calendars": "Shows dates in each student's calendar."}),
    "operations": ("Operations", "Starts the platform, keeps it online and gives admins their tools.", {
        "logos-and-pictures": "The logos and pictures the pages use.",
        "notice-board": "Keeps the pinned notices up to date.",
        "nightly-copies": "Copies the database every night and restores it.",
        "admin-tools": "Suspensions, overrides and other admin commands.",
        "launch-and-alerts": "Starts everything in order and reports problems."}),
    "testing-and-docs": ("Testing and docs", "Automated tests, format checks and handbooks for whoever works on it.", {
        "material-tests": ("Tests of the material parts.", {
            "material-library-tests": "Checks the material list.", "material-search-tests": "Checks material search.",
            "live-plan-tests": "Checks plans for live classes.", "page-scanning-tests": "Checks reading scans.",
            "lesson-plan-tests": "Checks prepared lesson plans."}),
        "format-checks": "Checks the command list and the record shapes don't change by accident.",
        "handbooks": "Handbooks on how the platform is built.",
        "exam-tests": ("Tests of the exam.", {
            "exam-sitting-tests": "Checks sittings.", "exam-recovery-tests": "Checks recovering a sitting.",
            "exam-setup-tests": "Checks setup.", "quiz-and-point-tests": "Checks quizzes and points."}),
        "class-tests": ("Tests of classes.", {
            "grading-run-tests": "Checks work run by the grader.", "live-and-group-tests": "Checks live classes.",
            "class-post-tests": "Checks class posts.", "waiting-list-tests": "Checks the waiting list.",
            "marks-tests": "Checks marks.", "discussion-tests": "Checks class discussions."}),
        "student-tests": ("Tests of students and terms.", {
            "profile-and-calendar-tests": "Checks profiles and dates.", "term-tests": "Checks terms."}),
        "admin-tests": "Checks admin tools and notices.",
        "launch-tests": "Checks launch and the tools it loads."}),
}
SERVICES = {
    "records-api": ("Records API", "School records", "Outside student and course records."),
    "messaging-service": ("Messaging service", "Messaging", "The messaging app where students type commands and read posts."),
    "code-host": ("Code host", "Code hosting", "Hosts the code, its checks and the scanning model."),
    "grading-service": ("Grading service", "Grading", "Runs long grading jobs for the platform."),
    "database": ("Database", "Database", "The database server that keeps every record."),
}
VERBS = {
    "settings-and-limits": ["reads rules from", "reads limits from", "reads settings from", "reads fixed lists from"],
    "stored-data": ["saves records in", "reads records from", "updates records in", "reads and saves classes in"],
    "message-tools": ["edits messages with", "splits lists with", "checks permissions with", "posts through"],
    "messaging-service": ["posts to", "answers people in", "sends messages through"],
    "grading-connection": ["sends jobs through", "follows jobs through"],
}
OTHER = ["asks", "hands results to", "reads status from", "starts", "shows details from", "updates", "checks seats in",
         "keeps seats through", "draws with", "names students with"]


def title(pid: str) -> str:
    return pid.replace("-", " ").capitalize()


def parts() -> list[dict]:
    """Every part with its parent, role, summary, paths and connections, the same every time."""
    out: list[dict] = []

    def walk(pid, spec, parent, area):
        summary, kids = (spec, {}) if isinstance(spec, str) else spec
        out.append({"id": pid, "title": title(pid), "parent": parent, "role": "internal", "service": "", "summary": summary,
                    "area": area, "kids": list(kids), "deps": []})
        for k, v in kids.items():
            walk(k, v, pid, area)
    for aid, (atitle, summary, kids) in AREAS.items():
        out.append({"id": aid, "title": atitle, "parent": None, "role": "support" if aid == "testing-and-docs" else "internal",
                    "service": "", "summary": summary, "area": aid, "kids": list(kids), "deps": []})
        for k, v in kids.items():
            walk(k, v, aid, aid)
    for sid, (stitle, service, summary) in SERVICES.items():
        out.append({"id": sid, "title": stitle, "parent": None, "role": "service", "service": service, "summary": summary,
                    "area": sid, "kids": [], "deps": []})
    by_id = {p["id"]: p for p in out}
    rng = random.Random(7)
    leaves = [p for p in out if not p["kids"] and p["role"] != "service"]
    features = [p for p in leaves if p["area"] not in ("testing-and-docs", "data-and-settings")]

    def link(p, to, label):
        if to != p["id"] and to not in [d[0] for d in p["deps"]]:
            p["deps"].append((to, label))
    for p in features:
        for hub, chance in (("settings-and-limits", 0.85), ("stored-data", 0.8), ("message-tools", 0.75), ("messaging-service", 0.7),
                            ("grading-connection", 0.25), ("records-api", 0.12), ("database", 0.05)):
            if rng.random() < chance:
                link(p, hub, rng.choice(VERBS.get(hub, ["looks up data in"])))
        near = [q for q in features if q["area"] == p["area"] and q is not p]
        for q in rng.sample(near, min(len(near), rng.randint(1, 4))):
            link(p, q["id"], rng.choice(OTHER))
        far = [q for q in features if q["area"] != p["area"]]
        for q in rng.sample(far, rng.randint(0, 3)):
            link(p, q["id"], rng.choice(OTHER))
    for p in [q for q in leaves if q["area"] == "testing-and-docs"]:
        for q in rng.sample(features, rng.randint(1, 3)):
            link(p, q["id"], "checks")
        if rng.random() < 0.3:
            link(p, "settings-and-limits", "compares against")
    for pid, deps in {"stored-data": [("settings-and-limits", "builds record shapes on"), ("database", "keeps records in")],
                      "message-tools": [("settings-and-limits", "reads channel lists from"), ("messaging-service", "edits messages in")],
                      "grading-connection": [("settings-and-limits", "reads job limits from"), ("grading-service", "creates jobs in")],
                      "nightly-copies": [("database", "copies")], "format-checks": [("code-host", "runs on")],
                      "page-scanning": [("code-host", "downloads the scanning model from")]}.items():
        for to, label in deps:
            link(by_id[pid], to, label)
    return out


def folder(p: dict) -> str:
    """Where a smallest part's files live."""
    if p["area"] == "testing-and-docs":
        return "docs" if p["id"] == "handbooks" else f"tests/{p['id'].replace('-', '_')}"
    return f"app/{p['area'].replace('-', '_')}/{p['id'].replace('-', '_')}"


def files(p: dict) -> list[str]:
    rng = random.Random(p["id"])
    base = folder(p)
    if base == "docs":
        return [f"docs/guide_{i}.md" for i in range(6)]
    if base.startswith("tests/"):
        return [f"{base}/test_{i}.py" for i in range(rng.randint(4, 18))]
    return [f"{base}/__init__.py"] + [f"{base}/module_{i}.py" for i in range(rng.randint(6, 24))]


def comps() -> dict:
    """The map as the page's data has it (state.map_state), for the layout test: no git needed."""
    ps = parts()
    tests = {p["id"] for p in ps if p["area"] == "testing-and-docs"}
    return {p["id"]: {"title": p["title"], "parent": p["parent"], "role": p["role"], "planned": False, "summary": p["summary"],
                      "support": p["id"] in tests, "deps": [[to, label] for to, label in p["deps"]],
                      "fileCount": 0 if p["kids"] or p["role"] == "service" else len(files(p))} for p in ps}


# What people can do in a few parts, written the way agents write it: commands, buttons on a card with prose around
# them, a job on a timer, and who may use each in a trailing "(…)", short or long.
CAN_DO = {
    "class-commands": "- `/class join` — joins the waiting list for a class\n"
                      "- `Accept`, `Decline` and `Find similar` buttons on a class invitation card — answer an invitation, or "
                      "look for a class like it (students on the waiting list)\n"
                      "- `/class switch` — moves to another class of the same course (staff)\n"
                      "- any command, button, form or autocomplete error — is reported to the admins with what was typed\n"
                      "- every 20 minutes — reminds teachers of a class that still has no room\n"
                      "- `/class leave` — leaves a class and frees the seat (students and teachers of the class)\n",
    "live-classes": "- `/live start` — starts the live class now, in a chosen room (staff)\n"
                    "- `/live schedule` — schedules the live class for a time and posts a start message with buttons (staff)\n"
                    "- `/self host live` — asks the grading service to run your live class; your partner gets `Accept` and "
                    "`Reject` buttons (staff and members of the class's discussion)\n"
                    "- `/live end` — ends the class and saves its recording\n",
}


def write(root: Path) -> None:
    """The parts as part pages, and their files, in an LAE project at `root` (after `lae init`)."""
    import yaml
    pages = root / ".lae" / "map" / "parts"
    pages.mkdir(parents=True, exist_ok=True)
    for p in parts():
        leaf = not p["kids"] and p["role"] != "service"
        mine = files(p) if leaf else []
        meta = {"kind": "part", "id": p["id"], "title": p["title"], "parent": p["parent"], "role": p["role"], "service": p["service"],
                "summary": p["summary"], "paths": [folder(p) + "/**"] if leaf else [],
                "depends_on": [{"id": to, "label": label} for to, label in p["deps"]], "reviewed": {}}
        keys = "".join(f"- `{f}` — {p['summary'][0].lower()}{p['summary'][1:-1]}\n" for f in mine[:2])
        (pages / f"{p['id']}.md").write_text("---\n" + yaml.safe_dump(meta, sort_keys=False, allow_unicode=True) + "---\n"
                                             f"## What it does\n{p['summary']}\n\n## What people can do here\n{CAN_DO.get(p['id'], '')}\n"
                                             f"## How it works\n\n## Key files\n{keys}\n## Watch out for\n",
                                             encoding="utf-8")
        for f in mine:
            path = root / f
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# {p['title']}\n", encoding="utf-8")


def build(target: Path) -> Path:
    """A new git repository with LAE set up and the map written and committed."""
    target.mkdir(parents=True)

    def run(*args):
        subprocess.run(list(args), cwd=target, check=True, capture_output=True)
    run("git", "init", "-q", "-b", "main")
    run("git", "config", "user.name", "Sam")
    run("git", "config", "user.email", "sam@example.com")
    run("git", "config", "commit.gpgsign", "false")
    (target / "README.md").write_text("# Online school\n", encoding="utf-8")
    run("git", "add", ".")
    run("git", "commit", "-qm", "Start")
    run(sys.executable, "-m", "lae", "init", "--name", "Online school", "--summary", "Students enrol in classes and the platform runs them.",
        "--owner", "Sam")
    write(target)
    run("git", "add", "-A")
    run("git", "commit", "-qm", "The map")
    return target


if __name__ == "__main__":
    print(build(Path(sys.argv[1])))
