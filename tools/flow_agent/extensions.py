"""What a person added to nailong: tools, hooks, MCP servers and skills, to see and to change.

They lie where the nailong command looks for them, so both always agree. A tool is code: it is only
read here, never loaded, until the person switches this very text on.
"""

from __future__ import annotations

import ast
import shlex
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from nailong_agent_sdk.starter import tool
from nailong_agent_sdk.tools.policy import SideEffectClass
from nailong_cli import custom_tools
from nailong_cli.config import HOOK_EVENTS
from nailong_cli.mcp_config import (
    PRESETS,
    add_server,
    load_managed,
    managed_path,
    remove_server,
    spec_from_words,
)
from nailong_cli.skills import create_skill, load_skills, read_skill, skill_roots
from nailong_cli.storage import atomic_write
from nailong_cli.wiki import Wiki
from nailong_cli.wiki_packs import install_pack, pack_names, pack_pages

from tools.flow_skills.skills import read_skills

from .chip import SKILLS
from .fence import cannot_write
from .settings import Settings
from .try_out import look_inside, try_hook, try_server, try_tool
from .versions import Versions, about_hook, about_server, about_tool

PLACES = {"here": "project", "everywhere": "user"}
LARGEST = 200_000
HOOK_KEYS = ("event", "tool", "command", "on_failure", "timeout_seconds", "enabled")


class Extensions:
    def __init__(self, project: Path, settings: Settings) -> None:
        self._project = project
        self._settings = settings
        self._home = settings.home
        self._versions = Versions(project)
        self._chip = (project / "specifications").is_dir()

    def shown(self) -> dict[str, Any]:
        problem = ""
        try:
            self._settings.config(self._project)
        except ValueError as error:
            problem = str(error)
        return {
            "problem": problem,
            "chip": self._chip,
            "file": str(self._settings.path),
            "tools": self.tools(),
            "hooks": [{"number": n, **hook} for n, hook in enumerate(self._settings.hooks())],
            "events": list(HOOK_EVENTS),
            "servers": self._servers(),
            "skills": self._skills(),
            "packs": self._packs(),
            "work": self._settings.shown(self._project)["work"],
        }

    # Tools.

    def tools(self) -> list[dict[str, Any]]:
        found = []
        for source, folder in custom_tools.tool_folders(self._project, self._home):
            place = next(key for key, value in PLACES.items() if value == source)
            for path in sorted(folder.glob("*.py")) if folder.is_dir() else []:
                if path.name.startswith("_"):
                    continue
                state = custom_tools.state_of(self._home, source, path)
                code = path.read_text("utf-8", errors="replace")
                about = {"name": path.stem, "place": place, "file": str(path), "state": state}
                digest = custom_tools.file_hash(path)
                found.append({**about, "digest": digest, "code": code, **read_code(code)})
        return found

    def save_tool(self, given: Mapping[str, Any]) -> None:
        """Write the file. It waits until the person switches on what it says now."""

        place, name, code = (str(given.get(key) or "") for key in ("place", "name", "code"))
        source, path = self._tool_file(place, name)
        if not code.strip() or len(code) > LARGEST:
            raise ValueError(f"write the code of the tool, at most {LARGEST:,} characters")
        if problem := read_code(code)["problem"]:
            raise ValueError(problem)
        if path.is_file():
            if given.get("digest") != custom_tools.file_hash(path):
                raise ValueError(f"{path} changed since you opened it, or is there already")
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, code.replace("\r\n", "\n"))
        if custom_tools.state_of(self._home, source, path) == "on":
            custom_tools.switch_off(self._home, path)

    def switch_tool(self, given: Mapping[str, Any]) -> None:
        name = str(given.get("name") or "")
        path = self._there(given)
        if given.get("on") is not True:
            custom_tools.switch_off(self._home, path)
            self._versions.switched(False, about_tool(name, path))
            return
        if given.get("digest") != custom_tools.file_hash(path):
            raise ValueError(f"{path} changed since you read it; read it again")
        found = look_inside(path, self._project)
        if self._chip and (problem := cannot_write(found["writes"] or ())):
            raise ValueError(problem)
        if given["digest"] != custom_tools.trust(self._home, path):
            custom_tools.switch_off(self._home, path)
            raise ValueError(f"{path} changed just now; read it again")
        self._versions.switched(True, about_tool(name, path))

    def try_tool(self, given: Mapping[str, Any]) -> dict[str, Any]:
        path, arguments = self._there(given), given.get("arguments")
        if not isinstance(arguments, dict):
            raise ValueError("give the arguments as a JSON object")
        if given.get("digest") != custom_tools.file_hash(path):
            raise ValueError(f"{path} changed since you read it; read it again")
        return try_tool(path, self._project, str(given.get("tool") or ""), arguments)

    def remove_tool(self, given: Mapping[str, Any]) -> None:
        path = self._there(given)
        self._versions.switched(False, about_tool(path.stem, path))
        path.unlink()
        custom_tools.forget(self._home, path)

    def _there(self, given: Mapping[str, Any]) -> Path:
        path = self._tool_file(str(given.get("place") or ""), str(given.get("name") or ""))[1]
        if not path.is_file():
            raise ValueError(f"there is no {path}")
        return path

    def _tool_file(self, place: str, name: str) -> tuple[str, Path]:
        if place not in PLACES:
            raise ValueError("a tool is kept here or everywhere")
        if not name.isidentifier() or not name.isascii() or name.startswith("_") or len(name) > 64:
            raise ValueError("a tool is named with letters, digits and _, starting with a letter")
        folders = dict(custom_tools.tool_folders(self._project, self._home))
        return PLACES[place], folders[PLACES[place]] / f"{name}.py"

    # Hooks. Those of the settings file of the person; a folder brings none by itself.

    def save_hook(self, given: Mapping[str, Any]) -> None:
        hooks = self._settings.hooks()
        number, hook = given.get("number"), self._hook(given)
        if number is None:
            hooks.append(hook)
        else:
            hooks[self._at(hooks, number, given)] = hook
        self._settings.keep_hooks(self._project, hooks)
        self._versions.switched(hook["enabled"], about_hook(hook))

    def remove_hook(self, given: Mapping[str, Any]) -> None:
        hooks = self._settings.hooks()
        gone = hooks.pop(self._at(hooks, given.get("number"), given))
        self._settings.keep_hooks(self._project, hooks)
        self._versions.switched(False, about_hook(gone))

    def try_hook(self, given: Mapping[str, Any]) -> dict[str, Any]:
        arguments = given.get("arguments") or {}
        if not isinstance(arguments, dict):
            raise ValueError("give the arguments as a JSON object")
        tool = str(given.get("for") or "write_file")
        return try_hook(self._hook(given), self._project, tool, arguments)

    @staticmethod
    def _at(hooks: list[dict[str, Any]], number: Any, given: Mapping[str, Any]) -> int:
        """The place of a hook, when it is still the one the page showed there."""

        if not isinstance(number, int) or not 0 <= number < len(hooks):
            raise ValueError("this hook is not there any more")
        if hooks[number].get("command") != given.get("was", given.get("command")):
            raise ValueError("the hooks changed since you opened this page; look again")
        return number

    def _hook(self, given: Mapping[str, Any]) -> dict[str, Any]:
        hooks, number = self._settings.hooks(), given.get("number")
        there = isinstance(number, int) and 0 <= number < len(hooks)
        hook = {**(hooks[number] if there else {})}
        hook |= {key: given[key] for key in HOOK_KEYS if given.get(key) not in {None, ""}}
        if hook.get("event") not in HOOK_EVENTS or not str(hook.get("command") or "").strip():
            raise ValueError("a hook needs a moment and a command")
        if "matcher" in hook and given.get("tool"):
            del hook["matcher"]
        hook["enabled"] = given.get("enabled") is not False
        return hook

    # MCP servers.

    def _servers(self) -> list[dict[str, Any]]:
        own, managed = self._settings.table("mcp"), load_managed(self._home)
        return [
            {
                "name": name,
                "line": spec.get("url") or shlex.join([spec["command"], *spec.get("args", [])]),
                "writes": spec.get("writes"),
                "allow_tools": spec.get("allow_tools", []),
                "variables": sorted({**spec.get("env", {}), **spec.get("headers", {})}),
                "on": spec.get("enabled", True),
                "file": str(self._settings.path if name in own else managed_path(self._home)),
            }
            for name, spec in sorted({**managed, **own}.items())
        ]

    def add_server(self, given: Mapping[str, Any]) -> None:
        name, line = (str(given.get(key) or "").strip() for key in ("name", "line"))
        if name in self._settings.table("mcp"):
            raise ValueError(f"{name} is there already")
        words = [word.strip("\"'") for word in shlex.split(line, posix=False)]
        spec = PRESETS[name] if not line and name in PRESETS else spec_from_words(words)
        add_server(self._home, name, {**spec, "enabled": False})

    def change_server(self, given: Mapping[str, Any]) -> None:
        """Switch a server, or say which of its tools may be used and where it writes to."""

        name = str(given.get("name") or "")
        spec = dict(self._server(name))
        for key in ("allow_tools", "writes"):
            if key in given:
                spec.pop(key, None)
                if given[key] or (key == "writes" and given[key] is not None):
                    spec[key] = [str(item).strip() for item in given[key]]
        if self._chip and (problem := cannot_write(spec.get("writes", ()))):
            raise ValueError(problem)
        if isinstance(given.get("on"), bool):
            spec["enabled"] = given["on"]
        if name in self._settings.table("mcp"):
            self._settings.keep_table(self._project, ("mcp", name), spec)
        else:
            remove_server(self._home, name)
            add_server(self._home, name, spec)
        self._versions.switched(spec.get("enabled", True), about_server(name, spec))

    def remove_server(self, given: Mapping[str, Any]) -> None:
        name = str(given.get("name") or "")
        spec = self._server(name)
        if name in self._settings.table("mcp"):
            self._settings.keep_table(self._project, ("mcp", name), None)
        else:
            remove_server(self._home, name)
        self._versions.switched(False, about_server(name, spec))

    def try_server(self, given: Mapping[str, Any]) -> dict[str, Any]:
        name = str(given.get("name") or "")
        return {"tools": try_server(name, self._server(name))}

    def _server(self, name: str) -> dict[str, Any]:
        found = {**load_managed(self._home), **self._settings.table("mcp")}
        if name not in found:
            raise ValueError(f"there is no server {name}")
        return found[name]

    # Skills, which are only words, and the pages that come with nailong.

    def _skills(self) -> list[dict[str, Any]]:
        off = self._settings.config_list("skills_off")
        roots = {str(folder): name for name, folder in skill_roots(self._project, self._home)}
        found = [
            {
                "name": item.name,
                "about": item.description,
                "from": roots.get(str(item.path.parent.parent), ""),
                "status": "",
            }
            for item in load_skills(self._project, self._home)
        ]
        names = {item["name"] for item in found}
        found += [
            {
                "name": skill.name,
                "about": skill.definition.description,
                "from": "chip flow",
                "status": skill.status,
            }
            for skill in read_skills(SKILLS)
            if skill.name not in names
        ]
        return [{**item, "on": item["name"] not in off} for item in found]

    def switch_skill(self, given: Mapping[str, Any]) -> None:
        name = str(given.get("name") or "")
        if name not in {item["name"] for item in self._skills()}:
            raise ValueError(f"there is no skill {name}")
        off = [item for item in self._settings.config_list("skills_off") if item != name]
        self._settings.keep_list(
            self._project, "skills_off", off if given.get("on") is True else [*off, name]
        )

    def add_skill(self, given: Mapping[str, Any]) -> None:
        name, about, text = (str(given.get(k) or "").strip() for k in ("name", "about", "text"))
        if not about or not text:
            raise ValueError("say when to use the skill, and write its steps")
        path = create_skill(self._project, name)
        said = " ".join(about.split()).replace('"', "'")
        try:
            path.write_text(f'---\nname: {name}\ndescription: "{said}"\n---\n\n{text}\n', "utf-8")
            read_skill(name, path)
        except ValueError:
            path.unlink()
            path.parent.rmdir()
            raise

    def _packs(self) -> list[dict[str, Any]]:
        there = set(self._wiki().names())
        return [
            {"name": pack, "pages": len(pages := pack_pages(pack)), "there": len(there & {*pages})}
            for pack in pack_names()
        ]

    def add_pack(self, given: Mapping[str, Any]) -> None:
        install_pack(self._wiki(), str(given.get("name") or ""))

    def _wiki(self) -> Wiki:
        return Wiki(self._project / ".nailong" / "wiki", self._project)


def proposing(project: Path, settings: Settings) -> Any:
    """How the agent of a chat writes a tool. The file waits until a person switches it on."""

    @tool(side_effect=SideEffectClass.MUTATING)
    def propose_tool(name: str, code: str) -> str:
        """Write a new tool for yourself, when the person asks for one. It is a Python file that the
        person reads, tries and switches on in the settings; you can use it in the next chat turn
        after that. The code imports tool from nailong_agent_sdk.starter and puts @tool above a
        function with typed arguments and a docstring that says when to use it. PROJECT is the
        folder of the project, as a Path, and is there without an import. Set WRITES to the list
        of folders it writes to, or to [] when it only reads. Use the standard library only."""
        extensions = Extensions(project, settings)
        here = [item for item in extensions.tools() if item["place"] == "here"]
        held = next((item for item in here if item["name"] == name), None)
        if held is not None and held["state"] != "new":
            raise ValueError(f"the person decided on a tool {name} already; use another name")
        given = {"place": "here", "name": name, "code": code}
        extensions.save_tool({**given, "digest": held and held["digest"]})
        return (
            f"{name} waits for the person under Settings, Extensions, Tools. Say what it does and "
            "where it writes. It is not on yet."
        )

    return propose_tool


def read_code(code: str) -> dict[str, Any]:
    """The tools a file would give, read from its text without running it."""

    found: dict[str, Any] = {"tools": [], "writes": None, "problem": ""}
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as error:
        return {**found, "problem": f"this is not valid Python: {error}"}
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
    marked = [item for item in functions if any(map(_marks_a_tool, item.decorator_list))]
    for item in marked or [item for item in functions if item.name == "run"]:
        given = [*item.args.posonlyargs, *item.args.args, *item.args.kwonlyargs]
        found["tools"].append(
            {
                "name": item.name,
                "about": (ast.get_docstring(item) or "").split("\n\n")[0],
                "arguments": [
                    {"name": one.arg, "type": ast.unparse(one.annotation) if one.annotation else ""}
                    for one in given
                ],
            }
        )
    for item in tree.body:
        if isinstance(item, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "WRITES" for target in item.targets
        ):
            try:
                found["writes"] = [str(folder) for folder in ast.literal_eval(item.value)]
            except (ValueError, TypeError):
                found["problem"] = 'WRITES must be a list of folders such as ["docs"]'
    if not found["tools"] and not found["problem"]:
        found["problem"] = "there is no tool in it: put @tool above a function"
    return found


def _marks_a_tool(node: ast.expr) -> bool:
    called = node.func if isinstance(node, ast.Call) else node
    return "tool" in {getattr(called, "id", ""), getattr(called, "attr", "")}
