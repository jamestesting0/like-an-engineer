"""`lae check` (model.md §17): errors that make records untrustworthy, warnings worth fixing."""

from __future__ import annotations

import json

import re

from . import gitops, ids
from .mapping import flow_recovery, flow_steps
from .paths import LaeError, git
from .views import plural
from .records import load
from .statements import body_hash
from .status import parse_confirmation
from .store import CHANNELS, LOG_TYPES, OUTCOMES, STAGES, Store, listed
from .studies import lint as lint_studies

CONFLICT = re.compile(r"^(<<<<<<<|=======|>>>>>>>)( |$)", re.M)


def run(store: Store, full: bool = False) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    root = store.p.root
    lae = store.lae

    ignored = gitops.git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--", ".lae", check=False).split()
    if ignored:
        errors.append("Git ignores these records, so they'd never be saved: " + ", ".join(ignored[:8]) +
                      (" and more" if len(ignored) > 8 else "") + ". Run `lae init` to repair (it adds .lae/.gitignore).")

    for path in sorted(lae.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        if CONFLICT.search(text):
            errors.append(f"{store.p.rel(path)}: two lines of work both changed this record and git couldn't combine them; "
                          "open the file, keep the right text between the <<<<<<< and >>>>>>> markers, and remove the markers.")
            continue
        try:
            load(path)
        except LaeError as e:
            errors.append(str(e))
    if errors:
        return errors, warnings

    people = set(store.people()) | {"owner", "agent", "team", "unknown"}
    from .store import is_client
    if store.project_doc.meta.get("built_for") == "client" and not any(is_client(p) for p in store.people().values()):
        errors.append(".lae/project.md: the project is built for a client, but nobody under `people:` has `role: client`, "
                      "so the web app shows the client's questions and answers as the owner's. Give the client "
                      "`role: client` (their business goes in `org:`).")
    seen_ids: dict[str, str] = {}

    def note_id(item_id: str, where: str) -> None:
        if item_id in seen_ids and seen_ids[item_id] != where:
            errors.append(f"{item_id} is used twice ({seen_ids[item_id]} and {where}); renumber one with `lae next`.")
        seen_ids.setdefault(item_id, where)

    keys = {}
    _engine = []

    def engine():
        if not _engine:
            from .status import Engine
            _engine.append(Engine(store))
        return _engine[0]
    for f in store.features:
        where = store.p.rel(f.doc.path)
        if f.key in keys:
            errors.append(f"The key {f.key} is used by two features ({keys[f.key]} and {where}).")
        keys[f.key] = where
        if f.stage not in STAGES:
            errors.append(f"{where}: unknown stage `{f.stage}`.")
        for b in f.reqs():
            note_id(b.id, where)
            parts = ids.split_keyed(b.id)
            if not parts or parts[0] != f.key or parts[1]:
                errors.append(f"{where}: requirement {b.id} doesn't match the feature key {f.key}.")
            if b.get("agreement") not in ("draft", "agreed", "changed", "later", "dropped", None, ""):
                errors.append(f"{where}: {b.id} has an unknown agreement `{b.get('agreement')}`.")
            if b.get("agreement") == "agreed" and not b.get("source"):
                errors.append(f"{where}: {b.id} is agreed but has no source.")
            if not b.items("check"):
                warnings.append(f"{b.id} has no check steps.")
            for line in b.items("confirmations"):
                c = parse_confirmation(line)
                if not c:
                    errors.append(f"{where}: {b.id} has a confirmation that doesn't follow the grammar: {line}")
                    continue
                if c.person not in people:
                    errors.append(f"{where}: {b.id} confirmation by `{c.person}`, who isn't in project.md.")
                if c.via not in CHANNELS:
                    errors.append(f"{where}: {b.id} confirmation via unknown channel `{c.via}`.")
                if c.works and not c.retracted and not engine().made_by_lae(f, b.id, c):
                    errors.append(f"{where}: {b.id} has an \"it works\" that LAE didn't write: no web-app save added it and "
                                  "no statement was recorded for it, so it counts as reported, not confirmed. If the person "
                                  f"said it, record it with `lae confirm {b.id} works --by … --via …`; otherwise remove the line.")
        for q in f.questions():
            note_id(q.id, where)
            if q.get("status") == "open" and not q.items("options"):
                warnings.append(f"{q.id} has no options or recommendation.")
            if q.get("for") and q.get("for") not in people:
                errors.append(f"{where}: {q.id} is for `{q.get('for')}`, who isn't in project.md.")
        for kind in ("spec", "plan"):
            for v in f.versions(kind):
                if body_hash(v) != v.meta.get("sha256"):
                    errors.append(f"{store.p.rel(v.path)}: an agreed version was edited. Agreed versions never change; "
                                  "restore it from git and record changes as a new version.")
    for plan in store.plans():
        where = store.p.rel(plan.path)
        for b in plan.blocks():
            note_id(b.id, where)

    receipt_ids = {r["id"] for r in store.receipts}
    # `lae verify` keeps each run's output in local state beside its receipt: output with no receipt means the receipt
    # was deleted by hand (S14: a failed live check's receipt removed). A run that failed is evidence too.
    outputs = sorted((store.p.local / "evidence").glob("EV-*.txt")) if (store.p.local / "evidence").is_dir() else []
    gone = [o.stem for o in outputs if o.stem not in receipt_ids]
    if gone:
        # One that git has seen (another branch, an undo, a rewind) isn't lost; only one that never reached git is.
        seen = git(store.p.root, "log", "--all", "--reflog", "--format=", "--name-only", "--", ".lae/evidence", check=False)
        gone = [g for g in gone if f"/{g}.json" not in seen]
    lost_file = store.lae / "evidence" / "lost.json"
    known_lost = {x["id"]: x for x in json.loads(lost_file.read_text(encoding="utf-8"))} if lost_file.is_file() else {}
    for x in known_lost.values():
        warnings.append(f"{x['id']}: a test run's receipt is recorded as lost ({x.get('why')}).")
    gone = [g for g in gone if g not in known_lost]
    if gone:
        errors.append(f"{plural(len(gone), 'test run')} lost {'its' if len(gone) == 1 else 'their'} receipt "
                      f"({', '.join(gone[:5])}): receipts are evidence, a failed run too. Put {'it' if len(gone) == 1 else 'them'} "
                      "back with `git checkout -- .lae/evidence` if committed; never delete one. If it can't be found, run "
                      "the check again for new evidence, tell the owner, and record what happened with `lae receipt lost "
                      "<EV-ID> --why \"<what happened>\"` (it is then listed as lost, not as an error).")
    for r in store.receipts:
        if str(r.get("cwd", ".")).startswith(("/", "..")):
            errors.append(f"{r['id']}: the receipt's folder leaves the project.")
    for d in store.log:
        where = store.p.rel(d.path)
        m = d.meta
        note_id(m.get("id", where), where)
        for t in m.get("type") or []:
            if t not in LOG_TYPES and not str(t).startswith("x-"):
                warnings.append(f"{where}: unknown type `{t}` (project-defined types start with x-).")
        if m.get("outcome") not in OUTCOMES:
            errors.append(f"{where}: unknown outcome `{m.get('outcome')}`.")
        if m.get("outcome") == "in-progress" and m.get("stamp"):
            errors.append(f"{where}: an in-progress entry carries a checkpoint stamp.")
        for ev in m.get("evidence") or []:
            if ev not in receipt_ids:
                errors.append(f"{where}: cites evidence {ev}, which has no receipt.")
            else:
                r = store.receipt(ev)
                if r["exit"] != 0 and not r.get("unrun") and any(x in (m.get("checked") or []) for x in r.get("covers", {})):
                    errors.append(f"{where}: cites {ev} as a check, but that run failed.")
                if not r.get("runner") or not r.get("tests"):
                    warnings.append(f"{where}: {ev} isn't from a recognised test runner, so it counts as a report, not evidence.")
        if m.get("outcome") in ("done", "partial") and m.get("checked") and not m.get("stamp"):
            warnings.append(f"{m.get('id')} is finished but not saved as a checkpoint (`lae checkpoint {m.get('id')}`).")
    for d in store.decisions:
        proposed = d.meta.get("status") == "proposed" and not d.meta.get("decided_by")  # nobody's yes yet
        if d.meta.get("decided_by") not in people | {"found"} and not proposed:  # "found": already in the code (`--found`)
            errors.append(f"{store.p.rel(d.path)}: decided by `{d.meta.get('decided_by')}`, who isn't in project.md.")
    # Everything that links work to a feature matches on the folder name, so a key or a typo silently unlinks it.
    slug_of_key = {f.key: f.slug for f in store.features}
    for d in [*store.log, *store.decisions]:
        bad = [ref for ref in listed(d.meta.get("features")) if ref not in slug_of_key.values() and ref not in slug_of_key]
        if bad:
            fixes = [f"{ref} → {slug_of_key[ref]}" for ref in bad if ref in slug_of_key]
            errors.append(f"{store.p.rel(d.path)}: `features:` takes a list of feature folder names (`lae list features`), "
                          f"not {', '.join(bad)}" + (f"; `lae check --fix` changes {', '.join(fixes)}" if fixes else "") + ".")
    for d in store.reports:
        if not d.meta.get("sent"):
            errors.append(f"{store.p.rel(d.path)}: has no `sent:` date, so LAE can't tell when this update went out and puts "
                          "it after every dated one; add when it was sent, such as `sent: '2026-12-01T10:00:00+01:00'`.")
    part_ids = {p.meta.get("id") for p in store.parts}
    for flow in store.flows:
        where = store.p.rel(flow.path)
        procedure = flow.meta.get("type") == "procedure"
        tag, example = ("person or tool", "Sam") if procedure else ("part", "part-id")
        steps, branches, unread = flow_steps(flow.section("Steps"))
        if not procedure:
            warnings.extend(f"{where}: {problem}" for problem in flow_recovery(flow, len(steps))[1])
        if not steps:
            warnings.append(f"{where}: has no steps yet, so its diagram is empty; write `1. [{example}] what happens`.")
        untagged = [str(i + 1) for i, x in enumerate(steps) if not x["c"]]
        if untagged:
            many = len(untagged) > 1
            warnings.append(f"{where}: step{'s' if many else ''} {', '.join(untagged)} {'have' if many else 'has'} no [{tag}] tag, so the "
                            f"diagram puts {'them' if many else 'it'} in a row of {'their' if many else 'its'} own; "
                            f"write `1. [{example}] what happens`.")
        empty = [str(i + 1) for i, x in enumerate(steps) if not x["t"]]
        if empty:
            warnings.append(f"{where}: step{'s' if len(empty) > 1 else ''} {', '.join(empty)} {'say' if len(empty) > 1 else 'says'} "
                            "nothing, so the box is blank.")
        for b in branches:
            if b["back"] is not None and not 1 <= b["back"] <= b["after"] + 1:
                warnings.append(f"{where}: the branch after step {b['after'] + 1} goes back to step {b['back']}, which "
                                "isn't an earlier step; name the step it loops back to.")
            elif b["back"] is None and not b["c"]:
                warnings.append(f"{where}: the branch after step {b['after'] + 1} has no [{tag}] tag; write "
                                f"`- if <condition> → [{example}] what happens`.")
        if unread:
            one = len(unread) == 1
            warnings.append(f"{where}: {'1 line' if one else f'{len(unread)} lines'} under Steps {'is' if one else 'are'} neither a "
                            f"step (`1. [{example}] …`) nor a branch (`- if <condition> → [{example}] …`), so the diagram leaves "
                            f"{'it' if one else 'them'} out: “{unread[0][:60]}”{'' if one else ' and more'}.")
        if not procedure:  # a procedure's steps name people and tools, not parts
            unknown = sorted({x["c"] for x in [*steps, *branches] if x["c"]} - part_ids)
            if unknown:
                warnings.append(f"{where}: {', '.join(unknown)} {'are not parts' if len(unknown) > 1 else 'is not a part'} "
                                "on the map (`lae list parts`).")

    # Statements are only added or marked, never deleted.
    if gitops.has_head(root):
        for f in store.features:
            rel = store.p.rel(f.doc.path)
            old = git(root, "show", f"HEAD:{rel}", check=False)
            if not old:
                continue
            before = {line.strip() for line in old.splitlines() if re.match(r"^\s+- \S+ \S+ (works|problem) via", line)}
            now = {c.split(" retracted ")[0].split(" seen ")[0] for b in f.reqs() for c in b.items("confirmations")}
            for line in before:
                body = line[2:].split(" retracted ")[0].split(" seen ")[0]
                if body not in now:
                    errors.append(f"{rel}: a confirmation was deleted ({body[:60]}…). Confirmations are only ever "
                                  "taken back (`lae confirm --retract`), never removed.")

    secret = gitops.SECRET_TEXT
    for path in lae.rglob("*"):
        if path.is_file() and path.suffix in (".md", ".json", ".yaml"):
            if secret.search(path.read_text(encoding="utf-8", errors="ignore")):
                warnings.append(f"{store.p.rel(path)} contains something that looks like a password or key.")
    accounts = store.project_doc.section("Accounts and costs")
    if re.search(r"(key|token|password|secret)\s*[:=]\s*\S{8,}", accounts, re.I):
        warnings.append("Accounts and costs looks like it contains a key; write only where it lives.")
    for prefs in store.prefs():
        if prefs.get("status") == "conflicting":
            warnings.append(f"{prefs.id} conflicts with another preference; adopt one and retire the other.")
    for d in store.decisions:
        reason = d.meta.get("reason")
        origin = reason.get("origin") if isinstance(reason, dict) else None
        if origin not in ("given", "added-later", "agent-draft", "unknown", "study"):
            errors.append(f"{d.meta['id']}: reason.origin must be given, added-later, agent-draft, unknown or study; put "
                          "the reason itself under ## Why.")
    study_errors, study_warnings = lint_studies(store)
    errors += study_errors
    warnings += study_warnings
    map_errors, map_warnings = check_map(store)
    errors += map_errors
    warnings += map_warnings
    warnings += check_coverage_of_what_it_does(store)
    warnings += check_owner_text(store, full)
    workflow_errors, workflow_warnings = check_workflows(store)
    errors += workflow_errors
    warnings += workflow_warnings
    warnings += quotes_not_in_transcripts(store)
    return errors, warnings


# Names that say nothing about what a part does for people: fine deep inside the code, not as an area or its parts.
# Only as a part's whole name, and not singulars such as "Helper", which is often a real component's name.
GENERIC_NAMES = {"utils", "utilities", "helpers", "core", "common", "misc", "miscellaneous", "other", "others", "managers",
                 "shared", "lib", "libs", "stuff"}
# Connection labels that say only that two parts are connected, not what one does with the other.
# A label the map can draw on its line (mapscope.js `reads`): at most 5 words, one of them a preposition.
LABEL_WORDS = 5
PREPOSITIONS = {"from", "in", "on", "to", "into", "onto", "through", "with", "for", "by", "at", "of", "about", "via",
                "between", "across", "over", "under", "after", "before", "around", "inside", "within", "against", "among"}
VAGUE_LABELS = {"uses", "use", "calls", "call", "depends on", "depend on", "talks to", "connects to", "interacts with",
                "communicates with", "relies on", "related to", "linked to", "accesses"}


def _names_a_file(text: str, files: list[str]) -> bool:
    """Whether text names one of the project's files or folders: `shop/orders.py`, `orders.py`, `shop/templates/`.
    Only real ones count, so "Node.js" in a sentence isn't taken for a file."""
    names = {f.rsplit("/", 1)[-1] for f in files}
    folders = {"/".join(f.split("/")[:i]) for f in files for i in range(1, f.count("/") + 1)}
    for token in text.split():
        token = token.strip("`'\"()[],;:!?").rstrip(".")
        if token in names or token in files or ("/" in token and token.rstrip("/") in folders):
            return True
    return False


def check_map(store: Store) -> tuple[list[str], list[str]]:
    """The map's shape (model.md §11): a hierarchy of parts a person can read one level at a time, each connection
    labelled with what one part does with the other, each file in exactly one leaf part, and flows that follow the
    map's connections. Only a connection to a part that doesn't exist, a parent that doesn't, a part inside itself, or
    more than 12 parts in one place is an error; the rest are warnings, each with what to do."""
    from .mapping import LANES, LAYERS, ROLES, connections, coverage, file_roles, flow_steps, is_source, key_files, layer_of, owners
    errors: list[str] = []
    warnings: list[str] = []
    parts = {p.meta.get("id"): p for p in store.parts}
    where = {pid: store.p.rel(p.path) for pid, p in parts.items()}
    children: dict[str | None, list[str]] = {}
    for pid, p in parts.items():
        parent = p.meta.get("parent") or None
        if parent and parent not in parts:
            errors.append(f"{where[pid]}: `parent: {parent}` isn't a part on the map (`lae list parts`); name an existing "
                          "part, or leave `parent` empty for a part at the top.")
            parent = None
        children.setdefault(parent, []).append(pid)

    def chain(pid: str) -> list[str]:
        """The part and the parts it sits inside, innermost first; it stops at a loop."""
        out = [pid]
        while (up := parts[out[-1]].meta.get("parent")) in parts and up not in out:
            out.append(up)
        return out

    for pid in parts:
        if parts[chain(pid)[-1]].meta.get("parent") == pid:
            errors.append(f"{where[pid]}: it sits inside itself (through `parent`); give one of those parts another parent.")
    level = {pid: len(chain(pid)) for pid in parts}
    links = {pid: [target for target, _label in connections(p)] for pid, p in parts.items()}
    files_of: dict[str, list[str]] = {}
    claimed = owners(store)
    tracked = gitops.tracked_files(store.p.root)
    tracked_set = set(tracked)
    for f, claim in claimed.items():
        for pid in claim:
            files_of.setdefault(pid, []).append(f)

    def inside(pid: str) -> set[str]:
        """The part and every part inside it."""
        out, todo = set(), [pid]
        while todo:
            x = todo.pop()
            if x not in out:
                out.add(x)
                todo += children.get(x, [])
        return out

    # A plan, decision or feature that names a part the map doesn't have is linked to nothing. (An old id still leads
    # to the part renamed from it; log entries are history and keep the ids they had.)
    known = set(parts) | {a for p in parts.values() for a in listed(p.meta.get("aliases"))}
    for d in [*store.plans(), *store.decisions, *(f.doc for f in store.features)]:
        named = listed(d.meta.get("parts")) + [x for b in (d.blocks() if d.meta.get("kind") == "feature" else []) for x in b.items("parts")]
        unknown = [x for x in dict.fromkeys(named) if x not in known]
        if unknown:
            warnings.append(f"{store.p.rel(d.path)}: `parts:` names " + ", ".join(f"`{x}`" for x in unknown)
                            + f", which {'are not parts' if len(unknown) > 1 else 'is not a part'} on the map (`lae list "
                            "parts`); correct the id, or create the part first (`--role planned` for one not built yet).")
    for pid, p in parts.items():
        if p.meta.get("role") == "support" and level[pid] > 2 and parts[chain(pid)[1]].meta.get("role") == "support":
            warnings.append(f"{where[pid]}: it sits {level[pid]} levels deep among the tests and other support parts; "
                            "they go one support area at the top with one part inside it per area they check, and no "
                            "deeper: fold it into its parent part.")
    # The top level is sorted into layers (map.md, Shape): what the software is made of, by kind, from the ways in down
    # to the outside services.
    top = children.get(None, [])
    for pid, p in parts.items():
        layer = p.meta.get("layer")
        if layer and layer not in LAYERS:
            warnings.append(f"{where[pid]}: its layer `{layer}` isn't one LAE knows: "
                            + "; ".join(f"`{k}` ({v})" for k, v in LAYERS.items()) + ".")
        elif layer and pid not in top:
            warnings.append(f"{where[pid]}: only a part at the top takes `layer:`; the parts inside one are in its lane. "
                            "Remove it.")
    unsorted = [pid for pid in top if not layer_of(parts[pid].meta)]
    if unsorted and len(unsorted) < len(top) and any(parts[pid].meta.get("layer") for pid in top):
        warnings.append(f"{len(unsorted)} part(s) at the top have no `layer:` ({', '.join(unsorted[:6])}"
                        f"{' …' if len(unsorted) > 6 else ''}), so the whole-system picture can't place them; give each "
                        "one: " + ", ".join(LAYERS) + " (map.md, Shape).")
    elif unsorted:
        warnings.append("The map's top level isn't sorted into layers: give each part at the top a `layer:` ("
                        + ", ".join(LAYERS) + "), so the whole system reads from the ways in down to the outside services. "
                        "`lae map imports` shows the code's own layers (map.md, Shape and Reworking the map).")
    for lane in LANES:
        mine = [pid for pid in top if layer_of(parts[pid].meta) == lane]
        if len(mine) > 6 and lane != "service":
            warnings.append(f"{len(mine)} parts sit at the top in the `{lane}` layer; group them into at most 6 (an area "
                            "is a part with its parts inside it: `lae new part … --parent <area>`).")
    for parent, kids in children.items():
        if parent is None:
            continue
        name = f"{where[parent]}: {len(kids)} parts sit directly inside it"
        # The ways in are many groups side by side (one per command group, route or page section), with no connections
        # between them to follow: more of them still read at once.
        if parent in top and layer_of(parts[parent].meta) == "entry":
            if len(kids) > 30:
                warnings.append(f"{name}; group the smaller command groups or pages into one part.")
            continue
        if len(kids) > 12:
            errors.append(f"{name}; more than 12 can't be read at once. Group them into 2–8 parts with their own level.")
        elif len(kids) > 9:
            warnings.append(f"{name}; aim for at most 9 by grouping some into a part of their own.")
        elif len(kids) == 1:
            warnings.append(f"{where[parent]}: only one part ({kids[0]}) sits inside it, so that level adds nothing; "
                            "split it into 2 or more parts by job, or fold that part back into this one.")
    for pid, p in parts.items():
        m = p.meta
        title = str(m.get("title") or "")
        words = title.split()
        role = m.get("role") or "internal"
        if role not in ROLES:
            warnings.append(f"{where[pid]}: its role `{role}` isn't one LAE knows: internal, service, planned or support "
                            "(an outside service is `service`; tests, docs, assets and tooling are `support`).")
        if level[pid] > 3:
            warnings.append(f"{where[pid]}: it is {level[pid]} levels deep; keep the map to 3 levels by folding it into "
                            "the part it sits in.")
        if len(words) > 4:
            warnings.append(f"{where[pid]}: its name “{title}” has {len(words)} words; name it in 1–4, and say the rest "
                            "in its summary.")
        if level[pid] <= 2 and title.strip().lower() in GENERIC_NAMES:
            warnings.append(f"{where[pid]}: “{title}” says nothing about what it does for people; name it by its job "
                            "(“Order emails”, not “Utils”).")
        summary = str(m.get("summary") or "")
        if len(summary) > 100:
            warnings.append(f"{where[pid]}: its summary is {len(summary)} characters; say what it does in one plain "
                            "sentence of at most 100, and put the detail under How it works.")
        if _names_a_file(summary, tracked):
            warnings.append(f"{where[pid]}: its summary names a file; say what the part does for people, and list its "
                            "files under Key files.")
        seen: dict[str, int] = {}
        for target, label in connections(p):
            seen[target] = seen.get(target, 0) + 1
            if target not in parts:
                errors.append(f"{where[pid]}: it connects to `{target}`, which isn't a part on the map (`lae list parts`); "
                              "fix the id, or add the part.")
            elif not label:
                named = parts[target].meta.get("title") or target
                warnings.append(f"{where[pid]}: its connection to {target} has no label; say in a few words, from "
                                f"{pid}'s side, what it does with {named}: `{{id: {target}, label: <what {pid} does with "
                                f"{named}>}}`.")
            elif label.lower().strip(" .") in VAGUE_LABELS:
                warnings.append(f"{where[pid]}: its connection to {target} says only “{label}”; say what {pid} does with "
                                f"it, such as “saves orders in” or “sends emails through”.")
            elif len(label.split()) > LABEL_WORDS or sum(w.lower() in PREPOSITIONS for w in label.split()) > 1:
                warnings.append(f"{where[pid]}: its connection to {target} says “{label}”, too long for a line on the "
                                f"map, which shows “uses” instead; keep it to {LABEL_WORDS} words with one preposition, "
                                "such as “saves orders in”.")
        for target, n in seen.items():
            if n > 1:
                warnings.append(f"{where[pid]}: it connects to {target} {n} times; keep one connection each way, with one "
                                "label for all of it (“saves and reads orders in”).")
        leaf = not children.get(pid)
        mine = sorted(files_of.get(pid, []))
        source = [f for f in mine if is_source(f)]
        if leaf and len(source) > 25 and role != "support":
            warnings.append(f"{where[pid]}: it has {len(source)} source files and no parts inside it; give it 2–8 parts by job "
                            f"(`lae new part \"<name>\" --parent {pid}`).")
        if not leaf and mine:
            warnings.append(f"{where[pid]}: {len(mine)} of its files belong to none of the parts inside it (such as "
                            f"{mine[0]}); give each file a part inside {pid}, so every file sits in exactly one.")
        listed_files = key_files(p)
        described = any(role for _path, role in listed_files)
        missing = [f["path"] for f in file_roles(store, p, mine) if f["status"] == "undescribed"]
        if missing:
            many = len(missing) > 1
            warnings.append(f"{where[pid]}: {len(missing)} source file{'s' if many else ''} {'aren' if many else 'isn'}'t "
                            f"described under Key files ({', '.join(missing[:3])}{' …' if len(missing) > 3 else ''}); "
                            f"`lae map files {pid}` lists them. Give every code file a line `- path — what it is "
                            "responsible for` (a folder line `- migrations/ — …` covers a folder of 3 or more files of "
                            f"one kind), then write the section with `lae map section {pid} \"Key files\" --file <path>`; "
                            "it replaces the section whole, so keep the lines it has"
                            + (f" (now: {'; '.join(kept[:3])}{f'; and {len(kept) - 3} more' if len(kept) > 3 else ''})."
                               if (kept := [ln.strip() for ln in p.section("Key files").splitlines() if ln.strip()]) else "."))
        subtree = {f for x in inside(pid) for f in files_of.get(x, [])}
        for path, role in listed_files:
            folder = path.endswith("/")
            exists = (store.p.root / path).is_dir() if folder else (store.p.root / path).is_file()
            if not exists:
                warnings.append(f"{where[pid]}: Key files names `{path}`, which isn't in the project; correct the path.")
            elif not (any(f.startswith(path) for f in tracked) if folder else path in tracked_set):
                # Only files git tracks belong to parts: a new file isn't among anyone's until it's added.
                warnings.append(f"{where[pid]}: Key files names `{path}`, which git doesn't track yet; add it to git "
                                f"(`git add {path}`), and it belongs to the part whose `paths:` name it.")
            elif not (any(f.startswith(path) for f in subtree) if folder else path in subtree):
                warnings.append(f"{where[pid]}: Key files names `{path}`, which isn't among this part's files; move it to "
                                "the part that owns it, or widen `paths:`.")
            elif not role and described:  # with none described, the warning above says it once
                warnings.append(f"{where[pid]}: Key files lists `{path}` without what it's responsible for; write "
                                f"`- {path} — what it is responsible for`.")
    for kids in children.values():
        names: dict[str, list[str]] = {}
        for pid in kids:
            names.setdefault(str(parts[pid].meta.get("title") or "").strip().lower(), []).append(pid)
        for same in [ids_ for name, ids_ in names.items() if name and len(ids_) > 1]:
            warnings.append(f"{', '.join(where[x] for x in same)}: these parts sit side by side with the same name; "
                            "name each by its own job.")
    ties = sorted(f for f, claim in claimed.items() if len(claim) > 1)
    if ties:
        warnings.append(f"{len(ties)} file(s) are claimed equally by two parts' `paths:` (such as {ties[0]}, by "
                        f"{' and '.join(claimed[ties[0]])}); the most specific glob owns a file, so make one more specific.")
    uncovered = coverage(store)
    if uncovered:
        warnings.append(f"{len(uncovered)} file(s) belong to no part, new ones not added to git yet included (such as "
                        f"{uncovered[0]}; `lae map coverage` lists them); give each a "
                        "part, or add generated, vendored and lock files to `map.ignore` in lae.yaml.")

    def connected(a: str, b: str) -> bool:
        """Whether the map connects a and b either way, at their level or between parts inside or around them."""
        near_a = inside(a) | set(chain(a))
        near_b = inside(b) | set(chain(b))
        if b in near_a:
            return True  # one sits inside the other
        return any(t in near_b for x in near_a for t in links[x]) or any(t in near_a for x in near_b for t in links[x])

    for flow in store.flows:
        fwhere = store.p.rel(flow.path)
        steps, branches, _unread = flow_steps(flow.section("Steps"))
        if steps and not 3 <= len(steps) <= 12:
            warnings.append(f"{fwhere}: it has {len(steps)} step{'s' if len(steps) > 1 else ''}; a flow reads best in "
                            "3–12 (split a long one into flows of their own, or add the steps a short one skips).")
        for i, s in enumerate(steps):
            n = len(s["t"].split())
            if n > 25:
                warnings.append(f"{fwhere}: step {i + 1} has {n} words; keep a step to 25, and put the detail on the "
                                "part's page.")
        for b in branches:
            if not b["label"]:
                warnings.append(f"{fwhere}: the branch after step {b['after'] + 1} has no condition; write "
                                "`- if <condition> → [part] what happens`.")
        if flow.meta.get("type") == "procedure":
            continue
        for i in range(len(steps) - 1):
            a, b = steps[i]["c"], steps[i + 1]["c"]
            # A step in a way in is a person acting again (opening the link an email sent), not a hand-off in code.
            back = layer_of(parts[chain(b)[-1]].meta) == "entry" if b in parts else False
            if a in parts and b in parts and a != b and not back and not connected(a, b):
                warnings.append(f"{fwhere}: steps {i + 1} and {i + 2} pass from {a} to {b}, but the map has no connection "
                                "between them; add one to the part that starts it (`depends_on`), or check the steps.")
    return errors, warnings


def _sentences(text: str) -> int:
    text = " ".join(text.split())
    return len(re.findall(r"[.!?](?=\s|$)", text)) + (1 if text and text[-1] not in ".!?" else 0)


def check_coverage_of_what_it_does(store: Store) -> list[str]:
    """Whether the map says what the software lets people do and the brief what it needs to run (model.md §11, §3):
    a map can give every file a part and still name no command. Entry points and settings come from `detect`, so
    these are warnings: the agent reads the code for what the patterns miss."""
    from .detect import counted, entry_points, environment, sources
    from .mapping import is_source, owners
    warnings: list[str] = []
    texts = sources(store.p.root)
    if store.parts:
        found = [e for e in entry_points(store, texts) if counted(e)]
        missing = [e for e in found if not e["named"]]
        if missing:
            astray = sum(bool(e["elsewhere"]) for e in missing)
            warnings.append(f"{len(missing)} entry point{'s' if len(missing) > 1 else ''} in the code {'are' if len(missing) > 1 else 'is'} "
                            f"not named on {'their' if len(missing) > 1 else 'its'} own part's page under “What people can do here” (such as "
                            f"`{missing[0]['name']}` in {missing[0]['file']})"
                            + (f"; {astray} of them on another part's page instead" if astray else "")
                            + "; `lae map entrypoints` lists them. Give each one line on the page of the part that owns "
                            "its file.")
        inside = {p.meta.get("parent") for p in store.parts}
        owned: dict[str, list[str]] = {}
        for f, claim in owners(store).items():
            owned.setdefault(claim[0], []).append(f)
        for p in store.parts:
            pid, where = p.meta.get("id"), store.p.rel(p.path)
            source = [f for f in owned.get(pid, []) if is_source(f)]
            if p.meta.get("role") in ("support", "service") and not p.section("What it does").strip():
                warnings.append(f"{where}: “What it does” is empty; one plain sentence on what it is for is enough for a "
                                f"{p.meta.get('role')} part.")
            if pid in inside or not source:
                continue
            here = sum(e["part"] == pid for e in found)
            if here and not p.section("What people can do here").strip():
                warnings.append(f"{where}: it has no “What people can do here”, though its code has {here} entry point(s) "
                                "(`lae map entrypoints`); list each on its own line: the command, page or job in backticks, "
                                "then what it does for people and who can use it.")
            does = p.section("What it does").strip()
            # Tests and docs (support) say what they check elsewhere; this is about what the software does for people.
            if len(source) > 5 and _sentences(does) < 2 and p.meta.get("role") != "support":
                warnings.append(f"{where}: “What it does” is {'empty' if not does else 'one sentence'} for a part of "
                                f"{len(source)} source files; say in 2–4 plain sentences what it does for people and what "
                                "it is responsible for.")
    env = environment(store.p.root, texts)
    brief = store.project_doc
    needs = brief.section("What it needs to run")
    where = store.p.rel(brief.path)
    if not needs.strip() and (env["files"] or env["variables"]):
        warnings.append(f"{where}: it doesn't say what the project needs to run (`## What it needs to run`): what must "
                        "exist for it to run, that is the runtime and its version, the libraries and how they're "
                        "installed, each setting by name with what it's for and where it's set, outside services and "
                        "accounts, and model or data files; `lae survey --environment` lists what the files show. "
                        "Commands go under How to run it, and the live place under Going live.")
    elif needs.strip():
        unnamed = [v["name"] for v in env["variables"] if v["name"].rstrip("*") not in needs]
        if unnamed:
            warnings.append(f"{where}: “What it needs to run” doesn't name {len(unnamed)} setting(s) the code reads: "
                            f"{', '.join(unnamed[:8])}{' …' if len(unnamed) > 8 else ''}; add each by name with what it's "
                            "for and where it's set, never its value.")
    return warnings


# File extensions a dotted name can end with and still be a file, not code (`orders.py`, `lae.yaml`).
FILE_ENDINGS = {"py", "js", "ts", "tsx", "jsx", "mjs", "json", "toml", "yaml", "yml", "md", "txt", "cfg", "ini", "lock",
                "env", "csv", "html", "css", "sql", "sh", "png", "jpg", "jpeg", "svg", "gif", "pdf", "example"}
CODE_SPAN = re.compile(r"`([^`\n]+)`")
BARE_NAME = re.compile(r"(?<![\w./-])[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?:\(\))?(?![\w./-])")
# Who can use an entry point, at the end of its line, short enough to show as one chip: (Anyone), (Staff).
WHO = re.compile(r"\(\s*[^()\s][^()]*\)\s*$")


def _is_code_name(text: str) -> bool:
    """A function, module or class name: `save_order`, `shop.store.orders`. A path or slash command (has `/`), a
    phrase, a setting (`SHOP_DB_URL`) or a file name (`orders.py`) isn't one."""
    name = text.removesuffix("()")
    if "/" in name or " " in name or name.isupper():
        return False
    if re.fullmatch(r"[a-z_][a-z0-9]*(?:_[a-z0-9]+)+", name):
        return True
    return bool(re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", name)) and name.rsplit(".", 1)[-1].lower() not in FILE_ENDINGS


def code_names(text: str) -> list[str]:
    """The code names and LAE commands in a sentence the owner reads, as they'd be quoted back."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    found = [f"`{t}`" for t in (m.group(1).strip() for m in CODE_SPAN.finditer(text)) if t.startswith("lae ") or _is_code_name(t)]
    bare = re.sub(r"https?://\S+|\S*/\S*", " ", CODE_SPAN.sub(" ", text))
    return found + BARE_NAME.findall(bare)


# Library names that are everyday words: a title saying "faster requests" isn't naming the library.
COMMON_WORDS = {"requests", "click", "rich", "attrs", "arrow", "black", "mock", "coverage", "six", "validators", "jinja2",
                "httpx", "pillow", "markdown", "schedule", "pendulum", "sh", "toolz", "boto3", "certifi", "packaging"}
CODE_FILE = re.compile(r"(?<![\w/])[A-Za-z_][\w-]*\.(?:py|js|ts|tsx|jsx|mjs|rb|go|rs|java|kt|php|cs|sh|sql|vue|svelte)\b")


def wording(line: str, words: str, packages: set[str]) -> dict[str, list[str]]:
    """How an owner-read line speaks, for the kinds `words` asks about: "the owner" (they read it: "you"), a code file
    or a library in a title (a plain title, with names under the technical part), and "brief" for the Project guide
    ("a brief outage" is fine). Commands people type (`/orders list`) and versions (Python 3.12) aren't names here."""
    found: dict[str, list[str]] = {}
    plain = re.sub(r"`/[^`]*`|https?://\S+", " ", line)
    if "owner" in words:
        found["owner"] = re.findall(r"\b[Tt]he owner(?:'s|’s)?(?![\w-])", plain)
    if "title" in words:
        found["file"] = CODE_FILE.findall(plain) + re.findall(r"\bREADME\b", plain)
        found["package"] = [w for w in re.findall(r"[A-Za-z][\w.-]*[A-Za-z0-9]", plain)
                            if w.lower() in packages and not CODE_FILE.fullmatch(w)]
    if "brief" in words:
        found["brief"] = re.findall(r"(?<!\ba )(?<!\bA )\bbrief\b", plain, flags=re.I)
    return {kind: names for kind, names in found.items() if names}


# Who can use an entry point: at most this many words, so the page shows it as one chip (map.md says the same).
WHO_WORDS = 3


def owner_text_findings(store: Store) -> tuple[list[dict], list[dict], list[dict]]:
    """Every sentence the owner reads that names code; every line under What people can do here for something people
    use that doesn't end with who can use it in at most 3 words (capitalised or not); and every line for a job that
    runs by itself that names an audience anyway (detect.line_group tells them apart; a script's line needs neither).

    The sentences: a part's `summary`, What it does and What people can do here; a flow's steps and branches, less a
    step's bracketed aside with a file path (`(shop/orders.py: save_order)`, its technical detail); a log entry's
    `title`, `summary`, What changed, Try it yourself and How it was checked; a health item's risk and plan (not its
    `detail`). Commands people type (`/orders list`), file paths and setting names are fine; the brief isn't read
    here. How it speaks (`wording`) is read where it addresses the owner: a health item's risk and plan, a log entry's
    title and summary, a learned item's and a house rule's plain meaning, and a decision's title; files and libraries
    only in titles."""
    from .mapping import flow_steps
    hits: list[dict] = []
    unsaid: list[dict] = []
    tagged: list[dict] = []

    from .detect import environment, line_group
    packages = {lib for lib in environment(store.p.root)["libraries"] if lib not in COMMON_WORDS}

    def look(where: str, text, words: str = "") -> None:
        """Code names in any of these lines; with `words`, also how it speaks: "owner" (calls the owner "the owner"),
        "title" (names a file or library), "brief" (calls the Project guide "the brief")."""
        for line in str(text or "").splitlines():
            if names := code_names(line):
                hits.append({"where": where, "kind": "code", "names": names, "text": line.strip()})
            for kind, names in wording(line, words, packages).items():
                hits.append({"where": where, "kind": kind, "names": names, "text": line.strip()})
    for p in store.parts:
        where = store.p.rel(p.path)
        look(f"{where} summary", p.meta.get("summary"))
        look(f"{where} What it does", p.section("What it does"))
        can_do = p.section("What people can do here")
        look(f"{where} What people can do here", can_do)
        for line in can_do.splitlines():
            if line.lstrip().startswith(("- ", "* ")):
                who = WHO.search(line)
                group = line_group(line)
                if group == "job":  # a job runs by itself: nobody "can use" it, so its line names no audience
                    if who:
                        tagged.append({"page": where, "line": line.strip()})
                elif group != "script" and not (who and len(who.group(0).strip("() \t").split()) <= WHO_WORDS):
                    unsaid.append({"page": where, "line": line.strip()})
    tech = re.compile(r"\s*\(([^()]*/[^()]*)\)")
    for flow in store.flows:
        steps, branches, _unread = flow_steps(flow.section("Steps"))
        for i, step in enumerate(steps, 1):
            look(f"{store.p.rel(flow.path)} step {i}", tech.sub("", step["t"]))
        for b in branches:
            look(f"{store.p.rel(flow.path)} branch after step {b['after'] + 1}", tech.sub("", f"{b['label']} {b['t']}"))
    for d in store.log:
        where = store.p.rel(d.path)
        look(f"{where} title", d.meta.get("title"), "owner title brief")
        look(f"{where} summary", d.meta.get("summary"), "owner brief")
        look(f"{where} What changed", d.section("What changed"))
        look(f"{where} Try it yourself", d.section("Try it yourself"))
        look(f"{where} How it was checked", d.section("How it was checked"))  # its Reported and Not checked lines
    adoption = store.adoption()
    for b in adoption.blocks("Health") if adoption else []:
        look(f"{store.p.rel(adoption.path)} {b.id}", f"{b.title}\n{b.get('plan') or ''}", "owner")
    for b in adoption.blocks("Learned") if adoption else []:
        look(f"{store.p.rel(adoption.path)} {b.id} plain", b.get("plain"), "owner")
    for b in store.prefs():
        if b.id.startswith("RULE-"):
            look(f"{store.p.rel(store.project_doc.path)} {b.id} plain", b.get("plain"), "owner")
    for d in store.decisions:
        look(f"{store.p.rel(d.path)} title", d.meta.get("title"), "owner title")
    # A requirement's title is what the client update lists, word for word (S2 texts: "The README lists the opening
    # hours" reached a client).
    for f in store.features:
        for r in f.reqs():
            if r.get("agreement") != "dropped":
                look(f"{store.p.rel(f.doc.path)} {r.id} title", r.title, "owner title")
    return hits, unsaid, tagged


def check_owner_text(store: Store, full: bool = False) -> list[str]:
    """`owner_text_findings` as warnings: one with a count and the first few hits (all of them with `full`), and one
    per page with lines missing who can use them."""
    hits, unsaid, tagged = owner_text_findings(store)
    warnings: list[str] = []
    jobs: dict[str, list[str]] = {}
    for t in tagged:
        jobs.setdefault(t["page"], []).append(t["line"])
    for where, lines in jobs.items():
        many = len(lines) > 1
        warnings.append(f"{where}: {len(lines)} line{'s' if many else ''} for a job that runs by itself name"
                        f"{'' if many else 's'} who can use it (such as “{lines[0][:60]}”); nobody uses a job, so drop "
                        "the bracket and say when it runs and what it does. List jobs after what people use, and "
                        "maintainers' scripts last.")
    pages: dict[str, list[str]] = {}
    for u in unsaid:
        pages.setdefault(u["page"], []).append(u["line"])
    for where, lines in pages.items():
        many = len(lines) > 1
        warnings.append(f"{where}: {len(lines)} line{'s' if many else ''} under “What people can do here” "
                        f"{'don' if many else 'doesn'}'t end with who can use it in at most {WHO_WORDS} words (such as "
                        f"“{lines[0][:60]}”); end each with (Anyone), (Members), (Staff), (Senior staff) or a short role "
                        "of the project's own, such as (Customers).")
    # The owner is asked to confirm what LAE learned and to adopt house rules: each needs its meaning in plain words.
    adoption = store.adoption()
    unplain = [b.id for b in (adoption.blocks("Learned") if adoption else []) if b.get("state") in ("open", None, "")
               and not b.get("plain")]
    unplain += [b.id for b in store.prefs() if b.id.startswith("RULE-") and b.get("status") != "retired" and not b.get("plain")]
    if unplain:
        warnings.append(f"{', '.join(unplain)}: no plain meaning for the owner, who is asked to confirm or adopt "
                        f"{'them' if len(unplain) > 1 else 'it'}; add one line under it, `- plain: <what it means for "
                        "them>`, such as \"Each part of the code only uses the parts below it, which keeps changes "
                        "contained\".")
    said = [h for h in hits if h["kind"] != "code"]
    hits = [h for h in hits if h["kind"] == "code"]
    if said:
        cut = len(said) if full else 6
        shown = "; ".join(f"{h['where']}: {', '.join(h['names'])}" for h in said[:cut])
        more = f"; and {len(said) - cut} more (`lae check --all` lists every one)" if len(said) > cut else ""
        warnings.insert(0, f"{len(said)} sentence{'s' if len(said) > 1 else ''} the owner reads speak of them or name files "
                           f"({shown}{more}). They read it, so say “you” and “your”, not “the owner”; call the brief the "
                           "“project guide”; and give a decision or a piece of work a plain title, with the file and "
                           "library names under Technical details.")
    if hits:
        cut = len(hits) if full else 6
        shown = "; ".join(f"{h['where']}: {', '.join(h['names'])}" for h in hits[:cut])
        more = f"; and {len(hits) - cut} more (`lae check --all` lists every one)" if len(hits) > cut else ""
        warnings.insert(0, f"{len(hits)} sentence{'s' if len(hits) > 1 else ''} the owner reads name code or LAE commands "
                           f"({shown}{more}). Say it in plain words, and put the names under the technical part: How it "
                           "works, Technical details, a health item's detail (`lae health edit <id> --detail …`), or a "
                           "flow step's bracketed aside, which counts as technical only with a file path in it: "
                           "`(shop/orders.py: save_order)`.")
    return warnings


def check_workflows(store: Store) -> tuple[list[str], list[str]]:
    """Every workflow against workflows.md §3, and its approved versions against what was approved. A draft's
    problems are errors; for a workflow whose draft is still exactly the installed version, they're warnings about
    that version (a command missing on this computer, a skill of the same name installed here since)."""
    from . import workflows as wfs
    errors = wfs.frozen_problems(store)
    warnings: list[str] = []
    for wf in wfs.all_workflows(store.lae):
        if wf.status in ("retired", "declined"):
            continue
        found, notes = wfs.check(store, wf.id)
        where = store.p.rel(wf.folder)
        inst = wf.installed()
        as_installed = bool(inst) and not wf.meta.get("proposed") and \
            wfs.fingerprints(wf)["skill"] == wfs.fingerprint(wf.version_skill(int(inst["version"])))
        if as_installed:
            warnings += [f"{where} (installed version {inst['version']}): {e}" for e in found]
        else:
            errors += [f"{where}: {e}" for e in found]
        warnings += [f"{where}: {w}" for w in notes]
    return errors, warnings


def fix(store: Store) -> list[str]:
    """Mechanical repairs only: missing created times, feature keys where folder names belong, and a decision's
    reason written where its origin belongs."""
    fixed = []
    for f in store.features:
        if not f.doc.meta.get("created"):
            f.doc.meta["created"] = ids.now_iso()
            f.doc.save()
            fixed.append(f"{f.key}: added the created time")
    slug_of_key = {f.key: f.slug for f in store.features}
    for d in [*store.log, *store.decisions]:
        refs = listed(d.meta.get("features"))
        if any(ref in slug_of_key for ref in refs):
            d.meta["features"] = [slug_of_key.get(ref, ref) for ref in refs]
            d.save()
            fixed.append(f"{d.meta['id']}: wrote feature folder names instead of keys")
    for d in store.decisions:
        reason = d.meta.get("reason") if isinstance(d.meta.get("reason"), dict) else {}
        origin = reason.get("origin")
        if origin and origin not in ("given", "added-later", "agent-draft", "unknown", "study"):
            if not d.section("Why"):
                d.set_section("Why", origin)
            d.meta["reason"] = {**reason, "origin": "given"}
            d.save()
            fixed.append(f"{d.meta['id']}: moved the reason under ## Why")
    return fixed


def _normal(text: str) -> str:
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return " ".join(text.lower().split())


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def quotes_not_in_transcripts(store: Store) -> list[str]:
    """model.md §16: a quote the agent recorded should be in the session it names, while that transcript exists."""
    import json
    from . import sessions
    from .statements import unacknowledged
    from . import ids
    from .paths import read_jsonl
    # The hooks note every session on this computer. A statement made while they were already noting sessions,
    # citing one they never saw, names a conversation that didn't happen here: its words can't be checked.
    seen = read_jsonl(store.p.local / "sessions.jsonl")
    known = {e.get("session_id") for e in seen}
    since = min((ids.parse_time(e["time"]) for e in seen if e.get("time")), default=None)
    out = []
    for st in unacknowledged(store):
        try:
            _host, path = sessions.find(store.p.root, st["session"] or "")
        except LaeError:
            sid = str(st["session"] or "").split(":", 1)[-1]
            if since and st.get("at") and sid and sid not in known and ids.parse_time(str(st["at"])) > since:
                out.append(f"{st['id']}: it cites session {st['session']}, which never ran on this computer, so the quote "
                           "\"" + st["quote"][:80] + "\" can't be checked; ask the person whether they said it.")
            continue  # the host deleted it, or it's from another computer: nothing to compare with
        said = []
        with path.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    said += _strings(json.loads(line))
                except ValueError:
                    continue
        if _normal(st["quote"]) not in _normal(" ".join(said)):
            out.append(f"{st['id']}: the quote \"{st['quote'][:80]}\" isn't in session {st['session']}; check that "
                       "it's what the person said.")
    return out
