"""The keys people sign with. The private one is encrypted with a passphrase and stays outside the
project, because code an agent writes runs under the same user and could read a bare one."""

from __future__ import annotations

from pathlib import Path

import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from nailong_agent_sdk.observability.ed25519 import Ed25519Signer
from nailong_agent_sdk.tools.decision_signatures import ApproverKeys

KEYS = Path.home() / ".flow-gates"
SHORTEST = 8
# What this process was asked to add, by the page or the command line.
_BY_A_PERSON: set[tuple[str, str]] = set()


def known(root: Path) -> ApproverKeys:
    names = listed(root)
    return ApproverKeys({n: Ed25519Signer(public_key=k, signer_id=n) for n, k in names.items()})


def make_key(root: Path, name: str, passphrase: str, keys: Path = KEYS) -> Path:
    """Make the key of one role. An existing one is never replaced: its signatures would end."""

    names, held = listed(root), keys / f"{name}.pem"
    if name in names or held.exists():
        raise ValueError(f"{name} has a key already ({held})")
    if len(passphrase) < SHORTEST:
        raise ValueError(f"the passphrase needs at least {SHORTEST} characters")
    key = Ed25519PrivateKey.generate()
    keys.mkdir(parents=True, exist_ok=True)
    held.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(passphrase.encode()),
        )
    )
    names[name] = _signer(key, name).public_key_hex
    _BY_A_PERSON.add((name, names[name]))
    (root / ".gates").mkdir(exist_ok=True)
    (root / ".gates/people.yaml").write_text(yaml.safe_dump(names), "utf-8")
    return held


def join(root: Path, name: str, passphrase: str, keys: Path = KEYS) -> Path:
    """Let the holder of a role sign in this project, with the key they have or with a new one."""

    names, held = listed(root), keys / f"{name}.pem"
    if name in names or not held.is_file():
        return make_key(root, name, passphrase, keys)
    names[name] = unlock(name, passphrase, keys).public_key_hex
    _BY_A_PERSON.add((name, names[name]))
    (root / ".gates").mkdir(exist_ok=True)
    (root / ".gates/people.yaml").write_text(yaml.safe_dump(names), "utf-8")
    return held


def drop_strangers(root: Path, before: dict[str, str]) -> None:
    """Take out the keys that came while an agent ran a command, unless a person added them here.
    A person who did that in another window adds the key once more."""

    now = listed(root)
    kept = {
        name: key
        for name, key in now.items()
        if before.get(name) == key or (name, key) in _BY_A_PERSON
    }
    if (kept := {**before, **kept}) != now:
        (root / ".gates").mkdir(exist_ok=True)
        (root / ".gates/people.yaml").write_text(yaml.safe_dump(kept), "utf-8")


def unlock(name: str, passphrase: str, keys: Path = KEYS) -> Ed25519Signer:
    held = keys / f"{name}.pem"
    if not held.is_file():
        raise ValueError(f"{name} has no key; make one: python -m tools.flow_gates key {name}")
    try:
        key = serialization.load_pem_private_key(held.read_bytes(), passphrase.encode() or None)
    except (ValueError, TypeError) as error:
        raise ValueError(f"the passphrase does not open {held}") from error
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError(f"{held} is not an Ed25519 key")
    return _signer(key, name)


def _signer(key: Ed25519PrivateKey, name: str) -> Ed25519Signer:
    return Ed25519Signer(key.private_bytes_raw(), signer_id=name)


def with_key(root: Path) -> set[str]:
    return set(listed(root))


def listed(root: Path) -> dict[str, str]:
    path = root / ".gates/people.yaml"
    return yaml.safe_load(path.read_text("utf-8")) or {} if path.is_file() else {}
