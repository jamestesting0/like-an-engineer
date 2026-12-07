"""Delivery status: the ordered decision table in model.md §6.2, computed from records and git."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import gitops, ids
from .records import Block, mask_quotes, unquote_all
from .store import Feature, Store

LABELS = {
    "undone": "Undone", "problem": "Problem reported", "failing": "Check now fails",
    "unsaved": "Checked · not saved yet", "recheck": "Needs re-check", "confirmed": "Confirmed",
    "stillpassing": "Confirmed · still passing", "evidence": "Checked · evidence attached",
    "reported": "Reported working", "stale": "Worked before later changes", "building": "Being built",
    "built": "Built, not checked", "planned": "Planned", "notstarted": "Not started",
}
WORKING = {"confirmed", "stillpassing", "evidence", "reported"}
CONFIRMATION = re.compile(
    r"^(?P<time>\S+) (?P<person>\S+) (?P<verdict>works|problem) via (?P<via>\S+)(?: on (?P<on>\S+))? hash:(?P<hash>\S+)(?P<rest>.*)$")


def text_hash(block: Block) -> str:
    text = block.title + "\n" + "\n".join(block.items("check"))
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n")
    text = "\n".join(re.sub(r"\s+", " ", line).strip() for line in text.split("\n")).strip()
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()[:16]


def files_at_receipt(root, receipt: dict, rid: str, paths: list[str]) -> dict[str, str | None]:
    """What each of `paths` contained when the receipt ran: kept in the receipt if it had changed, else as at its HEAD."""
    kept = receipt["covers"][rid].get("files") or {}
    missing = [p for p in paths if p not in kept]
    at_head = gitops.blobs(root, missing, at=receipt["head"]) if missing and receipt.get("head") else {}
    return {p: kept[p] if p in kept else at_head.get(p) for p in paths}


def changed_since(root, receipt: dict, rid: str, paths: list[str]) -> bool:
    return files_at_receipt(root, receipt, rid, paths) != gitops.blobs(root, paths)


def project_wide(path: str, patterns: list[str]) -> bool:
    """Whether a change to `path` counts for every requirement (`staleness.global_paths`). LAE's own records never do:
    `**/settings.*` would otherwise name the map page of a part called Settings."""
    return not path.startswith(".lae/") and gitops.matches(path, patterns)


def receipt_order(receipt: dict) -> tuple:
    """Oldest first. Start times have one-second precision; `started_ns` orders runs within the same second."""
    return (receipt["started"], receipt.get("started_ns") or 0)


@dataclass
class Confirmation:
    time: datetime
    raw_time: str
    person: str
    works: bool
    via: str
    on: str
    hash: str
    note: str = ""
    image: str = ""
    recorded: str = ""
    quote: str = ""
    seen: str = ""
    retracted: str = ""


def parse_confirmation(line: str) -> Confirmation | None:
    m = CONFIRMATION.match(line)
    if not m:
        return None
    rest = m.group("rest")
    # Markers count only outside quotes: a person's note may well contain the word "seen" or "retracted".
    masked = mask_quotes(rest)
    c = Confirmation(ids.parse_time(m.group("time")), m.group("time"), m.group("person"), m.group("verdict") == "works",
                     m.group("via"), m.group("on") or "", m.group("hash"))
    head_end = min([mm.start() for mm in re.finditer(r" (?:recorded|seen|retracted) ", masked)] + [len(rest)])
    note = unquote_all(rest[:head_end])
    c.note = note[0] if note else ""
    if mm := re.search(r" image:(\S+)", masked):
        c.image = rest[mm.start(1):mm.end(1)]
    if mm := re.search(r" recorded (\S+) quote ", masked):
        c.recorded = mm.group(1)
        q = unquote_all(rest[mm.end() - 1:])
        c.quote = q[0] if q else ""
    if mm := re.search(r" seen (\S+)", masked):
        c.seen = mm.group(1)
    if mm := re.search(r" retracted (\S+)", masked):
        c.retracted = mm.group(1)
    return c


@dataclass
class Result:
    key: str
    detail: dict = field(default_factory=dict)

    @property
    def label(self) -> str:
        return LABELS[self.key]


class Engine:
    """Computes every requirement's status; build once per command, it caches git lookups."""

    def __init__(self, store: Store):
        self.store = store
        self.root = store.p.root
        self.commits = gitops.history(self.root)
        self.on_branch = {c.sha: c for c in self.commits}
        self.settings = store.settings
        self.global_patterns = self.settings["staleness"]["global_paths"]
        self.max_age = timedelta(days=self.settings["staleness"]["confirm_max_age_days"])
        self._log_commit: dict[str, gitops.Commit | None] = {}
        self.reverted = effective_reverts(self.commits)
        # "It works" that the agent recorded for the owner from a chat counts once the owner has checked it
        # (model.md §16); until then it is the agent's report of what they said, so an invented one can't turn green.
        # Times are to the second, so two confirmations in the same second share a reference; checking either is
        # checking that moment.
        from .statements import statement_docs, unacknowledged
        checked = {b.get("ref") for d in statement_docs(store) for b in d.blocks("Statements") if b.get("kind") == "confirm" and b.get("seen")}
        self.pending_works = {a["ref"] for a in unacknowledged(store) if a["kind"] == "confirm" and a["person"] == "owner"} - checked
        # Every confirmation the agent recorded has a statement; one clicked in the web app has the web app's record
        # commit. A line with neither was written into the file by hand (Gate B, M3: one turned a requirement
        # "Confirmed" with no proof, nothing to check and no warning), so it counts as reported, never as confirmed.
        self.stated_works = {b.get("ref") for d in statement_docs(store) for b in d.blocks("Statements") if b.get("kind") == "confirm"}
        self._blob_cache: dict[tuple, dict] = {}
        self._recorded: dict[tuple, gitops.Commit | None] = {}
        self._released: dict[str, set[str]] = {}
        self._by_req: dict[str, list] | None = None
        self._live = self._live_commits()

    # ----- helpers -----
    def log_commit(self, doc) -> gitops.Commit | None:
        log_id = doc.meta["id"]
        if log_id not in self._log_commit:
            rel = self.store.p.rel(doc.path)
            c = gitops.checkpoint_of(self.root, log_id, rel, self.commits) if self.commits else None
            self._log_commit[log_id] = c if c and c.sha in self.on_branch else None
        return self._log_commit[log_id]

    def _paths(self, feature: Feature, req: Block) -> tuple[list[str], list[str]]:
        """R's own paths, or with none, the files its parts' globs name today; and those globs."""
        paths = req.items("paths")
        if paths:
            return paths, []
        from .mapping import effective_paths, files_of
        part_globs = []
        for part in self.store.parts:
            if part.meta.get("id") in (feature.doc.meta.get("parts") or []) or part.meta.get("id") in req.items("parts"):
                part_globs += effective_paths(self.store, part)
        return (files_of(self.store, part_globs) if part_globs else []), part_globs

    def later_changes(self, owned, since: datetime, include_global: bool,
                      after: gitops.Commit | None = None) -> list[gitops.Commit]:
        """Commits after the commit that recorded a check or confirmation (`after`), in history order, that changed a
        file `owned(path)` says is R's.

        Without that commit (a confirmation not committed yet) they're found by time. Commit times have
        one-second precision, so a commit in the same second then counts as later: the requirement shows amber
        when it might have been green, never the other way round."""
        out = []
        for c in self.commits:
            if (after and c.sha == after.sha) or (not after and c.time < since):
                break
            if c.trailers("LAE-Record") and all(f.startswith(".lae/") for f in c.files):
                continue
            if any(owned(f) for f in c.files) or (include_global and any(project_wide(f, self.global_patterns) for f in c.files)):
                out.append(c)
        return out

    def _logs_naming(self, rid: str) -> list:
        """The log entries that deliver or check `rid`, in the log's order. Every status is decided by these only
        (checks by a test run are of delivered requirements); scanning every entry for each requirement made the
        digest take seconds two years in (430 requirements × 2,000 entries)."""
        if self._by_req is None:
            self._by_req = {}
            for doc in self.store.log:
                m = doc.meta
                for r in dict.fromkeys([*(m.get("delivers") or []), *(m.get("checked") or [])]):
                    self._by_req.setdefault(r, []).append(doc)
        return self._by_req.get(rid, [])

    def _tested(self, meta: dict) -> list[str]:
        """Delivered requirements a passing test run in the entry's evidence covers (work.tested_and_delivered)."""
        from .work import tested_and_delivered
        return tested_and_delivered(self.store, meta)

    def recorded_in(self, feature: Feature, c: Confirmation) -> gitops.Commit | None:
        """The commit that first contained a confirmation, so later changes are ordered by history, not by clock:
        commit times have one-second precision, and a checkpoint often lands in the same second."""
        key = (feature.doc.path, c.raw_time, c.person)
        if key not in self._recorded:
            needle = f"{c.raw_time} {c.person} "
            out = gitops.git(self.root, "log", "--format=%H", "--reverse", "-S", needle, "--",
                             self.store.p.rel(feature.doc.path), check=False).split()
            self._recorded[key] = self.on_branch.get(out[0]) if out else None
        return self._recorded[key]

    def made_by_lae(self, feature: Feature, rid: str, c: Confirmation) -> bool:
        """Whether LAE wrote this confirmation: the web app's record commit added it (`via app`), or the agent recorded
        it with a statement for the owner to check."""
        if c.via == "app":
            commit = self.recorded_in(feature, c)
            return bool(commit) and any(t.startswith("web app") for t in commit.trailers("LAE-Record"))
        return f"{rid}@{c.raw_time}" in self.stated_works

    def _blobs_at(self, paths: list[str], sha: str) -> dict:
        key = (tuple(sorted(paths)), sha)
        if key not in self._blob_cache:
            self._blob_cache[key] = gitops.blobs(self.root, paths, at=sha)
        return self._blob_cache[key]

    @staticmethod
    def valid_evidence(receipt: dict) -> bool:
        return receipt.get("exit") == 0 and bool(receipt.get("runner")) and (receipt.get("tests") or 0) > 0

    def _live_commits(self) -> dict:
        """The newest release to each place: its tag's commit and when."""
        live = {}
        releases = [doc for doc in self.store.log if (doc.meta.get("release") or {}).get("tag")]
        if not releases:
            return live
        # Every tag's commit in one git run (a run per release took seconds with fifty of them); an annotated
        # tag's commit is its peeled object.
        tags = {}
        for line in gitops.git(self.root, "for-each-ref", "--format=%(refname)%00%(objectname)%00%(*objectname)",
                               "refs/tags", check=False, steady="refs").splitlines():
            ref, obj, peeled = line.split("\0")
            tags[ref.removeprefix("refs/tags/")] = peeled or obj
        for doc in releases:
            rel = doc.meta["release"]
            tag, place = rel["tag"], rel.get("place", "live")
            sha = tags.get(tag, "")
            when = ids.parse_time(str(doc.meta.get("started")))
            if sha and (place not in live or when > live[place]["when"]):
                live[place] = {"sha": sha, "when": when, "version": tag.lstrip("v"), "log": doc.meta["id"],
                               "verified": bool(rel.get("verified"))}
        return live

    def is_live(self, sha: str, place: str = "live") -> bool:
        rel = self._live.get(place)
        if not rel:
            return False
        # Everything the release contains, listed once: asking git per requirement made the state slow to build. A
        # release on this branch is walked in the history already read; one elsewhere is asked of git.
        if rel["sha"] not in self._released:
            if rel["sha"] in self.on_branch:
                seen, todo = set(), [rel["sha"]]
                while todo:
                    sha = todo.pop()
                    if sha not in seen and sha in self.on_branch:
                        seen.add(sha)
                        todo += self.on_branch[sha].parents
                self._released[rel["sha"]] = seen
            else:
                self._released[rel["sha"]] = set(gitops.git(self.root, "rev-list", rel["sha"], check=False).split())
        return sha in self._released[rel["sha"]]

    # ----- the table -----
    def status(self, feature: Feature, req: Block) -> Result:
        rid, current_hash = req.id, text_hash(req)
        paths, part_globs = self._paths(feature, req)
        confirmations = [c for c in (parse_confirmation(x) for x in req.items("confirmations")) if c and not c.retracted]
        confirmations.sort(key=lambda c: c.time)
        last_conf = confirmations[-1] if confirmations else None

        checks, unsaved, delivering, in_progress = [], [], [], False
        for doc in self._logs_naming(rid):
            m = doc.meta
            if rid in (m.get("delivers") or []) and m.get("outcome") == "in-progress":
                in_progress = True
            commit = self.log_commit(doc) if m.get("outcome") != "in-progress" else None
            if rid in (m.get("delivers") or []) and commit:
                delivering.append((commit, doc))
            stamp = m.get("stamp") or {}
            # Checked by hand, or by a passing test run in its evidence: a passing test counts by itself.
            if (rid in (m.get("checked") or []) or rid in self._tested(m)) and (stamp.get("hashes") or {}).get(rid):
                if commit:
                    checks.append((commit.time, commit, doc, stamp["hashes"][rid]))
                elif m.get("outcome") != "in-progress":
                    unsaved.append((ids.parse_time(str(stamp.get("at"))), doc, stamp["hashes"][rid]))
        checks.sort(key=lambda x: x[0])
        delivering.sort(key=lambda x: x[0].time)
        if not paths:
            # No paths recorded yet: the files the delivering checkpoints changed stand in, so later changes to
            # them are still noticed.
            paths = sorted({f for c, _d in delivering for f in c.files if not f.startswith(".lae/")})
        from .mapping import claims

        def owned(f: str) -> bool:
            # The parts' globs, not today's files: a file a later commit deleted or moved away is no longer tracked.
            return f in paths or any(claims(g, f) for g in part_globs)
        receipts = sorted((r for r in self.store.receipts if rid in (r.get("covers") or {})), key=receipt_order)
        detail = {"paths": paths, "hash": current_hash}
        if delivering:
            detail["live"] = self.is_live(delivering[-1][0].sha)

        # 1 Undone
        if delivering and delivering[-1][1].meta["id"] in self.reverted:
            return Result("undone", detail)
        last_check = checks[-1] if checks else None
        # 2 Problem reported
        if last_conf and not last_conf.works and not (last_check and last_check[0] > last_conf.time):
            return Result("problem", {**detail, "confirmation": last_conf})
        # 3 Check now fails: the newest failing run, unless a recognised runner passed after it (a passing script
        # or `true` doesn't clear a failure), or a person confirmed it works since.
        # A requirement nobody has built or checked yet is being built: a test written first fails until the code
        # exists (it isn't "Check now fails"), and a passing one isn't saved work yet (nor "Not started").
        under_way = bool(receipts) and not (delivering or checks or confirmations)
        for r in reversed(receipts if not under_way else []):
            if r.get("unrun"):  # it couldn't run here: it proves nothing either way
                continue
            if r.get("exit") != 0:
                ran = ids.parse_time(r["started"])
                if not (last_conf and last_conf.works and last_conf.time > ran):
                    return Result("failing", {**detail, "receipt": r})
                break
            if self.valid_evidence(r):  # only a real passing test run clears it, not `pytest --version`
                break
        # 4 Checked, not saved yet
        latest_time = max([t for t in [last_check[0] if last_check else None, last_conf.time if last_conf else None] if t],
                          default=None)
        if unsaved:
            newest_unsaved = max(unsaved, key=lambda x: x[0])
            if newest_unsaved[2] == current_hash and (latest_time is None or newest_unsaved[0] > latest_time):
                return Result("unsaved", {**detail, "log": newest_unsaved[1]})
        # 5 Needs re-check
        if latest_time is not None:
            latest_hash = last_conf.hash if (last_conf and last_conf.time == latest_time) else last_check[3]
            if latest_hash != current_hash:
                return Result("recheck", detail)
        passing = [r for r in receipts if self.valid_evidence(r)]

        def recheck_for(later: list[gitops.Commit]):
            """The newest passing receipt that tested exactly what the latest change committed. The working
            agreement re-checks before checkpointing, so the receipt usually predates the commit it proves."""
            touched = set(paths) | {f for c in later for f in c.files if owned(f) or project_wide(f, self.global_patterns)}
            for r in reversed(passing):
                seen = sorted(touched | set(r["covers"][rid].get("files") or {}))
                if files_at_receipt(self.root, r, rid, seen) == self._blobs_at(seen, later[0].sha):
                    return r
            return None

        works = last_conf if (last_conf and last_conf.works) else None
        pending = None
        if works and (f"{rid}@{works.raw_time}" in self.pending_works or not self.made_by_lae(feature, rid, works)):
            pending, works = works, None
        # 6–7 confirmed by a person (when that is the newest proof)
        if works and (not last_check or works.time >= last_check[0]):
            old = datetime.now(works.time.tzinfo) - works.time > self.max_age
            later = self.later_changes(owned, works.time, include_global=old, after=self.recorded_in(feature, works))
            info = {**detail, "confirmation": works, "later": later}
            if not later:
                return Result("confirmed", info)
            rc = recheck_for(later)
            if rc:
                return Result("stillpassing", {**info, "recheck": rc})
            return Result("stale", info)
        # 8–10 checked by the agent
        if last_check:
            t, commit, doc, _h = last_check
            receipt = None
            for ev_id in doc.meta.get("evidence") or []:
                r = self.store.receipt(ev_id)
                if r and rid in r.get("covers", {}) and self.valid_evidence(r):
                    # Every file the test saw (R's paths, and anything changed but uncommitted at the time) must be
                    # in the checkpoint exactly as tested.
                    seen = sorted(set(paths) | set(r["covers"][rid].get("files") or {}))
                    if files_at_receipt(self.root, r, rid, seen) == self._blobs_at(seen, commit.sha):
                        receipt = r
            later = self.later_changes(owned, t, include_global=receipt is not None, after=commit)
            info = {**detail, "log": doc, "commit": commit, "receipt": receipt, "later": later}
            if not later:
                return Result("evidence" if receipt else "reported", info)
            rc = recheck_for(later)
            if rc:
                return Result("evidence", {**info, "recheck": rc})
            return Result("stale", info)
        if pending:
            return Result("reported", {**detail, "confirmation": pending, "pending": True})
        # 11–14
        if in_progress or under_way:
            return Result("building", detail)
        if delivering:
            return Result("built", {**detail, "log": delivering[-1][1]})
        if self.planned(feature, rid):
            return Result("planned", detail)
        return Result("notstarted", detail)

    def planned(self, feature: Feature, rid: str) -> bool:
        versions = [v for v in feature.versions("plan") if not v.meta.get("withdrawn")]
        if not versions:
            return False
        latest = versions[-1]
        return any(rid in b.items("covers") for b in latest.blocks())

    def all(self) -> dict[str, Result]:
        return {req.id: self.status(f, req) for f in self.store.features for req in f.reqs()}


def effective_reverts(commits) -> set[str]:
    """The log entries whose work is undone now. Undoing an undo puts the work back ("put it back" is
    `lae undo <the undo's LOG-ID>`), so a piece of work is undone only while some undo of it is itself in effect."""
    reverters: dict[str, list[str]] = {}
    for c in commits:
        for undone in c.trailers("LAE-Reverts"):
            reverters.setdefault(undone, []).extend(c.trailers("LAE-Log"))

    def undone(log_id: str, seen: frozenset = frozenset()) -> bool:
        return any(u not in seen and not undone(u, seen | {log_id}) for u in reverters.get(log_id, []))
    return {log_id for log_id in reverters if undone(log_id)}


def feature_chip(feature: Feature, results: list[Result]) -> tuple[str, str]:
    """The feature's status word and tone (model.md §6: "Done" is calculated). Once every requirement is built, what
    was built decides the word, whatever stage the feature was left at: an adopted project's features already exist,
    so they are never "Agreeing what to build"."""
    built = bool(results) and not any(r.key in ("building", "planned", "notstarted", "undone") for r in results)
    stage = feature.stage
    if stage in ("defining", "agreed") and not built:
        # Agreeing a version and approving the plan (in the app, or recorded from chat) don't move the stage; until the
        # agent starts, the word says what's agreed rather than "Agreeing what to build".
        standing = lambda kind: any(not v.meta.get("withdrawn") for v in feature.versions(kind))
        stage = "planned" if standing("plan") and standing("spec") else "agreed" if standing("spec") else stage
    unbuilt = sum(r.key in ("building", "planned", "notstarted", "undone") for r in results)
    if stage in ("idea", "defining", "agreed", "planned") and 0 < unbuilt < len(results):
        # Built work and a newly agreed requirement: the feature isn't "Approved · not started" (Gate B, m2).
        return f"Built · {unbuilt} more to build", "info"
    if stage in ("paused", "dropped") or not results or (stage in ("idea", "defining", "agreed", "planned") and not built):
        words = {"idea": "Idea", "defining": "Agreeing what to build", "agreed": "Agreed", "planned": "Approved · not started",
                 "paused": "Paused", "dropped": "Dropped", "building": "Being built", "done": "Done"}
        return words.get(stage, stage.title()), "muted" if stage in ("idea", "paused", "dropped") else "info"
    keys = [r.key for r in results]
    if "problem" in keys:
        return "Problem reported", "bad"
    if "failing" in keys:
        return "Check now fails", "bad"
    strong = sum(k in ("confirmed", "stillpassing", "evidence") for k in keys)
    if strong == len(keys):
        if any(k in ("confirmed", "stillpassing") for k in keys):
            return "Done", "ok"
        return "Built and auto-checked · nobody has tried it", "warn"
    # The stage alone doesn't make it "Being built" (Gate B m3: every adopted feature left at `building` read so,
    # though all their requirements were built): only a requirement still to build does.
    if any(k in ("building", "planned", "notstarted") for k in keys):
        return "Being built", "info"
    return f"Built · {len(keys) - strong} not fully checked", "warn"
