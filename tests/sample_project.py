"""A realistic small project, built the way an agent would build it: `lae` commands plus prose in the files.

Used by the tests and for trying the web app by hand:  python tests/sample_project.py /tmp/corner-bakery
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

LAE = [sys.executable, "-m", "lae"]
SESSION = "claude-code:5f1c2d3e-sample"


def sh(root: Path, *args: str, check: bool = True) -> str:
    env = {**os.environ, "GIT_AUTHOR_DATE": "", "GIT_COMMITTER_DATE": ""}
    env = {k: v for k, v in env.items() if v}
    result = subprocess.run(list(args), cwd=root, capture_output=True, text=True, env=env, encoding="utf-8")
    if check and result.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout


def lae(root: Path, *args: str, check: bool = True) -> str:
    return sh(root, *LAE, *args, check=check)


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, (path, old)
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def set_meta(path: Path, **fields) -> None:
    import yaml
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---\n", 2)
    meta = yaml.safe_load(front)
    meta.update(fields)
    path.write_text("---\n" + yaml.safe_dump(meta, sort_keys=False, allow_unicode=True) + "---\n" + body, encoding="utf-8")


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def new_id(output: str) -> str:
    return json.loads(output)["id"]


def finish_log(root: Path, log_id: str, **fields) -> Path:
    path = next((root / ".lae" / "log").rglob(f"{log_id}*.md"))
    sections = {k: fields.pop(k) for k in list(fields) if k.startswith("_")}
    set_meta(path, **fields)
    for key, text in sections.items():
        heading = {"_changed": "What changed", "_try": "Try it yourself", "_how": "How it was checked",
                   "_details": "Technical details"}[key]
        edit(path, f"## {heading}\n", f"## {heading}\n{text}\n")
    return path


def email_picture(width: int = 560, height: int = 300) -> bytes:
    """A PNG the agent might save for a study step: a sketch of the order email, an inbox card with a header and lines."""
    import struct
    import zlib

    def colour(x: int, y: int) -> bytes:
        if not (24 <= x < width - 24 and 24 <= y < height - 24):
            return b"\xe9\xec\xf1"                     # the page around the card
        if y < 76:
            return b"\x2f\x5d\x8a"                     # the email's header
        line = (y - 100) // 34
        if 0 <= line < 5 and (y - 100) % 34 < 12 and 48 <= x < width - 24 - (60 + 70 * (line % 3)):
            return b"\xc9\xcf\xd8"                     # a line of text
        return b"\xff\xff\xff"
    rows = b"".join(b"\0" + b"".join(colour(x, y) for x in range(width)) for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def legacy_study(root: Path) -> None:
    """A study adopted before studies had a shape (studies.md §6): `for_you` and `cost` on its options, `recommended:
    true`, an undated `kind: checked` source; and the decision it became, linked both ways."""
    from datetime import datetime, timedelta
    then = datetime.now().astimezone() - timedelta(days=12)
    day, at = then.strftime("%y%m%d"), then.isoformat(timespec="seconds")
    study_id, decision_id = f"STU-{day}-R3SN", f"DEC-{day}-D3SN"
    write(root, ".lae/studies/which-service-should-send-the-order-emails/study.md", f"""---
id: {study_id}
kind: study
title: Which service should send the order emails?
status: adopted
written: '{at}'
feature: order-a-cake
requirements: []
depends_on: []
short: Use Resend; it's free at the bakery's volume and its emails rarely land in spam.
decision: {decision_id}
demo: false
---
## Short answer

## Walkthrough
### Step 1 · The order is saved
The server keeps the order first.

### Step 2 · Resend sends the email
The server asks Resend to send it to Lena.
## Options
### Resend · Resend
- for_you: Free up to 3,000 emails a month.
- cost: None
- effort: Half a day
- risk: Low
- recommended: true
### Mailbox · The shop's own mailbox
- for_you: Uses the email address Lena has.
- cost: None
- effort: A day
- risk: Emails may land in spam
## Try it

## What changes

## Evidence
### E1 · Resend's free plan covers 3,000 emails a month
- kind: checked
- source: Resend pricing
- url: https://resend.com/pricing
## Questions
""")
    write(root, f".lae/decisions/{decision_id}-send-order-emails-with-resend.md", f"""---
id: {decision_id}
kind: decision
status: accepted
decided_by: owner
decided_at: '{at}'
learned_from: study {study_id}
reason:
  origin: given
  by: owner
  at: '{at}'
  reviewed_by: null
summary: Order emails go out through Resend.
for_you: No cost at the bakery's volume.
features:
- order-a-cake
parts:
- email-sender
sessions: []
replaces: []
replaced_by: []
title: Send order emails with Resend
---
## Why
Adopted from the study {study_id}: it's free at the bakery's volume and its emails rarely land in spam.
## Options we considered
- The shop's own mailbox (emails may land in spam)
## What it means later
## Revisit if
""")


def build(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    sh(root, "git", "init", "-q", "-b", "main")
    sh(root, "git", "config", "user.name", "Sam Owner")
    sh(root, "git", "config", "user.email", "sam@example.com")
    write(root, "README.md", "# Corner Bakery orders\n")
    write(root, ".gitignore", "__pycache__/\n.pytest_cache/\n")
    sh(root, "git", "add", ".")
    sh(root, "git", "commit", "-qm", "Start the project")

    lae(root, "init", "--name", "Corner Bakery orders", "--summary",
        "Customers order cakes online and pick them up at the shop.", "--owner", "Sam")
    brief = root / ".lae" / "project.md"
    import yaml
    text = brief.read_text(encoding="utf-8")
    _, front, body = text.split("---\n", 2)
    meta = yaml.safe_load(front)
    meta["built_for"] = "client"
    meta["people"].append({"id": "lena", "name": "Lena Brandt", "role": "client", "org": "Corner Bakery",
                           "approves": ["requirements"]})
    brief.write_text("---\n" + yaml.safe_dump(meta, sort_keys=False, allow_unicode=True) + "---\n" + body, encoding="utf-8")
    edit(brief, "## How to run it\n", "## How to run it\nAsk your agent: “Start the order site on my computer.” "
         "It opens at http://localhost:8000.\n\n`uv run python -m shop.app`\n")
    edit(brief, "## Words we use\n", "## Words we use\n- **Pickup day**: the day the customer collects the cake.\n"
         "- **Checkpoint**: a saved point in the project's history. Each one can be undone.\n")
    edit(brief, "## Accounts and costs\n", "## Accounts and costs\n| What | Purpose | Owner | Cost | Renews |\n|---|---|---|---|---|\n"
         "| Domain | cornerbakery.example, the site's address | Lena's account | €12 a year | 2027-03-01 |\n")
    lae(root, "pref", "add", "Everything customers read is friendly and short", "--by", "owner", "--via", "chat",
        "--session", SESSION, "--quote", "keep everything customers read friendly and short")
    lae(root, "rule", "propose", "Prices are stored in cents", "--source", "code shop/orders.py", "--plain", "Prices are kept as whole cents, so totals never round wrongly", "--seen-in", "shop/orders.py")

    # A client note, a feature with requirements and questions, agreed.
    src = new_id(lae(root, "new", "source", "Kick-off call with Lena", "--type", "call",
                     "--summary", "Lena wants online cake orders with a pickup day, and an email for each order.", "--json"))
    src_path = next((root / ".lae" / "sources").rglob(f"{src}*.md"))
    set_meta(src_path, people=["lena", "owner"])
    edit(src_path, "## What was said\n", "## What was said\n- \"People should pick a cake and a day, that's it.\" (Lena) → ORD-1\n"
         "- \"I need an email for every order, or I'll miss them.\" (Lena) → ORD-2\n")
    lae(root, "new", "feature", "Order a cake", "--key", "ORD", "--summary", "Customers choose a cake and a pickup day online.")
    feature = root / ".lae" / "features" / "order-a-cake" / "feature.md"
    edit(feature, "## Why\n", "## Why\nLena takes orders by phone and writes them on paper, so some get lost.\n")
    edit(feature, "## How people will use it\n", "## How people will use it\n- Mia picks a lemon tart for Saturday on her phone and gets a confirmation.\n")
    edit(feature, "## What it should do\n", f"""## What it should do
### ORD-1 · A customer can pick a cake and a pickup day
- agreement: draft
- priority: must
- source: note {src} "People should pick a cake and a day, that's it." lena
- check:
    1. Open the order page.
    2. Pick a cake and a pickup day.
    3. See the order summary with both.
### ORD-2 · The bakery gets an email for each new order
- agreement: draft
- priority: must
- source: note {src} "I need an email for every order, or I'll miss them." lena
- check:
    1. Place an order.
    2. See the email arrive in the bakery's inbox.
### ORD-3 · Orders can't be placed for a day the shop is closed
- agreement: draft
- priority: should
- source: agent
- check:
    1. Try to order for a Monday.
    2. See "We're closed that day".
""")
    edit(feature, "## Not included\n", "## Not included\n- Paying online (that's a later feature)\n")
    edit(feature, "## Open questions\n", """## Open questions
### ORD-Q1 · How many days ahead must people order?
- for: lena
- status: open
- affects: ORD-1
- options:
    - 1 day | Fast for customers; a busy day may be too much for the kitchen.
    - 2 days | Enough time to bake; customers plan a little ahead. | recommended
- asked: 2026-11-28T10:00:00+01:00 email
""")
    lae(root, "freeze", "ORD", "spec", "--by", "lena", "--via", "email", "--session", SESSION, "--quote", "Yes, that's what I want.")
    lae(root, "stage", "ORD", "building", "--by", "owner", "--via", "chat", "--session", SESSION, "--quote", "go ahead")

    # A plan, approved.
    lae(root, "new", "plan", "--feature", "ORD")
    plan = root / ".lae" / "features" / "order-a-cake" / "plan.md"
    set_meta(plan, summary="An order page, an order list for the bakery, and an email for each order.")
    edit(plan, "## In short\n", "## In short\nA page where customers pick a cake and a day. Each order is saved and emailed to the bakery.\n")
    edit(plan, "## Cost\n", "## Cost\nNone.\n")
    edit(plan, "## Steps\n", "## Steps\n### ORD-S1 · Order page\n- covers: ORD-1, ORD-3\n- size: small\n"
         "### ORD-S2 · Order email\n- covers: ORD-2\n- size: small\n")
    edit(plan, "## Risks\n", "## Risks\n- Emails can land in spam until the sending address is set up.\n")
    lae(root, "freeze", "ORD", "plan", "--by", "owner", "--via", "chat", "--session", SESSION, "--quote", "Looks good, go ahead.")

    dec = new_id(lae(root, "new", "decision", "Keep orders in one database file (SQLite)", "--by", "agent", "--reason", "given",
                     "--feature", "order-a-cake", "--summary", "All orders are saved in a single file on the server.", "--json"))
    dec_path = next((root / ".lae" / "decisions").rglob(f"{dec}*.md"))
    set_meta(dec_path, for_you="No database bill. Plenty for one shop.")
    edit(dec_path, "## Why\n", "## Why\nOne shop takes a few hundred orders a month at most; a file is free and easy to back up.\n")
    edit(dec_path, "## Options we considered\n", "## Options we considered\n- A hosted database (monthly cost)\n- A spreadsheet (easy to break)\n")
    lae(root, "new", "decision", "Host the site on Render", "--by", "agent", "--reason", "unknown",
        "--summary", "The site runs on Render, a hosting service.")

    # The map, sorted into layers (map.md, Shape): the pages people use, the ordering that does the work, the saved
    # orders and the email service, each part's connections labelled with what it does with the other.
    for title, extra in (
            ("Pages", ["--layer", "entry", "--summary", "The pages customers order on, and the bakery's list of the day's orders."]),
            ("Ordering online", ["--layer", "logic", "--summary", "Checks the pickup day, keeps the order and asks for the email."]),
            ("Saved orders", ["--layer", "data", "--summary", "Keeps every order in one database file on the server."]),
            ("Email sender", ["--role", "service", "--summary", "Sends the order email to the bakery."]),
            ("Tests", ["--role", "support", "--layer", "support", "--summary", "Checks that orders for closed days are refused."]),
            ("Order pages", ["--parent", "pages", "--summary", "What customers see: the order form and the summary."]),
            ("Order list", ["--parent", "pages", "--summary", "The page where Lena sees the day's orders and packs them."]),
            ("Order server", ["--parent", "ordering-online", "--summary", "Checks the pickup day, saves the order and asks for the email."]),
            ("Card payments", ["--parent", "ordering-online", "--role", "planned", "--summary", "Will let customers pay when they order."])):
        lae(root, "new", "part", title, *extra)
    parts = root / ".lae" / "map" / "parts"
    pages, server = ["shop/templates/order.html", "shop/templates/summary.html", "shop/static/**"], ["shop/__init__.py", "shop/app.py", "shop/orders.py", "shop/email.py"]
    order_list, store = ["shop/admin.py", "shop/templates/orders.html"], ["shop/db.py", "shop/schema.sql"]
    set_meta(parts / "order-pages.md", paths=pages, depends_on=[{"id": "order-server", "label": "sends orders to"}])
    set_meta(parts / "order-server.md", paths=server, depends_on=[
        {"id": "saved-orders", "label": "saves orders in"}, {"id": "email-sender", "label": "emails each order through"},
        {"id": "card-payments", "label": "will charge cards through"}])
    set_meta(parts / "card-payments.md", service="Stripe")
    set_meta(parts / "email-sender.md", service="Resend")
    edit(parts / "email-sender.md", "## What it does\n", "## What it does\nResend delivers the email the order server writes for each order.\n")
    set_meta(parts / "tests.md", paths=["tests/**"])
    edit(parts / "tests.md", "## What it does\n", "## What it does\nThe order tests: a normal order, and one for a closed day.\n")
    edit(parts / "tests.md", "## Key files\n", "## Key files\n- `tests/test_orders.py` — the order summary, and the refusal on a closed day\n")
    set_meta(parts / "order-list.md", paths=order_list, depends_on=[{"id": "saved-orders", "label": "reads orders from"}])
    set_meta(parts / "saved-orders.md", paths=store)
    for pid, keys in (
            ("order-pages", "- `shop/templates/order.html` — the order form: a cake, a pickup day and how to reach the customer\n"
                            "- `shop/templates/summary.html` — the summary customers check before they confirm\n"
                            "- `shop/static/site.css` — how every page looks: its fonts, colours and spacing\n"
                            "- `shop/static/print.css` — leaves the menus off a printed page\n"
                            "- `shop/static/cakes/` — a picture of each cake on the menu\n"),
            ("order-server", "- `shop/__init__.py` — makes the shop's files one package\n"
                             "- `shop/app.py` — starts the site and sends each page address to its code\n"
                             "- `shop/orders.py` — refuses closed days and builds the order summary\n"),
            ("order-list", "- `shop/admin.py` — loads the day's orders for the list\n"
                           "- `shop/templates/orders.html` — the list Lena packs from, one row per cake\n"),
            ("saved-orders", "- `shop/db.py` — opens the database file and saves or reads orders\n"
                             "- `shop/schema.sql` — the tables: orders, and the cakes in each\n")):
        edit(parts / f"{pid}.md", "## Key files\n", "## Key files\n" + keys)
    lae(root, "new", "flow", "Someone orders a cake")
    flow = root / ".lae" / "map" / "flows" / "someone-orders-a-cake.md"
    set_meta(flow, parts=["order-pages", "order-server", "email-sender"])
    edit(flow, "## Steps\n", "## Steps\n1. [order-pages] Picks a cake and a pickup day.\n"
         "2. [order-server] Checks the shop is open that day.\n   - if the shop is closed → [order-pages] Shows \"We're closed that day\".\n"
         "3. [order-server] Saves the order.\n4. [email-sender] Emails the bakery.\n")
    # A branch that stays in its step's part while the next step goes back up a lane: the arrow onward must not
    # pass the branch box or cross its line.
    lae(root, "new", "flow", "The bakery cancels an order")
    edit(root / ".lae" / "map" / "flows" / "the-bakery-cancels-an-order.md", "## Steps\n",
         "## Steps\n1. [order-pages] Lena opens the order.\n2. [order-server] Cancels it.\n"
         "   - if the cake is already baked → [order-server] Refuses and says why.\n3. [order-pages] Shows the order as cancelled.\n")
    # A branch in the next step's part: the arrow onward goes into that step from above, not past the branch box.
    lae(root, "new", "flow", "The bakery moves a pickup day")
    edit(root / ".lae" / "map" / "flows" / "the-bakery-moves-a-pickup-day.md", "## Steps\n",
         "## Steps\n1. [order-pages] A customer asks for another day.\n"
         "   - if the shop is closed that day → [order-server] Offers the next open day.\n"
         "2. [order-server] Moves the order.\n3. [email-sender] Emails the bakery.\n")
    # A procedure with no branch: its steps name a person and a tool, not parts.
    lae(root, "new", "flow", "The bakery packs the morning orders", "--procedure")
    edit(root / ".lae" / "map" / "flows" / "the-bakery-packs-the-morning-orders.md", "## Steps\n",
         "## Steps\n1. [Lena] Opens the order list on the shop laptop.\n2. [Label printer] Prints a label for each cake.\n"
         "3. [Lena] Boxes each cake and ticks it off.\n")

    # Work: the order page, checked with evidence, checkpointed, confirmed.
    write(root, "shop/__init__.py", "")
    write(root, "shop/orders.py", "CLOSED = {'Monday'}\n\n\ndef summary(cake, day):\n    if day in CLOSED:\n"
          "        raise ValueError(\"We're closed that day\")\n    return f\"{cake} for pickup on {day}\"\n")
    write(root, "shop/templates/order.html", "<form><select name=cake></select><input name=day></form>\n")
    # The rest of the site the map describes, with a folder of cake pictures long enough to fold away in a list.
    write(root, "shop/app.py", "from shop import admin, orders\n\nROUTES = {'/order': orders.summary, '/orders': admin.today}\n")
    write(root, "shop/templates/summary.html", "<p>{{ cake }} for pickup on {{ day }}</p><button>Confirm</button>\n")
    write(root, "shop/templates/orders.html", "<table>{% for o in orders %}<tr><td>{{ o.cake }}</td></tr>{% endfor %}</table>\n")
    write(root, "shop/admin.py", "from shop import db\n\n\ndef today():\n    return db.orders_for('today')\n")
    write(root, "shop/db.py", "import sqlite3\n\n\ndef orders_for(day):\n    return sqlite3.connect('orders.db').execute("
          "'select * from orders where day = ?', (day,)).fetchall()\n")
    write(root, "shop/schema.sql", "create table orders (id integer primary key, cake text, day text);\n")
    write(root, "shop/static/site.css", "body { font-family: sans-serif; }\n")
    write(root, "shop/static/print.css", "@media print { nav { display: none; } }\n")
    for cake in ("almond", "apple", "banana", "carrot", "cheese", "cherry", "chocolate", "coffee", "ginger", "hazelnut",
                 "lemon", "lime", "orange", "plum", "poppy", "raspberry"):
        write(root, f"shop/static/cakes/{cake}.svg", f"<svg xmlns='http://www.w3.org/2000/svg'><title>{cake} cake</title></svg>\n")
    write(root, "tests/test_orders.py", "import pytest\nfrom shop.orders import summary\n\n\ndef test_summary():\n"
          "    assert summary('Lemon tart', 'Saturday') == 'Lemon tart for pickup on Saturday'\n\n\ndef test_closed():\n"
          "    with pytest.raises(ValueError):\n        summary('Lemon tart', 'Monday')\n")
    log1 = new_id(lae(root, "new", "log", "Order page", "--type", "feature", "--feature", "ORD", "--session", SESSION, "--json"))
    ev1 = lae(root, "verify", "--covers", "ORD-1", "--covers", "ORD-3", "--steps", "1,2,3", "--", sys.executable, "-m", "pytest", "-q", "tests")
    ev1 = ev1.split(":")[0]
    finish_log(root, log1, outcome="done", summary="Customers can pick a cake and a pickup day; closed days are refused.",
               delivers=["ORD-1", "ORD-3"], checked=["ORD-1", "ORD-3"], evidence=[ev1], steps=["ORD-S1"], parts=["order-pages", "order-server"],
               _changed="The order page lets customers pick a cake and a day, and shows a summary.",
               _try="1. Open the order page.\n2. Pick a cake and Saturday.\n3. See the summary.",
               _how="2 automated tests passed.\n\nNot checked: how it looks on a phone.")
    sh(root, "git", "add", "shop", "tests")
    lae(root, "checkpoint", log1)
    for part in ("order-pages", "order-server", "saved-orders"):  # reviewed against the code; the rest may be out of date
        lae(root, "map", "stamp", part)
    lae(root, "confirm", "ORD-1", "works", "Ordered a tart for Saturday", "--by", "owner", "--via", "chat", "--on", "local",
        "--session", SESSION, "--quote", "I just ordered a tart for Saturday, works!")

    # Work in progress on the email.
    write(root, "shop/email.py", "def order_email(order):\n    return {'subject': 'New order'}\n")
    log2 = new_id(lae(root, "new", "log", "Order email", "--type", "feature", "--feature", "ORD", "--session", SESSION, "--json"))
    finish_log(root, log2, outcome="in-progress", summary="The bakery will get an email for each order.", delivers=["ORD-2"],
               steps=["ORD-S2"], parts=["order-server", "email-sender"])

    # An idea saved in the app, a study, and a playbook proposal.
    lae(root, "new", "feature", "Pickup reminders", "--key", "REM", "--stage", "idea", "--summary", "Remind people the day before pickup.")
    st_out = lae(root, "new", "study", "How should the bakery get new orders?", "--size", "standard", "--feature", "ORD", "--json")
    study = Path(json.loads(st_out)["path"])
    set_meta(study, requirements=["ORD-2"], short="Send each order by email right away; it needs no new app and works on Lena's phone.",
             strength="clear", confidence="moderate",
             confidence_why="Sending is from the email service's documentation; how often Lena checks email is her own estimate.",
             give_up="Orders arrive among Lena's other email, so she has to keep an eye on her inbox.", undo="easy",
             undo_how="The orders are saved either way, so a screen in the shop can be added later.",
             revisit_if=["Lena misses an order that was in her inbox."], decided_by_criterion="C1",
             against="If the email service is down, order emails wait until it's back.", reach="web",
             not_researched="Text messages; a printer in the shop.")
    edit(study, "## Criteria\n", "## Criteria\n### C1 · Lena hears about every order\n- source: ORD-2\n- must: yes\n"
         "### C2 · Nothing new for Lena to learn\n- source: agent\n- must: no\n"
         "### C3 · No new monthly bill\n- source: brief Accounts and costs\n- must: no\n")
    edit(study, "## Walkthrough\n", "## Walkthrough\n### Step 1 · Someone orders\n- picture: flow someone-orders-a-cake step 1\n"
         "A customer picks a cake and a day.\n\n### Step 2 · The order is saved\n- picture: flow someone-orders-a-cake step 3\n"
         "The server keeps the order so nothing is lost.\n\nSaved in SQLite in the same transaction as the checks.\n"
         "### Step 3 · Lena gets an email\n- picture: image figures/order-email.png\nThe email arrives within a minute.\n")
    (study.parent / "figures").mkdir()
    (study.parent / "figures" / "order-email.png").write_bytes(email_picture())
    edit(study, "## Options\n", "## Options\n### O1 · Email each order\n- recommended: yes\n"
         "- get: An email to Lena for every order, on any phone.\n- money: None: sending stays within the free plan.\n"
         "- time: Half a day.\n- effort: Nothing new to learn.\n- risk: An order email can land among other mail.\n"
         "- undo: Easy: a screen can be added later.\n- evidence:\n    - E1\n"
         "### O2 · Keep taking orders by phone\n- baseline: yes\n- get: Nothing changes.\n- money: None.\n- time: None.\n"
         "- effort: Lena keeps answering calls.\n- risk: Orders written on paper still get lost.\n- undo: Easy.\n"
         "- revisit_if: A paper order goes missing.\n"
         "### O3 · An order screen in the shop\n- get: Orders show on a tablet by the till.\n- money: A tablet, about €200 once.\n"
         "- time: Two days.\n- effort: Lena checks the tablet.\n- risk: Nobody sees orders while the shop is closed.\n"
         "- undo: Takes work: the tablet stays.\n- revisit_if: Lena misses an order while the shop is closed.\n"
         "- evidence:\n    - E2\n")
    edit(study, "## Evidence\n", "## Evidence\n### E1 · Resend sends an email as soon as it's asked\n- kind: docs\n"
         "- source: https://resend.com/docs/api-reference/emails/send-email\n"
         f"- checked_on: {__import__('datetime').date.today().isoformat()}\n"
         "### E2 · Lena is rarely at the till when the shop is closed\n- kind: reasoning\n")
    write(root, str(study.parent.relative_to(root) / "demo.html"),
          "<!doctype html><meta charset=utf-8><body><label>Orders a day <input id=n type=range min=1 max=50 value=10></label>"
          "<p id=o></p><script>const n=document.getElementById('n'),o=document.getElementById('o');"
          "const u=()=>o.textContent=n.value+' emails a day';n.oninput=u;u();</script></body>")
    lae(root, "study", "ready", study.parent.name)
    lae(root, "new", "study", "Should the bakery take card payments?", "--size", "standard")  # just started: no walkthrough yet
    # An explain study: how the current design works, to read; no options.
    explain = Path(json.loads(lae(root, "new", "study", "How does an order get saved?", "--size", "light", "--shape", "explain",
                                  "--feature", "ORD", "--json"))["path"])
    set_meta(explain, requirements=["ORD-1", "ORD-3"], reach="none", not_researched="What happens when two people order at the same moment.",
             short="The order page sends the cake and the day to the server, which refuses closed days and keeps the rest.")
    edit(explain, "## Walkthrough\n", "## Walkthrough\n### Step 1 · A customer picks a cake and a day\n- picture: flow someone-orders-a-cake step 1\n"
         "The order page sends both to the server.\n"
         "### Step 2 · The server checks the day\n- picture: flow someone-orders-a-cake step 2\nA day the shop is closed is refused, "
         "and the customer sees “We're closed that day”.\n\nThe closed days are a list in the order code.\n"
         "### Step 3 · The order is kept\n- picture: flow someone-orders-a-cake step 3\nThe order is saved before anything else happens, "
         "so it isn't lost if the email is slow.\n")
    edit(explain, "## Evidence\n", "## Evidence\n### E1 · Closed days are refused before an order is kept\n- kind: docs\n- source: shop/orders.py\n"
         f"- checked_on: {__import__('datetime').date.today().isoformat()}\n"
         "### E2 · Two orders at the same moment are both kept\n- kind: unknown\n"
         "Not checked yet: a test with two orders at once would show it. Until then, the bakery confirms big orders by phone.\n")
    lae(root, "study", "ready", explain.parent.name)
    legacy_study(root)
    lae(root, "rule", "adopt", "RULE-1", "--by", "owner", "--via", "chat", "--session", SESSION, "--quote", "yes, always cents")
    lae(root, "playbook", "draft")
    # The agent replaces the draft's placeholder with what the change means for the owner (lae-init adopt.md).
    proposal = next((root / ".lae/playbook/proposals").glob("PB-*.md"))
    set_meta(proposal, summary="Your agent will always store prices in cents, so totals never come out a cent off.")
    add_workflows(root, log1)
    return root


SKILL = """---
name: {name}
description: {description}
metadata:
  lae-id: {name}
{extra}---
# {title}

## When this applies
{when}

## Steps
{steps}
## Check
{check}

## Watch out for
{watch}

## When not to use this
{not_for}
"""


def write_workflow(root: Path, wf_id: str, steps: str, check: str, watch: str, skill_steps: str, description: str,
                   not_for: str, when_text: str, on_request: bool = False, **meta) -> None:
    """What the agent writes into the two files `lae workflows new` made: the owner's steps and its own instructions."""
    folder = root / ".lae" / "workflows" / wf_id
    doc = folder / "workflow.md"
    set_meta(doc, **meta)
    text = doc.read_text(encoding="utf-8")
    text = re.sub(r"## Steps\n.*?(?=## Checks\n)", lambda _: f"## Steps\n{steps}", text, flags=re.S)
    text = re.sub(r"## Checks\n.*?(?=## Watch out for\n)", lambda _: f"## Checks\n- {check}\n", text, flags=re.S)
    text = re.sub(r"## Watch out for\n.*?(?=## Notes\n)", lambda _: f"## Watch out for\n- {watch}\n", text, flags=re.S)
    doc.write_text(text, encoding="utf-8")
    import yaml
    title = yaml.safe_load(text.split("---\n", 2)[1])["title"]
    (folder / "SKILL.md").write_text(SKILL.format(name=wf_id, description=description, title=title, when=when_text,
                                                  steps=skill_steps, check=check, watch=watch, not_for=not_for,
                                                  extra="disable-model-invocation: true\n" if on_request else ""), encoding="utf-8")


def add_workflows(root: Path, verified_run: str) -> None:
    """Three workflows (workflows.md): one the agent proposes, one in use with version 2 waiting, and one used only
    when the owner asks; the morning-orders procedure stays a documented procedure."""
    from lae.paths import Project
    from lae.statements import Said
    from lae.store import Store
    from lae.workflows import approve, install

    # Requested by the owner and never tried here: a consequential upload, a branch, and a loop back to the build.
    lae(root, "workflows", "new", "Put a new version live", "--when", "You ask to release, publish or put the latest version live",
        "--skill", "put-it-live", "--asked")
    write_workflow(
        root, "put-it-live",
        steps="1. [You] Say which version to put live, or the latest.\n"
              "2. [Your agent] Runs all the tests and stops if any fail.\n"
              "3. [Your agent] Clears the build cache, then builds the site.\n"
              "   - if the build fails → [Your agent] Stops and tells you what failed.\n"
              "4. [You] Check the preview looks right.\n"
              "   - if it looks wrong → back to 3\n"
              "5. [Your agent] Uploads the build to Render.\n"
              "   - does: publishes the new version at cornerbakery.example\n"
              "   - stop: you said yes in step 4\n"
              "6. [Render] Serves the new version within a few minutes.\n",
        check="The live address shows the new version number in the footer.",
        watch="Uploading without clearing the build cache publishes the old pages.",
        skill_steps="1. Stop and ask the owner which version to put live, or whether they mean the latest.\n"
                    "2. Run the tests in `tests/` and stop if any fail.\n"
                    "3. Clear the build cache, then build the site. If the build fails, stop and tell the owner what failed.\n"
                    "4. Stop and ask the owner to check the preview; if it looks wrong, go back to step 3.\n"
                    "5. Stop and ask the owner whether they said yes in step 4, then upload:\n"
                    "   ```bash\n   git push origin main\n   ```\n"
                    "6. Wait until the live address shows the new version number in the footer.\n",
        description="Put a new version of the order site live, the way this project does it. Use when the owner asks to "
                    "release, publish or put the latest version live. Don't use for a preview build only.",
        not_for="A preview build only: build without uploading.",
        when_text="The owner asks to release, publish or put the latest version of the order site live.",
        learned_from="You asked for this on 2 Dec; the hosting service once showed the old pages until the build cache was cleared")
    lae(root, "workflows", "propose", "put-it-live")

    # In use: version 1 approved in the app and used three times; version 2 adds an email, which leaves this computer,
    # so the agent would use it only when the owner asks for it.
    lae(root, "workflows", "new", "Add a cake to the order page", "--when", "You ask to add a new cake to the menu",
        "--skill", "add-a-cake", "--from", verified_run)
    cake = dict(
        check="The order page lists the new cake with its price.",
        watch="A price typed with a decimal point came out a cent off; prices are stored in cents.",
        description="Add a new cake to the order site's menu, the way this project does it. Use when the owner asks to add "
                    "a cake or put a new cake on the menu. Don't use for changing a price only.",
        not_for="Changing the price of a cake already on the menu.",
        when_text="The owner asks to add a new cake to the menu.",
        learned_from="Adding the first cakes in November; one price came out a cent off until prices were stored in cents")
    v1 = ("1. [You] Send the cake's name, price and a photo.\n"
          "2. [Your agent] Adds the cake to the menu, with the price in cents.\n"
          "3. [Your agent] Runs the order tests.\n"
          "   - if a test fails → back to 2\n"
          "4. [You] Check the order page shows the cake.\n")
    v1_skill = ("1. Stop and ask the owner for the cake's name, price and photo.\n"
                "2. Add the cake to the menu in `shop/orders.py`, with the price in cents.\n"
                "3. Run the tests in `tests/`; if a test fails, go back to step 2.\n"
                "4. Stop and ask the owner to check the order page shows the cake.\n")
    write_workflow(root, "add-a-cake", steps=v1, skill_steps=v1_skill, **cake)
    path = root / ".lae" / "workflows" / "add-a-cake" / "workflow.md"
    edit(path, "## Notes\n", "## Notes\n- Checked against the last 3 times: same steps.\n")
    lae(root, "workflows", "propose", "add-a-cake")
    approve(Store(Project(root.resolve())), "add-a-cake", Said(by="owner", via="app"))
    install(Store(Project(root.resolve())), "add-a-cake", 1, Said(by="owner"))
    for title, outcome in (("Added the lemon tart", "done"), ("Added the carrot cake", "partial"), ("Added the plum cake", "done")):
        log = new_id(lae(root, "new", "log", title, "--type", "quality-of-life", "--feature", "ORD", "--session", SESSION, "--json"))
        lae(root, "log", "set", log, "--workflow", "add-a-cake@v1", "--outcome", outcome, "--summary", f"{title.split(' ', 1)[1].capitalize()} on the menu.")
    write_workflow(root, "add-a-cake",
                   steps=v1 + "   - if it looks wrong → back to 2\n"
                              "5. [Your agent] Emails the bakery a link to the new cake.\n"
                              "   - does: sends an email to the bakery's inbox\n"
                              "   - stop: you said yes in step 4\n",
                   skill_steps=v1_skill.replace("shows the cake.\n", "shows the cake; if it looks wrong, go back to step 2.\n")
                   + "5. Stop and ask the owner whether they said yes in step 4, then email the bakery a link to the new cake.\n",
                   on_request=True, run="on-request", **cake)
    lae(root, "workflows", "propose", "add-a-cake")

    # Only when the owner asks for it, approved in a chat (so the owner checks that approval in Needs you).
    lae(root, "workflows", "new", "Prepare the weekly order summary", "--when", "You ask for the weekly order summary",
        "--skill", "weekly-order-summary", "--on-request", "--asked")
    write_workflow(
        root, "weekly-order-summary", on_request=True,
        steps="1. [You] Ask for the weekly order summary.\n"
              "2. [Your agent] Counts last week's orders by cake and pickup day.\n"
              "3. [You] Read the summary.\n"
              "   - if something looks off → back to 2\n"
              "4. [Your agent] Emails the summary to the bakery.\n"
              "   - does: sends the summary to the bakery's email address\n"
              "   - stop: you said it reads right in step 3\n",
        check="The bakery's inbox has the summary, with one line per cake.",
        watch="Orders for a closed day were counted twice when the day was moved.",
        skill_steps="1. Stop and ask the owner which week the summary is for.\n"
                    "2. Count last week's orders in `shop/orders.py`'s order list, by cake and pickup day.\n"
                    "3. Stop and ask the owner to read the summary; if something looks off, go back to step 2.\n"
                    "4. Stop and ask the owner whether it reads right, then email it to the bakery.\n",
        description="Prepare the bakery's weekly order summary, the way this project does it. Use when the owner asks for "
                    "the weekly order summary by name. Don't use for a single order's details.",
        not_for="A single order's details.",
        when_text="The owner asks for the weekly order summary.",
        learned_from="You asked for this every Monday in November")
    lae(root, "workflows", "propose", "weekly-order-summary")
    lae(root, "workflows", "approve", "weekly-order-summary", "--by", "owner", "--via", "chat", "--session", SESSION,
        "--quote", "Yes, the workflow looks right")
    install(Store(Project(root)), "weekly-order-summary", 1, Said(by="owner"))


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve()
    if target.exists() and any(target.iterdir()):
        sys.exit(f"{target} isn't empty.")
    build(target)
    print(f"Built {target}")
