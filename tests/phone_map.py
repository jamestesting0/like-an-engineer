"""A small map with the shape a fresh project's first map has (a bike workshop's booking site, invented): five areas,
a mail service and two support areas at the top, 22 parts, its long summaries and one area whose parts mostly connect
to each other. On a phone its whole system and its busiest area don't fit at 85 %, so the diagram's first view and
Fit must still show whole boxes, with the chips of parts outside a level clear of them. For the map's browser test.

    python tests/phone_map.py /tmp/phone-map    writes it into a new LAE project there
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# id, title, parent, role, service, summary, connections
PARTS = [
    ("repairs", "Repairs", None, "internal", "", "Riders book a repair for a free slot; the workshop sees and updates the day's jobs.", []),
    ("booking-pages", "Booking pages", "repairs", "internal", "", "The service list, the booking form and the thank-you page riders see.",
     [("service-list", "lists what can be booked from"), ("booking-rules", "books repairs through"), ("repair-slots", "offers free slots from"),
      ("price-rules", "shows prices with"), ("page-frame", "draws its pages with"), ("records-file", "looks up a finished booking in"),
      ("reminder-emails", "sends the reminder email through")]),
    ("booking-rules", "Booking rules", "repairs", "internal", "", "Decides whether a booking can be taken, saves it, and changes its status.",
     [("service-list", "checks what can be booked with"), ("repair-slots", "checks the slot with"), ("records-file", "saves bookings in"),
      ("price-rules", "totals a booking with")]),
    ("repair-slots", "Repair slots", "repairs", "internal", "", "Works out which hour-long repair slots are still free.",
     [("records-file", "counts booked repairs in")]),
    ("reminder-emails", "Reminder emails", "repairs", "internal", "", "Writes each rider's reminder email and sends it, or keeps it in an outbox.",
     [("mail-account", "sends reminders through"), ("price-rules", "shows prices with")]),
    ("workshop-list", "Workshop list", "repairs", "internal", "", "The list of a day's repairs that mechanics check and mark started or done.",
     [("records-file", "reads the day's bookings from"), ("booking-rules", "changes a booking's status through"),
      ("price-rules", "shows totals with"), ("page-frame", "draws its page with")]),
    ("services", "Services and prices", None, "internal", "", "What can be booked for a day and what it costs.", []),
    ("service-list", "Service list", "services", "internal", "", "Says which repairs can be booked tomorrow and how many places are left.",
     [("records-file", "reads services and bookings from")]),
    ("price-rules", "Price rules", "services", "internal", "", "Works out a booking's total, with every tenth repair free, and shows euros.", []),
    ("saved-records", "Saved bookings and services", None, "internal", "", "Keeps services and bookings, and fills in the starting services.", []),
    ("records-file", "Records file", "saved-records", "internal", "", "Keeps services and bookings in one database file.", []),
    ("starter-services", "Starter services", "saved-records", "internal", "", "Puts the workshop's six standard repairs into an empty database.",
     [("records-file", "adds the standard repairs to")]),
    ("running-the-site", "Running the site", None, "internal", "", "Receives visits, picks the page, and gives every page the same look.", []),
    ("page-frame", "Page frame", "running-the-site", "internal", "", "The shared page frame, the look of the site, and safe filling-in of page text.", []),
    ("visit-handling", "Visit handling", "running-the-site", "internal", "", "Receives each visit to the site and passes it to the right page.",
     [("booking-pages", "sends rider visits to"), ("workshop-list", "sends workshop visits to"), ("records-file", "opens"),
      ("starter-services", "fills an empty service list on start with")]),
    ("site-settings", "Site settings", "running-the-site", "internal", "", "Opening hours, slot length and other settings, read from the computer's environment.", []),
    ("mail-account", "Workshop mail account", None, "service", "The workshop's mail provider", "The workshop's own mail account, which sends the reminder emails.", []),
    ("project-files", "Project files", None, "support", "", "The project's description and Python version.", []),
    ("checks", "Checks", None, "support", "", "Automatic checks of repairs, services, the site and saved records.", []),
    ("service-checks", "Checks of services", "checks", "support", "", "Checks which repairs can be booked and the tenth-repair price.", [("services", "checks")]),
    ("repair-checks", "Checks of repairs", "checks", "support", "", "Checks taking bookings, repair slots, and the rider and workshop pages.", [("repairs", "checks")]),
    ("record-checks", "Checks of saved records", "checks", "support", "", "Checks the starter services and reading saved records.", [("saved-records", "checks")]),
    ("site-checks", "Checks of the site", "checks", "support", "", "Checks address matching, plus the shared test helpers.", [("running-the-site", "checks")]),
]


def files(pid: str, role: str) -> list[str]:
    """Where a part without parts inside keeps its files."""
    if any(p[2] == pid for p in PARTS) or role == "service":
        return []
    base = f"tests/{pid.replace('-', '_')}" if role == "support" else f"workshop/{pid.replace('-', '_')}"
    return [f"{base}/__init__.py", f"{base}/main.py", f"{base}/helpers.py"]


def write(root: Path) -> None:
    import yaml
    pages = root / ".lae" / "map" / "parts"
    pages.mkdir(parents=True, exist_ok=True)
    for pid, title, parent, role, service, summary, deps in PARTS:
        mine = files(pid, role)
        meta = {"kind": "part", "id": pid, "title": title, "parent": parent, "role": role, "service": service, "summary": summary,
                "paths": [mine[0].rsplit("/", 1)[0] + "/**"] if mine else [],
                "depends_on": [{"id": to, "label": label} for to, label in deps], "reviewed": {}}
        (pages / f"{pid}.md").write_text("---\n" + yaml.safe_dump(meta, sort_keys=False, allow_unicode=True) + "---\n"
                                         f"## What it does\n{summary}\n\n## How it works\n\n## Key files\n\n## Watch out for\n", encoding="utf-8")
        for f in mine:
            path = root / f
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# {title}\n", encoding="utf-8")


def build(target: Path) -> Path:
    """A new git repository with LAE set up and the map written and committed."""
    target.mkdir(parents=True)

    def run(*args):
        subprocess.run(list(args), cwd=target, check=True, capture_output=True)
    run("git", "init", "-q", "-b", "main")
    run("git", "config", "user.name", "Sam")
    run("git", "config", "user.email", "sam@example.com")
    run("git", "config", "commit.gpgsign", "false")
    (target / "README.md").write_text("# Workshop bookings\n", encoding="utf-8")
    run("git", "add", ".")
    run("git", "commit", "-qm", "Start")
    run(sys.executable, "-m", "lae", "init", "--name", "Workshop bookings", "--summary", "Riders book bike repairs online.", "--owner", "Sam")
    write(target)
    run("git", "add", "-A")
    run("git", "commit", "-qm", "The map")
    return target


if __name__ == "__main__":
    print(build(Path(sys.argv[1])))
