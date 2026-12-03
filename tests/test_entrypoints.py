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


def part_page(repo, pid, paths, can_do="", does="Takes the day's orders and keeps them until pickup. Staff clear them."):
    meta = {"kind": "part", "id": pid, "title": pid.title(), "parent": None, "role": "internal", "summary": "Orders.",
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
