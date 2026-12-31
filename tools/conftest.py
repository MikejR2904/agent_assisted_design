from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def anchors(tmp_path_factory, monkeypatch):
    """No test signs with the key of the person who runs it, or starts a real Vivado."""

    monkeypatch.setenv("NAILONG_VIVADO", "off")
    monkeypatch.setenv("NAILONG_ANCHOR_HOME", str(tmp_path_factory.mktemp("anchor")))
