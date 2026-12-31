"""The settings of nailong as a person sees and changes them on the page.

They are in ``~/.config/nailong/config.toml``, the file the nailong command reads, so both always
agree. A key goes into the credential store of the operating system. It is never put in a file and
never sent back to the page.
"""

from __future__ import annotations

import os
import re
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from nailong_agent_sdk.starter import OPENAI_COMPATIBLE_BASE_URLS
from nailong_cli import credentials
from nailong_cli.config import (
    DEFAULTS,
    CliConfig,
    MissingSettingsError,
    connection_of,
    load_config,
    project_config_path,
    split_model,
    user_config_path,
)
from nailong_cli.model_commands import fetch_offers, key_for, models_request
from nailong_cli.network import host_of, is_loopback
from nailong_cli.permissions import PermissionStore, permissions_path
from nailong_cli.settings_file import change
from nailong_cli.setup import CHOICES

WORK = (
    "max_steps",
    "max_budget_usd",
    "context_tokens",
    "web",
    "web_search",
    "autocompact",
    "turn_notes",
    "show_reasoning",
    "format_on_edit",
    "diagnostics_on_edit",
)
COMMANDS = "run_command,start_background,shell_run"
GIT = {
    name: tuple(
        {"action": "deny", "tool": COMMANDS, "pattern": pattern}
        for pattern in (f"git {name}*", f"git -* {name}*", f"*=* git {name}*")
    )
    for name in ("commit", "push")
}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,40}")
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,80}")


class Settings:
    def __init__(self, home: Path | None = None, environ: Mapping[str, str] | None = None) -> None:
        self.home = home or Path.home()
        self.environ = os.environ if environ is None else environ
        self.path = user_config_path(self.home)

    def config(self, project: Path) -> CliConfig:
        return load_config(project, home=self.home, environ=self.environ)

    def shown(self, project: Path) -> dict[str, Any]:
        data, problem, config = self._data(), "", None
        try:
            config = self.config(project)
        except ValueError as error:
            problem = str(error)
        service, model = self._in_use(data)
        file = project_config_path(project)
        rules = [rule for rule in data.get("rules", []) if isinstance(rule, dict)]
        return {
            "file": str(self.path),
            "problem": problem,
            "service": service,
            "model": model,
            "small_model": data.get("small_model", ""),
            "fallback_models": data.get("fallback_models", []),
            "services": [self._service(name, item) for name, item in self._services(data).items()],
            "presets": presets(),
            "prices": data.get("prices", {}),
            "work": {key: data.get(key, DEFAULTS.get(key)) for key in WORK},
            "rules": [
                {"action": r.get("action"), "tool": r.get("tool"), "pattern": r.get("pattern", "*")}
                for r in rules
            ],
            "approved": [
                {"tool": tool, "match": match} for tool, match in self._store().rules(project)
            ],
            "git": {
                name: "never" if all(rule in rules for rule in denied) else "ask"
                for name, denied in GIT.items()
            },
            "keys_kept_in": credentials.backend_name(),
            "here": {
                "file": str(file) if file.is_file() else "",
                "model": "" if config is None else config.model_ref,
                "ignored": [] if config is None else list(config.ignored_project_keys),
            },
        }

    # Services: where models are asked, and with which key.

    def save_service(self, project: Path, name: str, given: Mapping[str, Any]) -> None:
        if not NAME.fullmatch(name):
            raise ValueError("a service needs a short name of letters, digits, - and _")
        address = str(given.get("base_url") or "").strip()
        provider = str(given.get("provider") or "openai-compatible")
        table: dict[str, Any] = {"provider": provider}
        if address:
            table["base_url"] = address
        elif provider != "anthropic":
            raise ValueError("a service needs an address, such as http://gpu-box:8000/v1")
        if address and address not in OPENAI_COMPATIBLE_BASE_URLS:
            place = urlsplit(address)
            if place.scheme not in {"http", "https"} or not place.hostname:
                raise ValueError(f"{address} is no address; it starts with http:// or https://")
            if place.username or place.password:
                raise ValueError("the address must not hold a password; save the key instead")
            if place.scheme == "http" and not is_loopback(host_of(address)):
                if given.get("allow_insecure_http") is not True:
                    raise ValueError(
                        f"{address} is not encrypted: the key and the conversation can be read on "
                        "the way. Use https://, or say that this is fine."
                    )
                table["allow_insecure_http"] = True
        variable = str(given.get("api_key_env") or "").strip()
        if variable and not VARIABLE.fullmatch(variable):
            raise ValueError(f"{variable!r} is no name for a key; use one such as MY_SERVICE_KEY")
        if variable:
            table["api_key_env"] = variable
        kept = self._services(self._data()).get(name, {}).get("models")
        models = given.get("models", kept)
        if models:
            table["models"] = [str(item) for item in models]
        self._change(project, tables={("services", name): table})

    def remove_service(self, project: Path, name: str) -> None:
        data = self._data()
        services = self._services(data)
        if name not in services:
            raise ValueError(f"there is no service {name}")
        used = [data.get("small_model", ""), *data.get("fallback_models", [])]
        if self._in_use(data)[0] == name or any(split_model(m, services)[0] == name for m in used):
            raise ValueError(f"{name} is in use; choose models of another service first")
        self._change(project, tables={("services", name): None})

    def offers(self, name: str) -> list[dict[str, Any]]:
        """The models a service lists now. This asks the service and costs nothing."""

        service = self._named(name)
        place = connection_of(service)
        address = place["base_url"]
        address = OPENAI_COMPATIBLE_BASE_URLS.get(address or "", address)
        key = key_for(place["api_key_env"], self.environ)
        if place["api_key_env"] and not key:
            raise ValueError(f"{name} has no key yet")
        found = fetch_offers(*models_request(place["provider"], address, key))
        return [{"model": model, "price": price} for model, price in sorted(found.items())]

    def save_key(self, project: Path, name: str, key: str) -> None:
        key = key.strip()
        if not key or any(character.isspace() for character in key):
            raise ValueError("a key has no spaces; paste only the key")
        service = self._named(name)
        variable = service.get("api_key_env")
        if not variable:
            variable = f"NAILONG_{name.upper().replace('-', '_')}_KEY"
            self.save_service(project, name, {**service, "api_key_env": variable})
        credentials.store(variable, key)

    def forget_key(self, name: str) -> None:
        variable = self._named(name).get("api_key_env", "")
        if not variable or not credentials.forget(variable):
            raise ValueError(f"no key is saved for {name}")

    # The models in use, how the agent works, and what it may never do.

    def use(self, project: Path, given: Mapping[str, Any]) -> None:
        """Choose ``model``, ``small_model`` or ``fallback_models``, each as SERVICE:NAME."""

        services = self._services(self._data())
        values: dict[str, Any] = {}
        if "model" in given:
            service, model = split_model(str(given["model"]).strip(), services)
            if not service:
                raise ValueError("choose the service and the model")
            values |= {"service": service, "model": model}
        if "small_model" in given:
            values["small_model"] = str(given["small_model"]).strip() or None
        if "fallback_models" in given:
            values["fallback_models"] = [str(item) for item in given["fallback_models"]] or None
        prices = {
            ("prices", str(model)): price
            for model, price in dict(given.get("prices") or {}).items()
            if isinstance(price, dict)
        }
        self._change(project, values=values, tables=prices)

    def work(self, project: Path, given: Mapping[str, Any]) -> None:
        if unknown := sorted(set(given) - set(WORK)):
            raise ValueError(f"{', '.join(unknown)} cannot be set here")
        self._change(project, values=dict(given))

    def written_agents(self) -> dict[str, dict[str, Any]]:
        """The helpers that stand in the settings file itself."""

        return {
            name: {"description": "", "instructions": "", **spec}
            for name, spec in self._data().get("agents", {}).items()
        }

    def instruction_files(self, project: Path) -> tuple[str, ...]:
        try:
            return tuple(self.config(project).instruction_files)
        except ValueError:
            return ()

    def rules(self, project: Path, rules: list[dict[str, str]]) -> None:
        kept = [{key: str(rule[key]) for key in ("action", "tool", "pattern")} for rule in rules]
        self._change(project, rules=kept)

    def let_git(self, project: Path, name: str, allowed: str) -> None:
        if name not in GIT or allowed not in {"ask", "never"}:
            raise ValueError("say commit or push, and ask or never")
        kept = [rule for rule in self._data().get("rules", []) if rule not in GIT[name]]
        self._change(project, rules=[*kept, *(GIT[name] if allowed == "never" else ())])

    def withdraw(self, project: Path, tool: str, match: str) -> None:
        """Ask again about something that was always allowed in this folder."""

        store = self._store()
        if (tool, match) not in store.rules(project):
            raise ValueError("this is not allowed any more")
        store.remove(project, store.rules(project).index((tool, match)) + 1)

    # What a person added: hooks, MCP servers and skills that are off.

    def hooks(self) -> list[dict[str, Any]]:
        return [dict(hook) for hook in self._data().get("hooks", []) if isinstance(hook, dict)]

    def keep_hooks(self, project: Path, hooks: list[dict[str, Any]]) -> None:
        self._change(project, hooks=hooks)

    def table(self, name: str) -> dict[str, dict[str, Any]]:
        return dict(self._data().get(name, {}))

    def keep_table(
        self, project: Path, name: tuple[str, str], table: dict[str, Any] | None
    ) -> None:
        self._change(project, tables={name: table})

    def config_list(self, name: str) -> list[str]:
        return list(self._data().get(name, []))

    def keep_list(self, project: Path, name: str, items: list[str]) -> None:
        self._change(project, values={name: items or None})

    # The file.

    def _data(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {}
        try:
            return tomllib.loads(self.path.read_text("utf-8"))
        except tomllib.TOMLDecodeError as error:
            raise ValueError(f"{self.path} is not valid TOML: {error}") from error

    def _change(self, project: Path, **changes: Any) -> None:
        """Write, read it back as nailong does, and undo it when nailong would refuse it."""

        data = self._data()
        old = self.path.read_bytes() if self.path.is_file() else None
        if not data.get("service") and data.get("provider"):
            name, service = next(iter(self._services(data).items()))
            changes["tables"] = {("services", name): service, **changes.get("tables", {})}
            gone = dict.fromkeys(("provider", "base_url", "api_key_env", "allow_insecure_http"))
            changes["values"] = {**gone, "service": name, **changes.get("values", {})}
        try:
            change(self.path, **changes)
            self.config(project)
        except MissingSettingsError:
            return
        except ValueError:
            if old is None:
                self.path.unlink(missing_ok=True)
            else:
                self.path.write_bytes(old)
            raise

    @staticmethod
    def _services(data: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
        """The services of the file. One written the old way, without a name, gets one."""

        services = dict(data.get("services", {}))
        if not data.get("service") and data.get("provider"):
            address = str(data.get("base_url") or data["provider"])
            name = address if NAME.fullmatch(address) else "my-server"
            kept = {key: value for key, value in connection_of(data).items() if value}
            services = {name: kept, **services}
        return services

    def _in_use(self, data: Mapping[str, Any]) -> tuple[str, str]:
        services = self._services(data)
        named, model = split_model(str(data.get("model") or ""), services)
        first = next(iter(services), "") if data.get("provider") else ""
        return named or data.get("service") or first, model

    def _named(self, name: str) -> dict[str, Any]:
        services = self._services(self._data())
        if name not in services:
            raise ValueError(f"there is no service {name}")
        return services[name]

    def _service(self, name: str, item: Mapping[str, Any]) -> dict[str, Any]:
        place = connection_of(item)
        variable = place["api_key_env"]
        address = OPENAI_COMPATIBLE_BASE_URLS.get(place["base_url"] or "", place["base_url"])
        key = "none"
        if variable:
            key = "saved" if credentials.lookup(variable) else "missing"
            key = "environment" if str(self.environ.get(variable) or "").strip() else key
        return {
            "name": name,
            **place,
            "base_url": place["base_url"] or "",
            "address": address or "https://api.anthropic.com",
            "here": bool(address) and is_loopback(host_of(str(address))),
            "key": key,
            "models": item.get("models", []),
        }

    def _store(self) -> PermissionStore:
        return PermissionStore(permissions_path(self.home))


def presets() -> list[dict[str, Any]]:
    """The services nailong knows by name, for the form that adds one."""

    return [
        {
            "label": choice.label.split("  (")[0],
            "name": choice.base_url or choice.provider,
            "provider": choice.provider,
            "base_url": choice.base_url or "",
            "api_key_env": choice.key_variable or "",
            "here": choice.local,
        }
        for choice in CHOICES
        if choice.base_url != ""
    ]
