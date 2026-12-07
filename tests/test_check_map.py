"""`lae check`'s map rules (model.md §11): a hierarchy a person reads one level at a time, every connection labelled,
every file in exactly one leaf part, and flows that follow the map. Each case breaks one rule in a map that keeps
them all, and expects that rule's message, as an error or a warning."""

from __future__ import annotations

import pytest
import yaml

FILES = ["shop/templates/order.html", "shop/orders.py", "shop/app.py", "kitchen/list.py", "kitchen/pack.py"]
# id: (title, parent, role, paths, connections, key files)
MAP = {
    "ordering": ("Ordering", None, "internal", [], [], ""),
    "order-page": ("Order page", "ordering", "internal", ["shop/templates/**"],
                   [{"id": "order-server", "label": "sends orders to"}], "- shop/templates/order.html — the order form\n"),
    "order-server": ("Order server", "ordering", "internal", ["shop/orders.py", "shop/app.py"],
                     [{"id": "baking-list", "label": "adds orders to"},
                      {"id": "email-sender", "label": "emails the bakery through"}],
                     "- shop/orders.py — checks and saves an order\n- shop/app.py — starts the server\n"),
    "kitchen": ("Kitchen", None, "internal", [], [], ""),
    "baking-list": ("Baking list", "kitchen", "internal", ["kitchen/list.py"], [],
                    "- kitchen/list.py — keeps the day's cakes to bake\n"),
    "packing": ("Packing", "kitchen", "internal", ["kitchen/pack.py"],
                [{"id": "baking-list", "label": "reads the day's orders from"}], "- kitchen/pack.py — packs each order\n"),
    "email-sender": ("Email sender", None, "service", [], [], ""),
}
FLOW = """1. [order-page] Picks a cake and presses Order.
2. [order-server] Checks the pickup day is open.
   - if the day is closed → [order-page] Says so and offers the next open day.
3. [baking-list] Adds the cake to that day's list.
4. [order-server] Asks for the confirmation email.
5. [email-sender] Emails the bakery the order.
"""


# The fixture's parts at the top, by layer (map.md, Shape): the order pages are the way in, the kitchen what it does.
TOP_LAYERS = {"ordering": "entry", "kitchen": "logic"}


def write_part(repo, pid, title, parent, role, paths, depends_on, key_files, summary="Does one job for the shop.",
               layer=None):
    layer = TOP_LAYERS.get(pid) if layer is None and parent is None else layer
    meta = {"kind": "part", "id": pid, "title": title, "parent": parent, "role": role, "service": "",
            **({"layer": layer} if layer else {}),
            "summary": summary, "paths": paths, "depends_on": depends_on, "reviewed": {}}
    repo.write(f".lae/map/parts/{pid}.md", "---\n" + yaml.safe_dump(meta, sort_keys=False, allow_unicode=True) + "---\n"
               "## What it does\nIts one job for the shop.\n\n## How it works\n\n## Key files\n" + key_files + "\n## Watch out for\n")


def write_flow(repo, steps, fid="someone-orders-a-cake", kind="system"):
    meta = {"kind": "flow", "id": fid, "title": "Someone orders a cake", "type": kind, "parts": []}
    repo.write(f".lae/map/flows/{fid}.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## Steps\n" + steps
               + "\n## Notes\n")


def add_files(repo, *paths):
    for path in paths:
        repo.write(path, "# code\n")
    repo.git("add", *paths)


@pytest.fixture
def mapped(repo):
    """The fixture project with a map that keeps every rule: two areas of two parts each and an outside service."""
    add_files(repo, *FILES)
    for pid, spec in MAP.items():
        write_part(repo, pid, *spec)
    write_flow(repo, FLOW)
    return repo


def map_lines(repo, ok=True) -> list[str]:
    """`lae check`'s lines about the map: those naming map pages, and the map-wide ones."""
    out = repo.lae("check", ok=ok)
    return [line for line in out.splitlines() if ".lae/map/" in line or "at the top" in line
            or "belong to no part" in line or "claimed equally" in line]


def test_a_map_that_keeps_every_rule_gets_no_map_warnings(mapped):
    assert map_lines(mapped) == []


def part(repo, pid, **changes):
    title, parent, role, paths, deps, keys = MAP[pid]
    spec = {"title": title, "parent": parent, "role": role, "paths": paths, "depends_on": deps, "key_files": keys,
            **changes}
    write_part(repo, pid, **spec)


def many_parts(repo, n, parent="kitchen", prefix="station", layer=None):
    for i in range(n):
        add_files(repo, f"kitchen/{prefix}{i}.py")
        write_part(repo, f"{prefix}-{i}", f"Station {chr(65 + i)}", parent, "internal", [f"kitchen/{prefix}{i}.py"], [],
                   f"- kitchen/{prefix}{i}.py — runs station {i}\n", layer=layer)


def nested(repo, depth):
    parent = "packing"
    for i in range(depth):
        add_files(repo, f"kitchen/box{i}.py")
        write_part(repo, f"box-{i}", f"Box {i}", parent, "internal", [f"kitchen/box{i}.py"], [],
                   f"- kitchen/box{i}.py — box {i}\n")
        parent = f"box-{i}"
    part(repo, "packing", paths=[])


def two_children(repo, under):
    """A second part inside `under`, so a test of one rule doesn't also break the one-child rule."""
    add_files(repo, f"kitchen/{under}-extra.py")
    write_part(repo, f"{under}-extra", "Extra", under, "internal", [f"kitchen/{under}-extra.py"], [],
               f"- kitchen/{under}-extra.py — the rest\n")


CASES = [
    # Connections
    ("connection to a part that isn't there", "ERROR",
     lambda r: part(r, "packing", depends_on=[{"id": "nowhere", "label": "reads from"}]), "connects to `nowhere`, which isn't a part"),
    ("connection without a label", "warn",
     lambda r: part(r, "packing", depends_on=["baking-list"]), "its connection to baking-list has no label"),
    ("connection with a vague label", "warn",
     lambda r: part(r, "packing", depends_on=[{"id": "baking-list", "label": "uses"}]), "says only “uses”"),
    ("two connections the same way", "warn",
     lambda r: part(r, "packing", depends_on=[{"id": "baking-list", "label": "reads orders from"},
                                              {"id": "baking-list", "label": "marks orders packed in"}]),
     "connects to baking-list 2 times"),
    # The hierarchy
    ("a parent that isn't a part", "ERROR", lambda r: part(r, "packing", parent="nowhere"), "`parent: nowhere` isn't a part"),
    ("a part inside itself", "ERROR", lambda r: part(r, "kitchen", parent="packing"), "sits inside itself"),
    ("more than 12 parts in one place", "ERROR", lambda r: many_parts(r, 11), "13 parts sit directly inside it"),
    ("more than 9 parts in one place", "warn", lambda r: many_parts(r, 8), "10 parts sit directly inside it"),
    ("only one part in a place", "warn",
     lambda r: (part(r, "packing", parent="ordering"), part(r, "baking-list", depends_on=[])), "only one part (baking-list)"),
    ("more than 3 levels", "warn", lambda r: (nested(r, 2), two_children(r, "packing"), two_children(r, "box-0")),
     "box-1.md: it is 4 levels deep"),
    # Layers (map.md, Shape)
    ("a map whose top isn't sorted into layers", "warn",
     lambda r: (part(r, "ordering", layer=""), part(r, "kitchen", layer="")), "top level isn't sorted into layers"),
    ("a part at the top without a layer", "warn", lambda r: many_parts(r, 2, parent=None),
     "2 part(s) at the top have no `layer:` (station-0, station-1)"),
    ("a layer LAE doesn't know", "warn", lambda r: part(r, "kitchen", layer="backend"), "its layer `backend` isn't one LAE knows"),
    ("a layer on a part inside another", "warn", lambda r: part(r, "packing", layer="logic"),
     "only a part at the top takes `layer:`"),
    ("more than 6 parts at the top in one layer", "warn", lambda r: many_parts(r, 6, parent=None, layer="logic"),
     "7 parts sit at the top in the `logic` layer"),
    ("a big part with no parts inside", "warn",
     lambda r: (add_files(r, *[f"kitchen/pack/step{i}.py" for i in range(26)]),
                part(r, "packing", paths=["kitchen/pack.py", "kitchen/pack/**"])), "27 source files and no parts inside it"),
    # Names and summaries
    ("a role LAE doesn't know", "warn", lambda r: part(r, "packing", role="feature"),
     "role `feature` isn't one LAE knows"),
    ("a name of more than 4 words", "warn", lambda r: part(r, "packing", title="Packing the orders for pickup"), "has 5 words"),
    ("two parts side by side with one name", "warn", lambda r: part(r, "packing", title="Baking list"), "with the same name"),
    ("a bare generic name at the top", "warn", lambda r: part(r, "kitchen", title="Core"), "“Core” says nothing"),
    ("a plural generic name", "warn", lambda r: part(r, "kitchen", title="Helpers"), "“Helpers” says nothing"),
    ("a summary over 100 characters", "warn",
     lambda r: write_part(r, "packing", *MAP["packing"], summary="Packs " + "each order " * 10 + "for pickup."), "characters"),
    ("a summary that names a file", "warn",
     lambda r: write_part(r, "packing", *MAP["packing"], summary="Runs kitchen/pack.py each morning."), "its summary names a file"),
    # Files
    ("a leaf with files but no key files", "warn", lambda r: part(r, "packing", key_files=""),
     "1 source file isn't described under Key files (kitchen/pack.py)"),
    ("a key file without its role", "warn", lambda r: part(r, "order-server", key_files="- shop/orders.py — checks and saves an order\n- shop/app.py\n"),
     "lists `shop/app.py` without what it's responsible for"),
    ("a key file outside the part", "warn", lambda r: part(r, "packing", key_files="- kitchen/list.py — the list\n"),
     "`kitchen/list.py`, which isn't among this part's files"),
    ("a key file that doesn't exist", "warn", lambda r: part(r, "packing", key_files="- kitchen/gone.py — old code\n"),
     "`kitchen/gone.py`, which isn't in the project"),
    ("a key file git doesn't track yet", "warn",
     lambda r: (r.write("kitchen/boxes.py", "# code\n"),
                part(r, "packing", paths=["kitchen/pack.py", "kitchen/boxes.py"],
                     key_files="- kitchen/pack.py — packs each order\n- kitchen/boxes.py — the box sizes\n")),
     "`kitchen/boxes.py`, which git doesn't track yet"),
    ("files in no part", "warn", lambda r: add_files(r, "kitchen/oven.py", "kitchen/timer.py"),
     "2 file(s) belong to no part, new ones not added to git yet included (such as kitchen/oven.py"),
    ("files a parent claims that none of its parts do", "warn", lambda r: part(r, "kitchen", paths=["kitchen/**"])
     or add_files(r, "kitchen/oven.py"), "kitchen.md: 1 of its files belong to none of the parts inside it"),
    ("a file two parts claim equally", "warn", lambda r: part(r, "baking-list", paths=["kitchen/list.py", "kitchen/pack.py"]),
     "claimed equally by two parts' `paths:` (such as kitchen/pack.py"),
    # Flows
    ("a flow of two steps", "warn", lambda r: write_flow(r, "1. [order-page] Picks a cake.\n2. [order-server] Saves it.\n"),
     "it has 2 steps; a flow reads best in 3–12"),
    ("a flow of thirteen steps", "warn",
     lambda r: write_flow(r, "".join(f"{i}. [order-server] Step {i}.\n" for i in range(1, 14))), "it has 13 steps"),
    ("a step of more than 25 words", "warn",
     lambda r: write_flow(r, FLOW.replace("Picks a cake and presses Order.", "Picks " + "a cake " * 13 + "and presses Order.")),
     "step 1 has 30 words"),
    ("a branch with no condition", "warn",
     lambda r: write_flow(r, FLOW.replace("- if the day is closed →", "- if →")), "the branch after step 2 has no condition"),
    ("consecutive steps in parts the map doesn't connect", "warn",
     lambda r: write_flow(r, FLOW.replace("4. [order-server] Asks for the confirmation email.\n", "")),
     "steps 3 and 4 pass from baking-list to email-sender, but the map has no connection"),
]


@pytest.mark.parametrize("severity, breaks, expected", [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_each_map_rule_says_what_is_wrong_and_how_to_fix_it(mapped, severity, breaks, expected):
    breaks(mapped)
    lines = map_lines(mapped, ok=severity != "ERROR")
    hits = [line for line in lines if expected in line]
    assert hits and all(line.startswith(severity) for line in hits), lines


def test_the_ways_in_may_hold_many_groups_side_by_side(mapped):
    """A program's commands can come in 20 or more groups (one per first word), none connected to another: the way in holds
    them all, where any other part with more than 12 inside would be refused."""
    many_parts(mapped, 16, parent="ordering", prefix="group")
    lines = map_lines(mapped)
    assert not [line for line in lines if "ordering.md" in line and "sit directly inside it" in line], lines
    many_parts(mapped, 16, parent="ordering", prefix="more")
    assert any("ordering.md: 34 parts sit directly inside it" in line and line.startswith("warn") for line in map_lines(mapped))


def test_a_plan_naming_a_part_not_on_the_map_is_flagged(mapped):
    """A plan whose `parts:` named a part that didn't exist passed `lae check`, so it was linked to nothing."""
    mapped.lae("new", "plan", "--feature", "ORD")
    plan = mapped.root / ".lae/features/order-a-cake/plan.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("parts: []", "parts: [order-server, gift-wrapping]"), encoding="utf-8")
    lines = [line for line in mapped.lae("check").splitlines() if "plan.md" in line]
    assert len(lines) == 1 and lines[0].startswith("warn") and "`gift-wrapping`" in lines[0] and "order-server" not in lines[0]


def test_every_source_file_says_what_it_is_responsible_for(mapped):
    """The map reference asked for up to 5 Key files per part, so the owner's Files tab said "Not described yet" for
    half of a part's files. Every code file gets a line; a folder line covers a folder of similar files, and a package
    file that is empty or only re-exports needs none. Config, data, docs and pictures may be described but needn't be:
    the check had asked for lines for a JSON manifest, a requirements file and AGENTS.md."""
    import json
    add_files(mapped, "kitchen/oven.py", "kitchen/timer.py", "kitchen/migrations/0001_start.py",
              "kitchen/migrations/0002_boxes.py", "kitchen/migrations/0003_labels.py", "kitchen/logo.png",
              "kitchen/manifest.json", "kitchen/requirements-dev.txt", "kitchen/AGENTS.md")
    mapped.write("kitchen/__init__.py", '"""The kitchen."""\nfrom .pack import pack\n\n__all__ = ["pack"]\n')
    mapped.write("kitchen/bake", "#!/bin/sh\necho baking\n")
    mapped.git("add", "kitchen/__init__.py", "kitchen/bake")
    part(mapped, "packing", paths=["kitchen/pack.py", "kitchen/oven.py", "kitchen/timer.py", "kitchen/migrations/**",
                                   "kitchen/logo.png", "kitchen/__init__.py", "kitchen/manifest.json",
                                   "kitchen/requirements-dev.txt", "kitchen/AGENTS.md", "kitchen/bake"])
    line = [x for x in map_lines(mapped) if "packing.md" in x and "Key files" in x]
    assert len(line) == 1 and "6 source files aren't described under Key files" in line[0] and "lae map files packing" in line[0]
    assert "- kitchen/pack.py — packs each order" in line[0], "the section is replaced whole, so the hint shows what's there"
    files = {f["path"]: f for f in json.loads(mapped.lae("map", "files", "packing", "--json"))["files"]}
    assert {p for p, f in files.items() if f["status"] == "undescribed"} == {
        "kitchen/oven.py", "kitchen/timer.py", "kitchen/bake", "kitchen/migrations/0001_start.py",
        "kitchen/migrations/0002_boxes.py", "kitchen/migrations/0003_labels.py"}
    assert files["kitchen/pack.py"]["role"] == "packs each order"
    assert files["kitchen/__init__.py"]["status"] == "package file"
    assert {files[f]["status"] for f in ("kitchen/logo.png", "kitchen/manifest.json", "kitchen/requirements-dev.txt",
                                         "kitchen/AGENTS.md")} == {"not code"}
    out = mapped.lae("map", "section", "packing", "Key files", "--text",
                     "- kitchen/pack.py — packs each order\n- kitchen/oven.py — keeps the oven's schedule\n"
                     "- kitchen/timer.py — rings when a batch is done\n- kitchen/bake — bakes from the command line\n"
                     "- kitchen/migrations/ — changes to the saved orders, one per release")
    assert "replaced Key files: 5 lines, was 1" in out
    assert not [x for x in map_lines(mapped) if "packing.md" in x and "Key files" in x]
    mapped.write("kitchen/__init__.py", "def start():\n    return 'open'\n")
    assert "1 source file isn't described under Key files (kitchen/__init__.py)" in mapped.lae("check"), \
        "a package file that does something is described like any other"


def test_a_folder_line_describes_similar_files_not_a_whole_part(mapped):
    """One folder line covering all of a part's code counted as describing every file. Outside support parts a folder
    line covers a folder of at least 3 files of one kind that isn't the whole part."""
    import json
    add_files(mapped, "kitchen/oven.py", "kitchen/timer.py")
    part(mapped, "packing", paths=["kitchen/pack.py", "kitchen/oven.py", "kitchen/timer.py"],
         key_files="- kitchen/ — everything the kitchen does\n")
    files = json.loads(mapped.lae("map", "files", "packing", "--json"))["files"]
    assert {f["status"] for f in files} == {"undescribed"}
    add_files(mapped, "tests_kitchen/test_a.py", "tests_kitchen/test_b.py")
    write_part(mapped, "kitchen-tests", "Kitchen tests", None, "support", ["tests_kitchen/**"], [],
               "- tests_kitchen/ — checks the kitchen\n")
    tests = json.loads(mapped.lae("map", "files", "kitchen-tests", "--json"))["files"]
    assert {f["status"] for f in tests} == {"described"}, "a support part may describe by folder"


def test_the_whole_job_of_describing_files_is_one_call_and_asks_git_once(mapped, monkeypatch):
    """`lae map files <id>` took about 6 seconds a part on an 86-part map: each part's globs listed git's files again.
    `--undescribed` shows every part with files to describe, and git is asked for its file list once."""
    import json
    import lae.paths
    add_files(mapped, "kitchen/oven.py")
    part(mapped, "packing", paths=["kitchen/pack.py", "kitchen/oven.py"])
    calls = []
    real = lae.paths.git
    monkeypatch.setattr(lae.paths, "git", lambda root, *args, **kw: calls.append(args) or real(root, *args, **kw))
    import lae.gitops
    monkeypatch.setattr(lae.gitops, "git", lae.paths.git)
    found = json.loads(mapped.lae("map", "files", "--undescribed", "--json"))["parts"]
    assert [(p["part"], p["undescribed"]) for p in found] == [("packing", ["kitchen/oven.py"])]
    assert sum(1 for args in calls if args[:1] == ("ls-files",)) == 1, calls
    assert "packing: 1 of 2 code files" in mapped.lae("map", "files", "--undescribed")


def test_stamping_names_the_parts_that_were_reviewed(mapped):
    """`lae map stamp` took one id or --all, and reworking the map said --all, which marks parts nobody reviewed."""
    mapped.write("kitchen/pack.py", "# packs differently\n")
    mapped.write("kitchen/list.py", "# lists differently\n")
    mapped.git("commit", "-qam", "kitchen changes")
    assert "Stamped: baking-list, packing" in mapped.lae("map", "stamp", "packing", "baking-list")
    status = mapped.lae("map", "status")
    assert "packing:" not in status and "baking-list:" not in status
    assert "kitchen: may be out of date" in status, "a part nobody named stays unreviewed"
    assert "No part `nowhere`" in mapped.lae("map", "stamp", "packing", "nowhere", ok=False)


def test_the_most_specific_glob_owns_a_file_two_parts_claim(mapped):
    """An area claiming its whole folder doesn't take files from the parts inside it."""
    from lae.mapping import owners
    part(mapped, "kitchen", paths=["kitchen/**"])
    part(mapped, "packing", paths=["kitchen/*.py"])
    claimed = owners(mapped.store())
    assert claimed["kitchen/list.py"] == ["baking-list"], "an exact path beats any pattern"
    assert claimed["kitchen/pack.py"] == ["packing"], "a pattern with more fixed characters beats a wider one"
    add_files(mapped, "kitchen/oven/fire.txt")
    assert owners(mapped.store())["kitchen/oven/fire.txt"] == ["kitchen"]


def test_a_part_is_created_only_inside_a_part_that_exists(repo):
    """A misspelt `--parent` made a part that hung from nothing, so the map showed it nowhere."""
    assert "No part `ordring`" in repo.lae("new", "part", "Order page", "--parent", "ordring", ok=False)
    assert not (repo.root / ".lae/map/parts/order-page.md").exists()
    repo.lae("new", "part", "Ordering")
    assert "Key files" in repo.lae("new", "part", "Order page", "--parent", "ordering")


def test_a_name_that_only_looks_generic_is_left_alone(mapped):
    """A real-use trial's project had a component named Helper: "helper" was on the generic list, so a real
    component's name was flagged."""
    part(mapped, "kitchen", title="Helper")
    assert not [line for line in map_lines(mapped) if "says nothing" in line]


def test_pictures_and_support_parts_dont_count_toward_a_parts_size(mapped):
    """In a real-use trial the leaf-size rule counted dozens of images and hundreds of tests like code, which forced a
    third of the project's map into test parts. Only source files count, and a support part (tests, docs, assets, tooling) is exempt."""
    add_files(mapped, *[f"kitchen/pictures/cake{i}.png" for i in range(30)], *[f"tests/test_{i}.py" for i in range(30)])
    part(mapped, "packing", paths=["kitchen/pack.py", "kitchen/pictures/**"])
    write_part(mapped, "tests", "Tests", None, "support", ["tests/**"], [], "- tests/ — checks every area\n")
    assert not [line for line in map_lines(mapped) if "no parts inside it" in line]
    add_files(mapped, *[f"kitchen/pack/step{i}.py" for i in range(26)])
    part(mapped, "packing", paths=["kitchen/pack.py", "kitchen/pack/**", "kitchen/pictures/**"])
    assert [line for line in map_lines(mapped) if "27 source files and no parts inside it" in line]


def test_support_and_outside_parts_sit_at_the_top_beside_six_in_a_lane(mapped):
    """Tests and outside services take their layer from their role and don't count toward a lane's six."""
    many_parts(mapped, 5, parent=None, layer="logic")
    write_part(mapped, "tests", "Tests", None, "support", [], [], "")
    write_part(mapped, "payments", "Payments", None, "service", [], [], "")
    assert not [line for line in map_lines(mapped) if "at the top" in line]


def test_a_missing_label_is_asked_for_in_words_that_fit_the_part(mapped):
    """The hint said `label: <saves orders in>` for every connection, an email service included."""
    part(mapped, "order-server", depends_on=[{"id": "baking-list", "label": "adds orders to"}, "email-sender"])
    hint = next(line for line in map_lines(mapped) if "no label" in line)
    assert "saves orders in" not in hint and "Email sender" in hint


@pytest.mark.parametrize("role, says, not_says", [
    ("service", "`service:`", "Key files"),
    ("support", "Key files", "`service:`"),
])
def test_new_part_says_what_to_fill_in_for_its_role(repo, role, says, not_says):
    """After `lae new part --role service` the agent was told to fill in paths and Key files, which a service has none of."""
    out = repo.lae("new", "part", "Email sender", "--role", role)
    assert says in out and not_says not in out


def test_new_part_refuses_a_role_lae_doesnt_know_and_takes_an_id(repo):
    """Old maps used feature/data/core/interface: `--role` took any word, and the page drew such a part as a plain one."""
    out = repo.lae("new", "part", "Order page", "--role", "interface", ok=False)
    assert "internal, service, planned or support" in out
    assert not list((repo.root / ".lae/map/parts").glob("*.md"))
    repo.lae("new", "part", "Order page", "--id", "web-order-page")
    assert (repo.root / ".lae/map/parts/web-order-page.md").is_file()
    assert "lowercase" in repo.lae("new", "part", "Another", "--id", "Bad Id", ok=False)


def test_a_bare_file_name_claims_the_file_at_the_top_only(mapped):
    """`main.py` in one part's `paths:` claimed every main.py in the project, so files no part owns looked covered.
    A name pattern without a folder (`*.png`) still matches in every folder, and `*` crosses folders."""
    from lae.mapping import coverage, owners
    add_files(mapped, "main.py", "kitchen/oven/main.py", "assets/cake.png", "kitchen/oven/deep/fire.py")
    write_part(mapped, "start", "Start", "ordering", "internal", ["main.py", "*.png"], [], "- main.py — starts the shop\n")
    part(mapped, "packing", paths=["kitchen/pack.py", "kitchen/oven/*"])
    claimed = owners(mapped.store())
    assert claimed["main.py"] == ["start"] and claimed["assets/cake.png"] == ["start"]
    assert claimed["kitchen/oven/main.py"] == ["packing"] and claimed["kitchen/oven/deep/fire.py"] == ["packing"]
    part(mapped, "packing")
    assert "kitchen/oven/main.py" in coverage(mapped.store())


def test_of_two_equally_specific_globs_the_part_further_inside_owns_the_file(mapped):
    """An area and a part inside it both writing `kitchen/**` was reported as a tie; the part inside is more specific."""
    from lae.mapping import owners
    part(mapped, "kitchen", paths=["kitchen/**"])
    part(mapped, "baking-list", paths=["kitchen/**"])
    part(mapped, "packing", paths=["kitchen/pack.py"])
    claimed = owners(mapped.store())
    assert claimed["kitchen/list.py"] == ["baking-list"] and claimed["kitchen/pack.py"] == ["packing"]
    assert not [line for line in map_lines(mapped) if "claimed equally" in line]


def test_a_change_flags_the_page_of_the_part_that_owns_the_file_not_its_area(mapped):
    """A 5-file change flagged 12 pages: every area around the parts, and parts whose globs reach a file a more
    specific part owns. A page now follows the files its part owns."""
    mapped.git("add", "-A")
    mapped.git("commit", "-qm", "the map")
    mapped.lae("map", "stamp", "--all")
    assert "ordering" not in mapped.lae("map", "status")
    mapped.write("shop/orders.py", "# changed\n")
    mapped.git("commit", "-qam", "change the order code")
    status = mapped.lae("map", "status")
    assert "order-server: may be out of date" in status and "ordering" not in status and "kitchen" not in status


def test_renaming_a_part_updates_every_record_that_names_it_and_leaves_history(mapped):
    """Splitting and promoting parts while keeping ids stable meant hand-editing every page, flow and feature that
    named the old id. `lae map rename` updates the live records; log entries keep the old id, which the part keeps as
    an alias, and an approved flow version stays as it was approved."""
    from conftest import SESSION, new_log, set_log
    from lae.records import load
    feature = mapped.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("parts: []", "parts: [order-server]")
                       .replace("- source: agent\n- check:\n    1. Place",
                                "- source: agent\n- parts: order-server, order-page\n- check:\n    1. Place"),
                       encoding="utf-8")
    log = new_log(mapped, "Order emails")
    set_log(mapped, log, parts=["order-server"])
    mapped.lae("freeze", "someone-orders-a-cake", "flow", "--by", "owner", *SESSION)
    version = next((mapped.root / ".lae/map/flows/versions").glob("*.md")).read_text(encoding="utf-8")
    out = mapped.lae("map", "rename", "order-server", "orders-api", "--title", "Orders API")
    store = mapped.store()
    new = load(mapped.root / ".lae/map/parts/orders-api.md")
    assert not (mapped.root / ".lae/map/parts/order-server.md").exists()
    assert new.meta["id"] == "orders-api" and new.meta["title"] == "Orders API" and new.meta["aliases"] == ["order-server"]
    page = load(mapped.root / ".lae/map/parts/order-page.md")
    assert page.meta["depends_on"] == [{"id": "orders-api", "label": "sends orders to"}]
    flow = load(mapped.root / ".lae/map/flows/someone-orders-a-cake.md").section("Steps")
    assert "[orders-api] Checks the pickup day" in flow and "[order-server]" not in flow
    f = next(x for x in store.features if x.key == "ORD")
    assert f.doc.meta["parts"] == ["orders-api"]
    assert next(b for b in f.reqs() if b.id == "ORD-2").items("parts") == ["orders-api", "order-page"]
    assert store.find_doc(log).meta["parts"] == ["order-server"], "a log entry is history"
    assert next((mapped.root / ".lae/map/flows/versions").glob("*.md")).read_text(encoding="utf-8") == version
    assert "order-server" in out and map_lines(mapped) == []
    assert "already" in mapped.lae("map", "rename", "orders-api", "order-page", ok=False)
    # The old id still leads to orders-api (the log entry names it), so no other part may take it: a new part called
    # `order-server` was accepted, and work logged against it showed on orders-api.
    assert "orders-api" in mapped.lae("new", "part", "Order server", "--id", "order-server", ok=False)
    assert "orders-api" in mapped.lae("map", "rename", "order-page", "order-server", ok=False)
    assert not (mapped.root / ".lae/map/parts/order-server.md").exists()
    mapped.lae("map", "rename", "orders-api", "order-server")  # the part itself may take its old id back


def test_a_procedures_tags_name_people_and_tools_so_renaming_a_part_leaves_them(mapped):
    """`lae map rename` rewrote a tag inside a documented procedure, whose tags name people and tools, not parts; and
    `lae map remove` counted such a tag as naming the part."""
    write_flow(mapped, "1. [baking-list] Sam prints the day's list.\n2. [label-printer] Prints a label per box.\n",
               fid="the-bakery-packs-the-morning-orders", kind="procedure")
    procedure = mapped.root / ".lae/map/flows/the-bakery-packs-the-morning-orders.md"
    before = procedure.read_text(encoding="utf-8")
    out = mapped.lae("map", "rename", "baking-list", "bake-list")
    assert procedure.read_text(encoding="utf-8") == before and "the-bakery-packs" not in out
    write_part(mapped, "label-printer", "Label printer", "kitchen", "planned", [], [], "")
    mapped.lae("map", "remove", "label-printer")


def test_a_part_cannot_take_a_word_the_maps_addresses_use(mapped):
    """A part with the id `files` had the address of the map's Files tab (`#/map/files`); `flows` and `root` likewise."""
    for word in ("root", "files", "flows", "part"):
        assert f"`{word}`" in mapped.lae("new", "part", word.title(), ok=False)  # the id comes from the title
        assert f"`{word}`" in mapped.lae("new", "part", "Spare", "--id", word, ok=False)
        assert f"`{word}`" in mapped.lae("map", "rename", "packing", word, ok=False)
        assert not (mapped.root / f".lae/map/parts/{word}.md").exists()


def test_a_part_is_removed_only_once_nothing_names_it(mapped):
    out = mapped.lae("map", "remove", "baking-list", ok=False)
    assert "packing.md" in out and "order-server.md" in out and "someone-orders-a-cake.md" in out
    assert (mapped.root / ".lae/map/parts/baking-list.md").is_file()
    mapped.lae("map", "remove", "email-sender", ok=False)
    write_part(mapped, "spare", "Spare", "kitchen", "planned", [], [], "")
    mapped.lae("map", "remove", "spare")
    assert not (mapped.root / ".lae/map/parts/spare.md").exists()


def test_the_codes_imports_give_its_layers_and_the_missing_connections(repo):
    """`lae map imports` reads the layers from the code alone (map.md, Shape): each folder below every folder that
    imports it, through relative and absolute Python imports and relative JavaScript ones, with the outside services
    each talks to. With `--parts`, the imports the map has no connection for, and a connection that runs up the lanes."""
    import json
    code = {
        "shop/__init__.py": "", "shop/routes/__init__.py": "",
        "shop/routes/orders.py": "from ..features import ordering\nfrom shop.features.pricing import price\n",
        "shop/features/__init__.py": "", "shop/features/ordering.py": "from . import pricing\nfrom shop.store import db\n",
        "shop/features/pricing.py": "from shop.rules import tax\n",
        "shop/store/__init__.py": "", "shop/store/db.py": "import sqlite3\nimport stripe\n",
        "shop/rules/__init__.py": "", "shop/rules/tax.py": "RATE = 0.2\n",
        "web/app.js": "import { order } from './api.js';\n", "web/api.js": "const x = require('../lib/util');\nimport axios from 'axios';\n",
        "lib/util.js": "export const y = 1;\n",
    }
    for path, text in code.items():
        repo.write(path, text)
    repo.git("add", *code)
    report = json.loads(repo.lae("map", "imports", "--json"))
    layer = {u: i for i, row in enumerate(report["layers"]) for u in row}
    assert layer["shop/routes"] < layer["shop/features"] < layer["shop/store"], report["layers"]
    assert layer["shop/features"] < layer["shop/rules"], report["layers"]
    assert report["folders"]["shop/store"]["services"] == ["Stripe", "a database file"], report["folders"]["shop/store"]
    assert report["folders"]["shop/routes"]["imports"] == {"shop/features": 2}, report["folders"]["shop/routes"]
    assert report["folders"]["web"]["imports"] == {"lib": 1} and report["folders"]["web"]["services"] == ["the web (HTTP)"]
    # The map: routes and store at the top; the routes' connection to the store is missing, and the store's back up to
    # the routes runs the wrong way.
    for pid, title, layer_, paths, deps in (("routes", "Order pages", "entry", ["shop/routes/**"], []),
                                            ("features", "Ordering", "logic", ["shop/features/**", "shop/rules/**"], []),
                                            ("store", "Saved orders", "data", ["shop/store/**", "shop/__init__.py"],
                                             [{"id": "routes", "label": "tells about new orders"}]),
                                            ("site", "Web pages", "entry", ["web/**", "lib/**"], [])):
        write_part(repo, pid, title, None, "internal", paths, deps, "", layer=layer_)
    parts = json.loads(repo.lae("map", "imports", "--parts", "--json"))
    assert {(m["from"], m["to"]) for m in parts["missing"]} == {("routes", "features"), ("features", "store")}, parts["missing"]
    assert [(u["from"], u["to"]) for u in parts["upward"]] == [("store", "routes")], parts["upward"]
    assert parts["services"]["store"] == ["Stripe", "a database file"], parts["services"]


def test_a_label_the_map_cant_draw_is_flagged_and_a_person_may_come_back_through_a_way_in(mapped):
    """A trial agent's 8-word label showed as "uses" on the map with no word from `lae check`; and a flow where the
    customer opens the link an email sent them warned of a missing connection no code could have."""
    write_part(mapped, "packing", "Packing", "kitchen", "internal", ["kitchen/pack.py"],
               [{"id": "baking-list", "label": "reads the orders for the day from the list"}], "- kitchen/pack.py — packs each order\n")
    write_flow(mapped, "1. [packing] Packs the order.\n2. [order-page] The customer opens the pickup link.\n"
                       "3. [packing] Packs another.\n", fid="pickup")
    out = mapped.lae("check")
    assert "its connection to baking-list says “reads the orders for the day from the list”, too long" in out, out
    assert "steps 1 and 2 pass" not in out, "a person comes back through a way in; nothing in the code hands it over"
    assert "steps 2 and 3 pass from order-page to packing" in out, "a hand-off in code still needs its connection"


FACTORY = {
    "app/__init__.py": "from flask_sqlalchemy import SQLAlchemy\ndb = SQLAlchemy()\nfrom app.main import bp\nfrom app import models\n",
    "app/models.py": "from app import db\n",
    "app/main/__init__.py": "from flask import Blueprint\nbp = Blueprint('main', __name__)\nfrom app.main import routes\n",
    "app/main/routes.py": "from app import db\nfrom app.models import Post\nfrom app.main import bp\n",
}
TYPES = {
    "src/routes/article.ts": "import { User } from '../users/user.model';\nimport { find } from '../users/find';\n",
    "src/users/user.model.ts": "import { Article } from '../routes/article.model';\nexport interface User { name: string }\n",
    "src/users/find.ts": "import type { Article } from '../routes/article';\nexport const find = () => 1;\n",
    "src/routes/article.model.ts": "export interface Article { title: string }\n",
}


@pytest.mark.parametrize("code, above, below", [(FACTORY, "app/main/routes.py", "app/__init__.py"),
                                               (TYPES, "src/routes/article.ts", "src/users/find.ts")],
                         ids=["a Flask app factory", "TypeScript types"])
def test_an_app_factory_and_imports_for_types_dont_fold_the_layers_together(repo, code, above, below):
    """A Flask app factory imports its blueprints to register them while they import `db` from it, and TypeScript
    files import each other's interfaces: either made one loop of the whole project, so `lae map imports` gave no
    layers."""
    import json
    for path, text in code.items():
        repo.write(path, text)
    repo.git("add", *code)
    report = json.loads(repo.lae("map", "imports", "--json"))
    layer = {u: i for i, row in enumerate(report["layers"]) for u in row}
    assert not report["loops"], report["loops"]
    assert layer[above] < layer[below], report["layers"]


def test_a_folder_loop_names_the_few_files_that_make_it(repo):
    """Express trial: a database seed script inside `src/prisma` imports the app's services, which import the
    database client beside it, so `lae map imports` said the two folders import each other and left the agent to
    work out why. The report names the script that alone pulls the folder in."""
    import json
    code = {"src/app/routes.ts": "import { save } from './service';\nimport { all } from './admin';\nimport { u } from '../lib/util';\nexport const r = save;\n",
            "src/app/service.ts": "import { db } from '../prisma/client';\nexport const save = () => db;\n",
            "src/app/admin.ts": "import { db } from '../prisma/client';\nexport const all = () => db;\n",
            "src/prisma/client.ts": "export const db = 1;\n",
            "src/prisma/seed.ts": "import { save } from '../app/service';\nsave();\n",
            "src/lib/util.ts": "export const u = 1;\n"}
    for path, text in code.items():
        repo.write(path, text)
    repo.git("add", *code)
    report = json.loads(repo.lae("map", "imports", "--json"))
    assert report["loops"] == [["src/app", "src/prisma"]], report["loops"]
    assert report["scripts"] == [{"files": ["src/prisma/seed.ts"], "freed": ["src/prisma"]}], report["scripts"]
    assert "src/prisma is in it only through src/prisma/seed.ts, which nothing imports" in repo.lae("map", "imports")

