"""What the software lets people do, and what it needs to run (model.md §11, §3): entry points found in the code and
named on the map, and the environment found in the project and written in the brief. A map can give every file a
part and still leave out a whole command: file coverage isn't coverage of what the software does."""

from __future__ import annotations

import json

import pytest
import yaml

STACKS = {
    "interactions.py": ({"bot/orders.py": '''import interactions as ipy


class Orders(ipy.Extension):
    base = ipy.SlashCommand(name="orders", description="")
    admin = base.group(name="admin", description="")

    @base.subcommand(sub_cmd_name="list", sub_cmd_description="List today's orders")
    async def list_orders(self, ctx):
        ...

    @admin.subcommand(sub_cmd_name="clear", sub_cmd_description="Clear an order")
    async def clear(self, ctx):
        ...

    @ipy.slash_command(
        name="menu",
        description="Show the menu",
    )
    async def menu(self, ctx):
        ...

    @ipy.component_callback("menu_next")
    async def next_page(self, ctx):
        ...


@ipy.Task.create(ipy.IntervalTrigger(hours=2))
async def bake_reminder():
    ...
''', "bot/groups.py": '''import interactions as ipy

stock = ipy.SlashCommand(name="stock", description="")
counts = stock.group(name="counts", description="")
''', "bot/stock.py": '''from bot.groups import stock
from .groups import counts as tallies


@stock.subcommand(sub_cmd_name="add")
async def add(ctx):
    ...


@tallies.subcommand(sub_cmd_name="today")
async def today(ctx):
    ...
''', "bot/stock_admin.py": '''import bot.groups as groups


class StockAdmin:
    stock = groups.stock

    @stock.subcommand(sub_cmd_name="remove")
    async def remove(self, ctx):
        ...
'''}, {("command", "/stock add"), ("command", "/stock remove"), ("command", "/stock counts today"), ("command", "/orders list"), ("command", "/orders admin clear"), ("command", "/menu"), ("button", "menu_next"),
       ("job", "bake_reminder")}),
    "discord.py and py-cord": ({"bot/shop.py": '''import discord
from discord import app_commands
from discord.ext import commands, tasks

stock = app_commands.Group(name="stock", description="Stock")
deliveries = discord.SlashCommandGroup("deliveries", "Deliveries")


@app_commands.command(name="pickup", description="Book a pickup")
async def pickup(interaction):
    ...


@stock.command(name="add")
async def add(interaction):
    ...


@deliveries.command(name="today")
async def today(ctx):
    ...


@bot.slash_command(name="cake")
async def cake(ctx):
    ...


@commands.command()
async def ping(ctx):
    ...


@tasks.loop(minutes=5)
async def refresh_stock():
    ...
'''}, {("command", "/pickup"), ("command", "/stock add"), ("command", "/deliveries today"), ("command", "/cake"),
       ("command", "ping"), ("job", "refresh_stock")}),
    "Flask, FastAPI and Django": ({"web/app.py": '''from flask import Flask, Blueprint

app = Flask(__name__)
bp = Blueprint("menu", __name__)


@app.route("/orders", methods=["POST"])
def orders():
    ...


@bp.get("/menu")
def menu():
    ...
''', "api/main.py": '''from fastapi import APIRouter

router = APIRouter()


@router.post("/cakes/{cake_id}")
def update_cake(cake_id: int):
    ...
''', "shop/urls.py": '''from django.urls import path

urlpatterns = [path("pickups/", views.pickups), path("", views.home)]
'''}, {("route", "POST /orders"), ("route", "GET /menu"), ("route", "POST /cakes/{cake_id}"), ("route", "/pickups/"),
       ("route", "/")}),
    "interactions.py, the harder cases": ({"bot/shop.py": '''import interactions as ipy
from bot.names import PICKUP

OPEN_DAY = "open-day"


class Shop(ipy.Extension):
    base = ipy.SlashCommand(name="shop", description="")
    group = base.group(name="delete", description="")

    @group.subcommand(sub_cmd_name="order")
    async def delete_order(self, ctx):
        ...

    group = base.group(name="export", description="")

    @group.subcommand(sub_cmd_name="order")
    async def export_order(self, ctx):
        ...

    @ipy.slash_command(name=OPEN_DAY, description="Open a day for orders")
    async def open_day(self, ctx):
        ...

    @ipy.slash_command(name=PICKUP, description="Book a pickup")
    async def pickup(self, ctx):
        ...

    @ipy.slash_command(name=SPECIAL_NAME, description="?")
    async def special(self, ctx):
        ...

    @ipy.message_context_menu(name="Report order")
    async def report(self, ctx):
        ...

    @ipy.user_context_menu(name="Customer orders")
    async def customer(self, ctx):
        ...

    @ipy.listen()
    async def on_member_add(self, event):
        ...
''', "bot/names.py": 'PICKUP = "pickup"\n', "tools/report.py": '''import argparse


def main():
    parser = argparse.ArgumentParser(description="Print the day's orders")
    parser.add_argument("--day")
'''}, {("command", "/shop delete order"), ("command", "/shop export order"), ("command", "/open-day"),
       ("command", "/pickup"), ("command", "/SPECIAL_NAME"), ("menu", "Report order"), ("menu", "Customer orders"),
       ("event", "member add"), ("cli", "python tools/report.py")}),
    "click, typer and argparse": ({"tools/cli.py": '''import argparse
import click
import typer

app = typer.Typer()


@click.group()
def cli():
    ...


@cli.command()
def bake():
    ...


@click.command(name="restock")
def restock_cmd():
    ...


@app.command()
def deliver():
    ...


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers()
    sub.add_parser("report", help="the day's report")
'''}, {("cli", "bake"), ("cli", "restock"), ("cli", "deliver"), ("cli", "report")}),
    "express, Next.js and package scripts": ({"server/index.js": '''const app = express();
app.get('/api/orders', listOrders);
router.post("/api/orders/:id", updateOrder);
''', "pages/menu.tsx": "export default function Menu() {}\n", "pages/_app.tsx": "export default function App() {}\n",
        "pages/api/pickups.ts": "export default function handler() {}\n",
        "app/orders/[id]/page.tsx": "export default function Order() {}\n",
        "app/api/cakes/route.ts": "export async function GET() {}\n",
        "package.json": json.dumps({"name": "shop", "scripts": {"dev": "next dev", "seed": "node seed.js"}})},
       {("route", "GET /api/orders"), ("route", "POST /api/orders/:id"), ("page", "/menu"), ("route", "/api/pickups"),
        ("page", "/orders/[id]"), ("route", "/api/cakes"), ("script", "npm run dev"), ("script", "npm run seed")}),
}


def add(repo, files: dict[str, str]) -> None:
    for path, text in files.items():
        repo.write(path, text)
    repo.git("add", "-A")
    repo.git("commit", "-qm", "code")


@pytest.mark.parametrize("stack", list(STACKS))
def test_entry_points_are_found_in_each_common_stack(repo, stack):
    """A map made by reading files gave the file holding a whole slash command to a part, and no page named the
    command: the detector lists what people can run, so the agent can check every one is on a page."""
    files, expected = STACKS[stack]
    add(repo, files)
    found = json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"]
    assert {(e["kind"], e["name"]) for e in found} == expected
    assert all(e["file"] in files and e["line"] >= 1 for e in found)


def part_page(repo, pid, paths, can_do="", does="Takes the day's orders and keeps them until pickup. Staff clear them.",
              role="internal", parent=None):
    meta = {"kind": "part", "id": pid, "title": pid.title(), "parent": parent, "role": role, "summary": "Orders.",
            "paths": paths, "depends_on": [], "reviewed": {}}
    repo.write(f".lae/map/parts/{pid}.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## What it does\n"
               + does + "\n\n## What people can do here\n" + can_do + "\n## How it works\n\n## Key files\n"
               "- bot/orders.py — the order commands\n\n## Watch out for\n")


def test_check_names_the_entry_points_no_part_page_names(repo):
    """The part owning the file had no line for the command, and `lae check` said nothing."""
    add(repo, STACKS["interactions.py"][0])
    part_page(repo, "orders", ["bot/**"], can_do="- `/orders list` — shows today's orders (staff)\n")
    found = {e["name"]: e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"]}
    assert found["/orders list"]["named"] and not found["/orders admin clear"]["named"]
    assert found["/orders admin clear"]["part"] == "orders"
    from lae.web.state import build
    assert build(repo.store())["comps"]["orders"]["canDo"].startswith("- `/orders list`"), "the page shows the section"
    out = repo.lae("check")
    assert "6 entry points" in out and "lae map entrypoints" in out  # all but /orders list and the button
    part_page(repo, "orders", ["bot/**"])
    assert ".lae/map/parts/orders.md: it has no “What people can do here”" in repo.lae("check")


def test_check_asks_for_more_than_a_line_on_what_a_bigger_part_does(repo):
    """Pages said what a part does in a few words, which left the owner without a clear description."""
    add(repo, {f"bot/step{i}.py": "x = 1\n" for i in range(6)})
    part_page(repo, "orders", ["bot/**"], does="Orders.")
    assert "orders.md: “What it does” is" in repo.lae("check")
    part_page(repo, "orders", ["bot/**"])
    assert "orders.md: “What it does” is" not in repo.lae("check")


ENVIRONMENT = {
    "pyproject.toml": '[project]\nname = "shop"\nrequires-python = ">=3.11"\ndependencies = ["fastapi>=0.110", "pymongo"]\n',
    ".python-version": "3.12\n",
    ".env.example": "# the database\nSHOP_DB_URL=mongodb://user:hunter2-secret@db\nMAIL_KEY=re_live_value_123\n",
    "Dockerfile": "FROM python:3.12-slim\n",
    ".github/workflows/tests.yml": "on: push\njobs:\n  t:\n    steps:\n      - uses: actions/setup-python@v5\n"
                                   "        with:\n          python-version: '3.12'\n",
    "shop/setup.py": "def setup_shop():\n    return os.environ.get('PATH')\n",
    "shop/settings.py": 'import os\nDB = os.getenv("SHOP_DB_URL")\nKEY = os.environ["MAIL_KEY"]\nos.environ["CACHE_DIR"] = "/tmp"\n'
                        'EMOJI = os.getenv(f"EMOJI_{name.upper()}")\n',
    "web/pay.js": "const key = process.env.STRIPE_KEY;\n",
}


def test_the_environment_is_found_by_name_and_never_by_value(repo):
    """The owner found what the project needs to run "really lacking": the runtime, dependencies, settings and
    services were nowhere in the records."""
    add(repo, ENVIRONMENT)
    raw = repo.lae("survey", "--environment", "--json")
    env = json.loads(raw)
    assert {v["name"] for v in env["variables"]} == {"SHOP_DB_URL", "MAIL_KEY", "STRIPE_KEY", "EMOJI_*"}
    assert {"pyproject.toml", ".python-version", "Dockerfile", ".github/workflows/tests.yml", ".env.example"} <= set(env["files"])
    assert "shop/setup.py" not in env["files"], "a module named setup.py below the top isn't a packaging file"
    assert any("python 3.12" in r.lower().replace("'", "") for r in env["runtime"] if r.startswith(".github"))
    assert "3.12" in " ".join(env["runtime"]) and {"fastapi", "pymongo"} <= set(env["libraries"])
    assert "MongoDB" in env["services"]
    text = repo.lae("survey", "--environment")
    assert "SHOP_DB_URL" in text and "shop/settings.py:2" in text
    for value in ("hunter2", "re_live_value_123", "/tmp"):
        assert value not in raw and value not in text


def test_check_asks_the_brief_for_what_the_project_needs_to_run(repo):
    add(repo, ENVIRONMENT)
    assert "project.md: it doesn't say what the project needs to run" in repo.lae("check")
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace(
        "## What it needs to run\n", "## What it needs to run\nPython 3.12. Settings: `SHOP_DB_URL` (the database), "
        "`MAIL_KEY` (email), `EMOJI_*` (one per emoji).\n"), encoding="utf-8")
    out = repo.lae("check")
    assert "doesn't say what the project needs to run" not in out and "STRIPE_KEY" in out and "MAIL_KEY" not in out
    from lae.views import guide_markdown
    from lae.web.state import build
    assert build(repo.store())["guide"]["needs"].startswith("Python 3.12"), "the Project guide shows the section"
    assert "## What it needs to run\n\nPython 3.12" in guide_markdown(repo.store())


def test_buttons_go_with_the_command_that_shows_them(repo):
    """`lae check` left buttons out, while `lae map entrypoints` listed every one as NOT NAMED, by an id that is often a
    pattern no owner should read (`^orders_page\\|\\d+$`)."""
    files = dict(STACKS["interactions.py"][0])
    files["bot/orders.py"] = files["bot/orders.py"].replace(
        '    @ipy.component_callback("menu_next")',
        '    @ipy.component_callback(re.compile(r"^orders_page\\|\\d+$"))\n    async def page(self, ctx):\n        ...\n\n'
        '    @ipy.component_callback("menu_next")')
    add(repo, files)
    part_page(repo, "orders", ["bot/**"], can_do="- `/orders list` — shows today's orders (staff)\n")
    found = [e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"] if e["kind"] == "button"]
    assert len(found) == 2 and all(e["named"] for e in found), "covered by the named command beside them"
    text = repo.lae("map", "entrypoints")
    assert not [line for line in text.splitlines() if "NOT NAMED" in line and "button" in line]
    assert "orders_page" not in text and "2 buttons and forms" in text


def test_the_harder_cases_count_what_people_run_and_not_what_they_can_t_name(repo):
    """An unresolved name (a constant from elsewhere) and the software's own reactions to events are listed, but a
    page isn't asked to name them; a context menu is something people run, so it is."""
    add(repo, STACKS["interactions.py, the harder cases"][0])
    part_page(repo, "shop", ["bot/**", "tools/**"], can_do="- `/shop delete order` — deletes an order (staff)\n")
    found = {e["name"]: e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"]}
    assert found["/SPECIAL_NAME"]["unresolved"]
    out = repo.lae("check")
    # /shop export order, /open-day, /pickup, the two menus, python tools/report.py
    assert "6 entry points in the code are not named on their own part's page" in out
    assert "reacts to member add" in repo.lae("map", "entrypoints")


def test_an_entry_point_is_named_on_the_page_of_the_part_that_owns_it(repo):
    """Naming a command on any page counted, so a command left off its own part's page passed."""
    add(repo, STACKS["interactions.py"][0])
    part_page(repo, "orders", ["bot/orders.py"], can_do="- `/menu` — shows the menu\n")
    part_page(repo, "kitchen", ["bot/kitchen/**"], can_do="- `/orders list` — the kitchen's view of the orders\n")
    found = {e["name"]: e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"]}
    assert found["/menu"]["named"] and not found["/orders list"]["named"]
    assert "on kitchen's page" in repo.lae("map", "entrypoints")


def test_support_and_service_pages_say_what_they_do_and_tests_go_no_deeper_than_one_part_per_area(repo):
    """The map reference asks for a sentence on every part and one test part per area with nothing inside it; `lae
    check` asked neither of support and service parts."""
    add(repo, {"tests_shop/test_orders.py": "def test_x():\n    pass\n"})
    part_page(repo, "tests", [], does="", role="support")
    part_page(repo, "order-tests", ["tests_shop/**"], does="Checks taking orders.", role="support", parent="tests")
    part_page(repo, "mailer", [], does="", role="service")
    out = repo.lae("check")
    assert "tests.md: “What it does” is empty" in out and "mailer.md: “What it does” is empty" in out
    assert "order-tests.md: “What it does”" not in out, "one sentence is enough for a support part"
    assert "deeper" not in out
    part_page(repo, "email-tests", [], does="Checks the emails.", role="support", parent="order-tests")
    assert "email-tests.md: it sits 3 levels deep among the tests" in repo.lae("check")


def test_the_brief_says_once_where_needs_commands_and_going_live_go():
    """adopt.md put "where it runs live" under What it needs to run, the setup step put commands there too, and the
    check asked for where it runs: one decision now, said the same way in each."""
    from importlib import resources
    from pathlib import Path
    root = Path(__file__).parents[1]
    skills = Path(str(resources.files("lae") / "skills"))
    texts = {"adopt.md": (skills / "lae-init/references/adopt.md").read_text(encoding="utf-8"),
             "lae-init": (skills / "lae-init/SKILL.md").read_text(encoding="utf-8"),
             "model.md": (root / "docs/model.md").read_text(encoding="utf-8")}
    for name, text in texts.items():
        needs = text[text.index("What it needs to run"):][:900]
        assert "How to run it" in needs and "Going live" in needs, name
    from lae import check
    import inspect
    assert "where it runs" not in inspect.getsource(check.check_coverage_of_what_it_does)


def test_a_web_requests_own_environ_isnt_a_setting_anyone_sets(repo):
    """Gate B: `lae check` asked for CONTENT_LENGTH, PATH_INFO and REQUEST_METHOD as settings the brief must name;
    they're the request's own (WSGI's `environ`), so the warning could never be cleared truthfully."""
    from lae.detect import environment
    add(repo, {"shop/wsgi.py": "import os\nKEY = os.environ['SHOP_KEY']\n\n\ndef app(environ, start_response):\n"
                               "    path = environ['PATH_INFO']\n    size = request.environ['CONTENT_LENGTH']\n",
               "shop/conf.py": "from os import environ\nTOKEN = environ['SHOP_TOKEN']\n"})
    assert [v["name"] for v in environment(repo.root)["variables"]] == ["SHOP_KEY", "SHOP_TOKEN"]


def test_services_are_named_once_and_by_the_settings_that_set_them(repo):
    """The environment listed "MongoDB, a database" for one database, and missed the chat library's service and a
    service known only by its settings (`PRINTER_API_BASE_URL`, `PRINTER_API_KEY`)."""
    add(repo, {"requirements.txt": "discord-py-interactions\npymongo\n",
               "shop/settings.py": 'import os\nDB = os.getenv("SHOP_DB_URL")\nA = os.getenv("LABELS_API_BASE_URL")\n'
                                   'B = os.getenv("LABELS_API_KEY")\n',
               "scripts/setup.sh": "uv python install 3.11\nuv sync\n"})
    env = json.loads(repo.lae("survey", "--environment", "--json"))
    assert env["services"] == ["Discord", "MongoDB", "a service set by LABELS_API_*"]
    assert "scripts/setup.sh: python 3.11" in env["runtime"]


def test_a_section_is_added_to_an_existing_page_in_its_place(repo, tmp_path):
    """A page written before "What people can do here" existed had no way to get it but hand-editing."""
    from lae.records import load
    repo.write(".lae/map/parts/orders.md", "---\nkind: part\nid: orders\ntitle: Orders\n---\n## What it does\nTakes orders.\n\n"
               "## How it works\nA queue.\n\n## Key files\n")
    repo.lae("map", "section", "orders", "What people can do here", "--text", "- `/orders list` — shows today's orders")
    page = load(repo.root / ".lae/map/parts/orders.md")
    headings = [line for line in page.lines if line.startswith("## ")]
    assert headings == ["## What it does", "## What people can do here", "## How it works", "## Key files"]
    assert page.section("What people can do here") == "- `/orders list` — shows today's orders"
    assert page.section("How it works") == "A queue."
    text = tmp_path / "needs.md"
    text.write_text("Python 3.12; `SHOP_DB_URL`: the database.\n", encoding="utf-8")
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace("## What it needs to run\n", ""), encoding="utf-8")
    repo.lae("map", "section", "--brief", "What it needs to run", "--file", str(text))
    brief_doc = load(brief)
    headings = [line for line in brief_doc.lines if line.startswith("## ")]
    assert headings.index("## What it needs to run") + 1 == headings.index("## How to run it")
    assert brief_doc.section("What it needs to run") == "Python 3.12; `SHOP_DB_URL`: the database."
    assert "No part `nowhere`" in repo.lae("map", "section", "nowhere", "What it does", "--text", "x", ok=False)


def test_owner_facing_sentences_keep_code_names_in_the_technical_places(repo):
    """A design review found function names and LAE commands in sentences the owner reads: flow steps, what a part
    lets people do, work summaries, health advice. Names belong under How it works, Technical details or a step's
    bracketed file aside; commands people type, file paths and setting names stay allowed."""
    from conftest import new_log, set_log
    add(repo, {"shop/orders.py": "def save_order():\n    pass\n"})
    meta = {"kind": "part", "id": "orders", "title": "Orders", "parent": None, "role": "internal",
            "summary": "Saves orders through `save_order`.", "paths": ["shop/**"], "depends_on": [], "reviewed": {}}
    repo.write(".lae/map/parts/orders.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## What it does\n"
               "Keeps the day's orders in `shop.store.orders` until pickup. Staff can clear them.\n\n"
               "## What people can do here\n- `/orders list` — shows today's orders (Staff)\n"
               "- every morning (`send_reminders`) — emails customers collecting today (Anyone)\n\n"
               "## How it works\n`save_order` writes to `shop.store.orders`; `send_reminders` runs at 7.\n\n"
               "## Key files\n- shop/orders.py — saves an order\n\n## Watch out for\n")
    repo.write(".lae/map/flows/someone-orders.md", "---\nkind: flow\nid: someone-orders\ntitle: Someone orders\n"
               "type: system\nparts: [orders]\n---\n## Steps\n1. [orders] `record_order` reads the cake.\n"
               "2. [orders] Saves it (shop/orders.py: `save_order`).\n3. [orders] Shows `/orders list` to staff.\n## Notes\n")
    log = new_log(repo, "Mapped the shop")
    set_log(repo, log, summary="Ran `lae map entrypoints` and named every command.")
    repo.lae("new", "health", "Emails can fail silently", "--plan", "Wrap `send_mail` in a retry.")
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace(
        "## What it needs to run\n", "## What it needs to run\n`SHOP_DB_URL`, read in `shop/settings.py`.\n"),
        encoding="utf-8")
    out = repo.lae("check")
    line = next(x for x in out.splitlines() if "the owner reads" in x)
    assert line.startswith("warn  6 sentences the owner reads name code or LAE commands"), line
    for shown in ("`save_order`", "`shop.store.orders`", "`send_reminders`", "`record_order`", "`lae map entrypoints`",
                  "`send_mail`"):
        assert shown in out, shown
    for allowed in ("`/orders list`", "SHOP_DB_URL", "shop/settings.py"):
        assert allowed not in line, allowed


def test_a_scheduled_job_is_named_under_how_it_works_and_each_line_says_who(repo):
    """A job's function name was asked for on its "What people can do here" line, which the owner reads; it now goes
    under How it works. Each line ends with who can use it, in a few words, so the page can show it as one chip."""
    add(repo, STACKS["interactions.py"][0])
    part_page(repo, "orders", ["bot/**"], can_do="- `/orders list` — shows today's orders (Staff)\n"
              "- `/orders admin clear` — clears an order\n"
              "- `/menu` — shows the menu (only when the shop is open on a weekday)\n"
              "- every two hours — reminds the bakers to start the next batch\n")
    page = repo.root / ".lae/map/parts/orders.md"
    page.write_text(page.read_text(encoding="utf-8").replace("## How it works\n", "## How it works\nThe reminder is `bake_reminder`.\n"),
                    encoding="utf-8")
    found = {e["name"]: e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"]}
    assert found["bake_reminder"]["named"]
    out = repo.lae("check")
    assert "orders.md: 2 lines under “What people can do here” don't end with who can use it" in out


def test_check_json_and_all_list_every_owner_text_finding(repo):
    """`lae check --json` printed plain text, and the owner-text warning showed 6 hits then "…", so an agent fixing
    them couldn't see the rest."""
    names = [f"save_part_{i}" for i in range(8)]
    meta = {"kind": "part", "id": "orders", "title": "Orders", "parent": None, "role": "internal", "summary": "Orders.",
            "paths": [], "depends_on": [], "reviewed": {}}
    repo.write(".lae/map/parts/orders.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## What it does\n"
               + "".join(f"Keeps orders with `{n}`.\n" for n in names) + "\n## What people can do here\n"
               "- `/orders list` — shows today's orders (Staff on duty today)\n- `/orders mine` — shows yours (senior staff)\n")
    data = json.loads(repo.lae("check", "--json"))
    assert {"errors", "warnings", "ownerText", "whoMissing"} <= set(data)
    assert sorted(n for hit in data["ownerText"] for n in hit["names"]) == sorted(f"`{n}`" for n in names)
    assert data["ownerText"][0]["where"] == ".lae/map/parts/orders.md What it does"
    assert [m["line"] for m in data["whoMissing"]] == ["- `/orders list` — shows today's orders (Staff on duty today)"], \
        "at most 3 words, capitalised or not"
    shown = repo.lae("check", "--all")
    assert all(f"`{n}`" in shown for n in names)
    assert "`save_part_7`" not in repo.lae("check"), "without --all the warning shows the first few"


def test_a_flow_steps_aside_is_technical_only_with_a_file_path(repo):
    repo.write(".lae/map/flows/someone-orders.md", "---\nkind: flow\nid: someone-orders\ntitle: Someone orders\n"
               "type: system\nparts: []\n---\n## Steps\n1. [orders] Saves the order (`save_order`).\n"
               "2. [orders] Sends the email (shop/mail.py: `send_mail`).\n## Notes\n")
    out = repo.lae("check")
    assert "`save_order`" in out and "`send_mail`" not in out
    assert "a file path" in out


def test_a_health_items_code_names_go_in_its_detail(repo):
    """Health advice had nowhere to put module names: the skills pointed to "the system plan", which may not exist."""
    from lae.web.state import build
    repo.lae("new", "health", "Emails can fail silently", "--plan", "Wrap `send_mail` in a retry.")
    assert "`send_mail`" in repo.lae("check")
    repo.lae("health", "edit", "HEALTH-1", "--plan", "Try sending again before giving up.",
             "--detail", "Wrap `send_mail` in `shop.mail.retry`.")
    repo.lae("health", "edit", "HEALTH-1", "--risk", "An order's email can be lost without anyone knowing")
    assert "`send_mail`" not in repo.lae("check")
    block = repo.store().adoption().block("HEALTH-1")
    assert block.title == "An order's email can be lost without anyone knowing"
    assert block.get("detail") == "Wrap `send_mail` in `shop.mail.retry`."
    item = next(i for i in build(repo.store())["guide"]["health"] if i[1].startswith("An order's email"))
    assert item[2] == "Try sending again before giving up." and item[3] == "Wrap `send_mail` in `shop.mail.retry`."
    assert "Unknown health item" in repo.lae("health", "edit", "HEALTH-9", "--plan", "x", ok=False)


def test_a_log_entrys_title_is_set_by_command(repo):
    from conftest import new_log
    log = new_log(repo, "Ran lae map entrypoints")
    repo.lae("log", "set", log, "--title", "The map lists every command people can run")
    assert repo.store().find_doc(log).meta["title"] == "The map lists every command people can run"


def test_a_section_s_lines_are_counted_as_lines(repo):
    """Replacing a section said "2 lines, was 1" for text of several lines in two paragraphs."""
    repo.write(".lae/map/parts/orders.md", "---\nkind: part\nid: orders\ntitle: Orders\n---\n## What it does\n"
               "Takes orders.\n\n## How it works\nA queue.\n")
    out = repo.lae("map", "section", "orders", "What it does", "--text",
                   "Takes the day's orders\nand keeps them until pickup.\n\nStaff can clear\nthem.")
    assert "replaced What it does: 4 lines, was 1" in out


def test_what_lae_learned_and_house_rules_carry_their_meaning_for_the_owner(repo):
    """The owner was asked Right / Not quite about "The code follows strict layers: app, extensions, then db…" and to
    adopt "Do not add compatibility shims…": statements in the developer's words they can't judge. Each learned item
    and house rule now carries one plain line for the owner (`plain:`), which the page shows."""
    from lae.web.state import build
    assert "--plain" in repo.lae("new", "learned", "Code is in strict layers: app, extensions, features", "--type", "map",
                                 "--origin", "code", ok=False)
    repo.lae("new", "learned", "Code is in strict layers: app, extensions, features", "--type", "map", "--origin", "code",
             "--plain", "Each part of the code only uses the parts below it, which keeps changes contained")
    assert "--plain" in repo.lae("rule", "propose", "No compatibility shims when moving code", "--source",
                                 "docs AGENTS.md", ok=False)
    repo.lae("rule", "propose", "No compatibility shims when moving code", "--source", "docs AGENTS.md",
             "--plain", "When code moves, old names stop working at once instead of lingering")
    state = build(repo.store())
    learned = state["adoption"]["learned"][0]
    assert learned["plain"] == "Each part of the code only uses the parts below it, which keeps changes contained"
    rule = next(p for p in state["prefs"] if p["rule"])
    assert rule["plain"] == "When code moves, old names stop working at once instead of lingering"
    assert "plain" not in repo.lae("check")
    # Records written before the field existed are named, so the agent can add the line.
    for path, old in ((repo.root / ".lae/adoption.md", "- plain: Each part"), (repo.root / ".lae/project.md", "- plain: When code")):
        text = path.read_text(encoding="utf-8")
        path.write_text("\n".join(x for x in text.splitlines() if not x.startswith(old)) + "\n", encoding="utf-8")
    out = repo.lae("check")
    assert "LEARN-1" in out and "RULE-1" in out and "plain" in out


def test_how_it_was_checked_is_read_as_owner_text(repo):
    """History showed "Reported: ran `lae verify --covers ORD-1` and test_summary passed" to the owner."""
    from conftest import new_log
    log = new_log(repo, "Order emails")
    path = next((repo.root / ".lae/log").rglob(f"{log}*.md"))
    text = path.read_text(encoding="utf-8").replace(
        "## How it was checked\n", "## How it was checked\nReported: ran `lae verify --covers ORD-1` and test_summary passed.\n\n"
        "Not checked: the real email service.\n")
    path.write_text(text, encoding="utf-8")
    out = repo.lae("check")
    assert "How it was checked: `lae verify --covers ORD-1`, test_summary" in out


def test_a_requirements_title_is_read_as_owner_text_because_the_client_update_lists_it(repo):
    """Owner-facing texts sample: "The README lists the bakery's opening hours" reached a client update word for word;
    requirement titles weren't checked at all."""
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("### ORD-1 · ", "### ORD-1 · The README says "), encoding="utf-8")
    assert "ORD-1 title: README" in repo.lae("check")


def test_owner_text_speaks_to_the_owner_and_names_no_files_or_libraries_in_titles(repo):
    """A review found text the owner reads calling them "the owner" ("With the owner's approval, run the quick
    tests…"), decision titles named by library and file ("Bake the site on cakekit.py and Crumbly"), and History
    titles calling the Project guide "the brief". Python 3.12 and a command they type are fine."""
    from conftest import new_log, set_log
    add(repo, {"requirements.txt": "crumbly\nrequests\n", "shop/orders.py": "x = 1\n"})
    repo.lae("new", "health", "Orders can be lost", "--plan", "With the owner's approval, add a nightly copy.",
             "--detail", "Back up with the owner's cron user.")
    repo.lae("new", "decision", "Bake the site on cakekit.py and Crumbly", "--found", "--reason", "unknown")
    repo.lae("new", "decision", "Run it on Python 3.12 and send faster requests", "--found", "--reason", "unknown")
    log = new_log(repo, "Map and brief now cover every command")
    set_log(repo, log, summary="Plain words in the owner's records; type `/orders list` to see them.")
    quiet = new_log(repo, "A brief outage of the order page is fixed")
    set_log(repo, quiet, summary="Orders open again for you.")
    repo.lae("new", "learned", "Orders keep their price", "--type", "map", "--origin", "code",
             "--plain", "The owner sees the price an order was placed at")
    repo.lae("rule", "propose", "Prices in cents", "--source", "code shop/orders.py",
             "--plain", "Totals never round wrongly for the owner")
    data = json.loads(repo.lae("check", "--json"))
    found = {(h["kind"], n) for h in data["ownerText"] for n in h["names"]}
    assert {("owner", "the owner's"), ("file", "cakekit.py"), ("package", "Crumbly"), ("brief", "brief"),
            ("owner", "The owner"), ("owner", "the owner")} <= found, found
    wheres = {h["where"].rsplit(" ", 1)[-1] for h in data["ownerText"]}
    assert not any("detail" in h["where"] for h in data["ownerText"]), "a health item's detail is technical"
    text = " ".join(n for _k, n in found)
    for fine in ("3.12", "requests", "/orders list", "outage"):
        assert fine not in text, fine
    out = repo.lae("check")
    assert "“you”" in out and "project guide" in out


def test_entry_points_say_who_starts_them(repo):
    """A part's "What people can do here" mixed commands, timed jobs and maintainers' scripts. Each entry point now
    says which it is: a command (or button) people use, a job that runs by itself, or a script maintainers run."""
    files = dict(STACKS["interactions.py"][0])
    files["scripts/backup.py"] = "import argparse\n\n\ndef main():\n    parser = argparse.ArgumentParser()\n"
    files["package.json"] = json.dumps({"name": "shop", "scripts": {"seed": "node seed.js"}})
    add(repo, files)
    found = {e["name"]: e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"]}
    assert found["/orders list"]["group"] == found["menu_next"]["group"] == "command"
    assert found["bake_reminder"]["group"] == "job"
    assert found["python scripts/backup.py"]["group"] == found["npm run seed"]["group"] == "script"
    text = repo.lae("map", "entrypoints")
    assert text.index("People use") < text.index("Runs by itself") < text.index("Maintainers run by hand")


def test_a_job_line_names_no_audience_and_the_page_knows_each_lines_kind(repo):
    """Jobs carried audience tags such as "(Staff)", though nobody uses a job: it runs by itself."""
    from lae.web.state import build
    add(repo, STACKS["interactions.py"][0])
    part_page(repo, "orders", ["bot/**"], can_do="- `/orders list` — shows today's orders (Staff)\n"
              "- every two hours — reminds the bakers to start the next batch (Staff)\n"
              "- `python scripts/backup.py` — copies the orders\n")
    out = repo.lae("check")
    assert "orders.md: 1 line for a job that runs by itself names who can use it" in out
    assert "don't end with who can use it" not in out and "doesn't end with who can use it" not in out
    lines = build(repo.store())["comps"]["orders"]["canDoLines"]
    assert [(line["group"], line["text"][:12]) for line in lines] == [
        ("command", "`/orders lis"), ("job", "every two ho"), ("script", "`python scri")]


def test_routes_under_a_mount_prefix_and_flask_commands_are_named_as_people_type_them(repo):
    """A Flask blueprint mounted at /auth and an Express router mounted at /api declare `/login` and `/articles`; a
    page that wrote the real addresses failed `lae check`, so trial agents wrote addresses that don't exist. Flask's own
    commands (`flask translate init`) weren't found, and a maintainer's `flask …` line was asked who can use it."""
    add(repo, {"app/auth/routes.py": "from app.auth import bp\n\n\n@bp.route('/login', methods=['GET', 'POST'])\n"
                                     "def login():\n    ...\n",
               "app/cli.py": "from flask import Blueprint\nbp = Blueprint('cli', __name__)\n\n\n@bp.cli.group()\n"
                             "def translate():\n    ...\n\n\n@translate.command()\ndef init():\n    ...\n",
               "server/articles.js": "router.get('/articles', list);\n"})
    found = {e["name"]: e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"]}
    assert {"GET/POST /login", "flask translate init", "GET /articles"} <= set(found), sorted(found)
    assert found["flask translate init"]["group"] == "script"
    part_page(repo, "site", ["app/**", "server/**"],
              can_do="- `GET/POST /auth/login` — signs someone in (Anyone)\n- `GET /api/articles` — lists the articles "
                     "(Anyone)\n- `flask translate init` — starts a new language\n")
    found = {e["name"]: e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"]}
    assert all(found[n]["named"] for n in ("GET/POST /login", "GET /articles", "flask translate init")), found
    out = repo.lae("check")
    assert "flask translate init" not in out, out


FLASK_MOUNTED = {
    "app/__init__.py": "from flask import Flask\n\n\ndef create_app():\n    app = Flask(__name__)\n"
                       "    from app.auth import bp as auth_bp\n    app.register_blueprint(auth_bp, url_prefix='/auth')\n"
                       "    from app.main import bp as main_bp\n    app.register_blueprint(main_bp)\n    return app\n",
    "app/auth/__init__.py": "from flask import Blueprint\nbp = Blueprint('auth', __name__)\n",
    "app/auth/routes.py": "from app.auth import bp\n\n\n@bp.route('/login')\ndef login():\n    ...\n",
    "app/main/__init__.py": "from flask import Blueprint\nbp = Blueprint('main', __name__)\n",
    "app/main/routes.py": "from app.main import bp\n\n\n@bp.route('/')\ndef index():\n    ...\n",
    "app/admin.py": "from flask import Blueprint\nbp = Blueprint('admin', __name__, url_prefix='/admin/')\n\n\n"
                    "@bp.route('/orders')\ndef orders():\n    ...\n"}
EXPRESS_MOUNTED = {
    "src/main.ts": "import express from 'express';\nimport routes from './routes';\nconst app = express();\n"
                   "app.use(routes);\napp.get('/', (req, res) => res.json({}));\n",
    "src/routes.ts": "import { Router } from 'express';\nimport articles from './articles/articles.controller';\n"
                     "import shop from './shop';\nconst api = Router().use(articles);\n"
                     "export default Router().use('/api', api).use('/shop', shop);\n",
    "src/articles/articles.controller.ts": "const router = Router();\nrouter.get('/articles', list);\nexport default router;\n",
    "src/shop.js": "const router = express.Router();\nrouter.post('/orders', save);\nmodule.exports = router;\n"}


@pytest.mark.parametrize("code, full", [
    (FLASK_MOUNTED, {"GET /auth/login", "GET /", "GET /admin/orders"}),
    (EXPRESS_MOUNTED, {"GET /api/articles", "POST /shop/orders", "GET /"})], ids=["Flask", "Express"])
def test_a_route_is_listed_at_the_address_its_mount_prefix_gives_it(repo, code, full):
    """Map trials: `lae map entrypoints` listed `/login` and `/articles` though people reach them at `/auth/login` and
    `/api/articles`; each agent had to find the prefix by hand. A page that wrote the short address still names it."""
    add(repo, code)
    found = {e["name"]: e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"] if e["kind"] == "route"}
    assert set(found) == full, sorted(found)
    part_page(repo, "site", ["app/**", "src/**"], can_do="- `GET /login` — signs someone in (Anyone)\n"
                                                         "- `GET /articles` — lists the articles (Anyone)\n")
    found = {e["name"]: e for e in json.loads(repo.lae("map", "entrypoints", "--json"))["entrypoints"]}
    assert found.get("GET /auth/login", found.get("GET /api/articles"))["named"]


def test_a_link_to_a_tutorial_isnt_a_secret_and_a_tests_file_counts_as_tests(tmp_path):
    """The survey called a README holding the link text "flask-mega-tutorial-part-i-hello-world" a secret (it holds
    "sk-mega-tutorial…"), and counted no tests in a project whose tests sit in one `tests.py`."""
    from lae import gitops
    assert not gitops.SECRET_TEXT.search("[the tutorial](https://example.com/flask-mega-tutorial-part-i-hello-world)")
    assert gitops.SECRET_TEXT.search("API_KEY=sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123")
    import re
    from lae import adopt
    import inspect
    pattern = re.search(r're\.search\(r"([^"]+)", f\)\]', inspect.getsource(adopt.survey)).group(1)
    assert re.search(pattern, "tests.py") and re.search(pattern, "app/tests/test_orders.py")
