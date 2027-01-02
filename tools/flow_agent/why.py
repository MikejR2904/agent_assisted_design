"""Why a number failed: where to look first, and an experiment that shows which change did it.

The likely places are guesses from what the report names and what changed. The experiment takes the
files of the last good run and of the first bad one, puts changes back in a copy, and runs the
tool again. No model is asked. The project itself is not touched.
"""

from __future__ import annotations

import itertools
import re
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tools.flow_gates.__main__ import open_gates
from tools.flow_gates.gates import Gates
from tools.flow_gates.kept import KEPT, content_of
from tools.flow_gates.model import COMPARE
from tools.flow_gates.signed import WORKSPACE, digest_of, signing
from tools.flow_lessons.causes import CHECKS, Causes, draft, named
from tools.flow_lessons.lessons import FIELDS, Lessons
from tools.flow_tools import runner, swap, work
from tools.flow_tools.runner import NEEDS, missing
from tools.spec_studio.studio import Studio

from .contain import reached
from .copies import COPIES, FILES, RECORD, root_of
from .record import records_of
from .timeline import difference
from .trace import Steps, before

CONTENT = WORKSPACE / ".agent-artifacts/content"
OWN = {"check_specification", "run_model"}
MOST_CHANGES = 200
PERSON = "the person at the page"
BECAUSE = {
    "named": "the report names it",
    "stem": "the report names its module or test",
    "only": "nothing else changed",
}


class Why:
    """One number that failed, between its last good run and the bad one after it."""

    def __init__(self, project: Path, report: str, number: str) -> None:
        self.project, self.report, self.number = project, report, number
        self.gates = open_gates(project, sign=signing(project))
        gate = next((g for g in self.gates.flow.gates if report in g.evidence), None)
        if gate is None or number not in gate.evidence[report].measures:
            raise ValueError(f'no report on "{report}" gives a number "{number}"')
        self.gate, self.item = gate.id, gate.evidence[report]
        self.measure = self.item.measures[number]
        self.limit = self.gates.limit_of(self.measure)
        self.good, self.bad, self.none = self._pair()
        root, _ = root_of(project)
        self._places = [
            project / KEPT,
            root / KEPT,
            project / CONTENT,
            root / CONTENT,
            *(root / COPIES).glob(f"*/{FILES}/{KEPT.as_posix()}"),
            *(root / COPIES).glob(f"*/{FILES}/{CONTENT.as_posix()}"),
            *(root / COPIES).glob(f"*/{RECORD}/{KEPT.name}"),
            *(root / COPIES).glob(f"*/{RECORD}/workspace/.agent-artifacts/content"),
        ]

    def _pair(self) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str]:
        """The last good run and the first bad one after it, or why there are none."""

        if self.limit is None:
            return None, None, "The specification gives no limit, so the number cannot fail."
        good = bad = None
        for record in self.gates.log.read():
            if record["kind"] != "report" or record["evidence"] != self.report:
                continue
            if "again" in record:
                continue
            value = record.get("values", {}).get(self.number)
            if value is None:
                continue
            if COMPARE[self.measure.must](value, self.limit):
                good, bad = record, None
            elif bad is None:
                bad = record
        if bad is None:
            return good, None, "This number does not fail."
        if good is None:
            none = "This number was never good, so there is no good run to compare with."
            return None, bad, none
        return good, bad, ""

    @property
    def changed(self) -> list[str]:
        assert self.good and self.bad
        old, new = self.good["made_from"], self.bad["made_from"]
        return sorted(name for name in {*old, *new} if old.get(name) != new.get(name))

    def content(self, digest: str | None) -> bytes | None:
        return None if digest is None else content_of(digest, self._places)

    def about(self) -> dict[str, Any]:
        """What is known without a run of the tool."""

        if self.none or self.good is None or self.bad is None:
            return {"can": False, "text": self.none, "guesses": [], "found": None}
        with records_of(self.project) as signed:
            steps = Steps(self.project, signed)
            guesses = self._guesses(steps)
            found = self.known()
            shown = None if found is None else self._shown(found, steps)
        cannot = self._cannot()
        return {
            "can": not cannot,
            "text": cannot,
            "good_at": self.good["at"],
            "bad_at": self.bad["at"],
            "from": self.good["values"][self.number],
            "to": self.bad["values"][self.number],
            "guesses": guesses,
            "asks": self._programs(),
            "not_here": missing(self.item.tool) if self.item.tool in NEEDS else [],
            "job": self._job(),
            "found": shown,
        }

    def known(self) -> dict[str, Any] | None:
        assert self.good and self.bad
        return Causes(self.gates).of(self._name())

    def _shown(self, cause: dict[str, Any], steps: Steps) -> dict[str, Any]:
        assert self.bad
        files = []
        for name in named(cause["sets"]):
            turned = cause["turned"] or {}
            digest = self.bad["made_from"].get(name)
            digest = turned["digest"] if turned.get("path") == name else digest
            files.append(
                {
                    "path": name,
                    "checks": name.startswith(CHECKS),
                    "by": steps.wrote(name, digest, self.bad["at"]),
                    **self._change(name),
                }
            )
        keys = ("id", "at", "verdict", "sets", "enough", "runs", "tools", "where")
        shown = {key: cause.get(key) for key in keys} | {"files": files}
        if cause["verdict"] != "proven":
            return shown | {"reached": None, "draft": None, "lesson": None}
        names = named(cause["sets"])
        line = next((x for x in self._new_lines() if any(name in x for name in names)), "")
        lesson = next((x for x in Lessons(self.gates).all() if x["proven"] == cause["id"]), None)
        return shown | {
            "reached": reached(self.project, self.gates, cause),
            "draft": draft(cause, line),
            "lesson": lesson and {"id": lesson["id"], "status": lesson["status"]},
        }

    def _guesses(self, steps: Steps) -> list[dict[str, Any]]:
        """The changed files, the likeliest first. This is a guess, and says what it rests on."""

        assert self.good and self.bad
        new = "\n".join(self._new_lines())
        found = []
        for name in self.changed:
            why = (
                "named"
                if name in new
                else "stem"
                if re.search(rf"\b{re.escape(Path(name).stem)}\b", new)
                else ""
            )
            why = "only" if len(self.changed) == 1 else why
            change = self._change(name)
            size = change["added"] + change["removed"]
            found.append(
                {
                    "path": name,
                    "why": BECAUSE.get(why, ""),
                    "by": steps.wrote(name, self.bad["made_from"].get(name), self.bad["at"]),
                    **change,
                    "rank": (["only", "named", "stem", ""].index(why), -size, name),
                }
            )
        found.sort(key=lambda item: item["rank"])
        return [{k: v for k, v in item.items() if k != "rank"} for item in found]

    def _new_lines(self) -> list[str]:
        """What the failing report says and the good one does not."""

        assert self.good and self.bad
        now, earlier = (
            (self.content(record["report"]) or b"").decode("utf-8", errors="replace").splitlines()
            for record in (self.bad, self.good)
        )
        return [line.strip() for line in now if line not in earlier]

    def _change(self, name: str) -> dict[str, Any]:
        assert self.good and self.bad
        digests = [record["made_from"].get(name) for record in (self.good, self.bad)]
        texts = [self.content(digest) for digest in digests]
        if any(x is None and d is not None for x, d in zip(texts, digests, strict=True)):
            return {"how": "changed", "added": 0, "removed": 0, "diff": "", "held": False}
        old, new = (None if x is None else x.decode("utf-8", errors="replace") for x in texts)
        return {**difference(name, old, new), "held": True}

    def _cannot(self) -> str:
        assert self.good and self.bad
        if self.item.tool not in {*OWN, *NEEDS}:
            return f"{self.item.tool.replace('_', ' ')} is not connected yet, so it cannot run."
        if len(self.changed) > MOST_CHANGES:
            return f"{len(self.changed)} files changed, more than the {MOST_CHANGES} it can try."
        if not self.changed:
            return "The same files gave both numbers, so the cause is not in them."
        digests = {*self.good["made_from"].values(), *self.bad["made_from"].values()}
        if any(self.content(digest) is None for digest in digests):
            return "The files of these runs were not kept, so the tool cannot run on them again."
        return ""

    def _programs(self) -> str:
        """What runs on this computer, which the person allows by starting it."""

        words = {
            "run_model": "the programs of model/ as they were in these runs",
            "run_simulation": "the tests of tb/ as they were in these runs",
            "run_formal": "the proofs of formal/ as they were in these runs",
            "run_fault_check": "the tests and faults of tb/ as they were in these runs",
        }
        return words.get(self.item.tool, "")

    def _job(self) -> str | None:
        assert self.good and self.bad
        for job in work.jobs(self.project):
            if job["state"] == "waits" and job.get("why") == self._name():
                return job["id"]
        return None

    def _name(self) -> dict[str, str]:
        assert self.good and self.bad
        about = {"evidence": self.report, "number": self.number}
        return about | {"good_run": digest_of(self.good), "bad_run": digest_of(self.bad)}

    # The experiment.

    def job(self) -> dict[str, Any]:
        """All that the search needs, for here or for another computer."""

        if cannot := self.none or self._cannot():
            raise ValueError(cannot)
        assert self.good and self.bad
        good, bad = self.good["made_from"], self.bad["made_from"]
        with records_of(self.project) as signed:
            steps = Steps(self.project, signed)
            order = [item["path"] for item in self._guesses(steps)]
            versions = {name: self._versions(name, steps) for name in order}
        measure = {"find": self.measure.find, "count": self.measure.count}
        about = {
            "good": good,
            "bad": bad,
            "changed": order,
            "versions": versions,
            "must": self.measure.must,
            "limit": self.limit,
            "measure": measure,
            "finished": self.item.says_it_finished,
            "plans": self._plans(good, bad, versions) if self.item.tool in NEEDS else {},
        }
        digests = {*good.values(), *bad.values(), *(d for v in versions.values() for d in v)}
        return {
            "tool": self.item.tool,
            "evidence": self.report,
            "files": {f"kept/{digest}": digest for digest in sorted(digests)},
            "swap": about,
        }

    def _versions(self, name: str, steps: Steps) -> list[str]:
        """What the file held after each step between the two runs, before its last change."""

        assert self.good and self.bad
        ends = {self.good["made_from"].get(name), self.bad["made_from"].get(name)}
        found = [
            wrote.now
            for wrote in sorted(steps.writes(name), key=lambda wrote: wrote.at)
            if wrote.now
            and wrote.now not in ends
            and before(self.good["at"], wrote.at)
            and before(wrote.at, self.bad["at"])
            and self.content(wrote.now) is not None
        ]
        return list(dict.fromkeys(found))

    def _plans(
        self, good: dict[str, str], bad: dict[str, str], versions: dict[str, list[str]]
    ) -> dict[str, Any]:
        """What runs, for every choice of the files that say it."""

        if (plan_of := work.PLANS.get(self.item.tool)) is None:
            return {swap.NO_LISTS: {}}
        choices = [
            {good.get(name), bad.get(name), *versions.get(name, [])} - {None} or {"-"}
            for name in swap.LISTS
        ]
        found = {}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as made:
            root = Path(made)
            for name, digest in {**good, **bad}.items():
                self._put(root / name, digest)
            for chosen in itertools.product(*choices):
                for name, digest in zip(swap.LISTS, chosen, strict=True):
                    if digest != "-":
                        self._put(root / name, digest)
                try:
                    plan = plan_of(root)
                except ValueError as error:
                    plan = {"cannot": str(error)[:300]}
                found[" ".join(chosen)] = plan
        return found

    def _put(self, path: Path, digest: str) -> None:
        content = self.content(digest)
        assert content is not None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def held(self, digest: str) -> bytes:
        content = self.content(digest)
        if content is None:
            raise ValueError(f"the content {digest[:12]} was not kept")
        return content

    def run(self, tell: Callable[[int], None]) -> dict[str, Any]:
        job = self.job()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as made:
            folder = Path(made)
            if self.item.tool in OWN:
                measure = self._own(folder, job["swap"])
                tools: dict[str, str] = {}
            else:
                measure = swap.with_runner(folder, job, self.held, runner)
                tools = runner.versions(self.item.tool)
                job["swap"]["plans"].setdefault(swap.NO_LISTS, {})
            found = swap.search(job["swap"], measure, tell)
        return self.keep({**found, "tools": tools})

    def _own(self, folder: Path, about: dict[str, Any]) -> Callable[[dict[str, str]], Any]:
        """``measure`` for the tools that are part of this program."""

        def measure(files: dict[str, str]) -> tuple[float | None, str]:
            root = Path(tempfile.mkdtemp(dir=folder))
            for name, digest in files.items():
                self._put(root / name, digest)
            made = Studio(root, open_gates(root), lambda found: True).tools()
            tool = next(item for item in made if item.name == self.item.tool)
            try:
                tool.function()
            except (ValueError, OSError) as error:
                return None, str(error)[:300]
            text = (root / self.item.report).read_text("utf-8")
            return swap.read_number(about["measure"], about["finished"], text), ""

        return measure

    def keep(self, found: dict[str, Any], where: str = "") -> dict[str, Any]:
        """Write down what the experiment showed."""

        assert self.good and self.bad
        about = {
            "gate": self.gate,
            "tool": self.item.tool,
            **self._name(),
            "good_at": self.good["at"],
            "bad_at": self.bad["at"],
            "from": self.good["values"][self.number],
            "to": self.bad["values"][self.number],
            "good": self.good["made_from"],
            "bad": self.bad["made_from"],
            "by": PERSON,
        }
        return Causes(self.gates).add(**about, **found, **({"where": where} if where else {}))


def take_back(gates: Gates, result: Path) -> bool:
    """Take what a search on another computer found. False when the result is one of a report."""

    back = work.take_search_back(gates, result)
    if back is None:
        return False
    job, found = back
    why = Why(gates.root, job["why"]["evidence"], job["why"]["number"])
    if why.none or why._name() != job["why"]:
        raise ValueError("the runs that this search was about are not the last ones any more")
    why.keep(found, "another computer")
    return True


def pack(project: Path, report: str, number: str) -> None:
    why = Why(project, report, number)
    if why._job() is None:
        work.pack_search(why.gates, why.job(), why._name(), why.held)


def learn(project: Path, given: dict[str, Any]) -> None:
    """Keep the lesson that a person wrote, or corrected, from a proven cause."""

    gates = open_gates(project, sign=signing(project))
    text = {field: str(given.get(field) or "") for field in FIELDS}
    by = str(given.get("by") or "").strip()
    if not by:
        raise ValueError("a decision needs the name of a person")
    lessons = Lessons(gates)
    made = lessons.propose(by, [], proven=str(given.get("proven") or ""), **text)
    lessons.decide(made["id"], by, made["digest"], True)


class Searches:
    """The experiments that run now. Each works in a copy, so a chat can go on meanwhile."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._now: dict[tuple[str, str, str], dict[str, Any]] = {}

    def about(self, project: Path, report: str, number: str) -> dict[str, Any]:
        with self._lock:
            now = dict(self._now.get(self._key(project, report, number), {}))
        running = now.get("running", False)
        found = Why(project, report, number).about()
        return {
            **found,
            "running": running,
            "runs": now.get("runs", 0),
            "failed": now.get("failed"),
        }

    def start(self, project: Path, report: str, number: str) -> None:
        why, key = Why(project, report, number), self._key(project, report, number)
        why.job()
        with self._lock:
            if self._now.get(key, {}).get("running"):
                raise ValueError("this is being tried already")
            now = self._now[key] = {"running": True, "runs": 0, "failed": None}

        def work_on_it() -> None:
            try:
                why.run(lambda done: now.update(runs=done))
            except Exception as error:
                now["failed"] = str(error) or type(error).__name__
            finally:
                now["running"] = False

        threading.Thread(target=work_on_it, name=f"why-{report}", daemon=True).start()

    @staticmethod
    def _key(project: Path, report: str, number: str) -> tuple[str, str, str]:
        return str(project.resolve()), report, number
