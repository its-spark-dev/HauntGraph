"""Task 14.2: filesystem confinement unit tests (no CLI)."""

from __future__ import annotations

import os

import pytest
from hauntgraph.artifact.scope import (
    DEFAULT_MAX_BYTES,
    HARD_MAX_BYTES,
    InputRejectedError,
    confine,
    effective_max_bytes,
    resolve_root,
)


def test_effective_max_bytes_is_clamped():
    assert effective_max_bytes(None) == DEFAULT_MAX_BYTES
    assert effective_max_bytes(10**9) == HARD_MAX_BYTES
    assert effective_max_bytes(10) == 10


def test_default_root_is_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert resolve_root(None) == os.path.realpath(tmp_path)


def test_inside_file_is_read_exactly(tmp_path):
    root = resolve_root(str(tmp_path))
    (tmp_path / "a.json").write_text('{"a": 1}')
    handle = confine("a.json" if False else str(tmp_path / "a.json"), root, 100, "artifact")
    assert handle.read() == b'{"a": 1}' and handle.size == 8


def test_symlink_inside_root_to_inside_target_is_allowed(tmp_path):
    root = resolve_root(str(tmp_path))
    (tmp_path / "real.json").write_text("{}")
    (tmp_path / "alias.json").symlink_to(tmp_path / "real.json")
    assert confine(str(tmp_path / "alias.json"), root, 100, "artifact").read() == b"{}"


def test_symlink_escape_and_sibling_prefix_rejected(tmp_path):
    inner = tmp_path / "root"
    inner.mkdir()
    sibling = tmp_path / "root_evil"
    sibling.mkdir()
    (sibling / "x.json").write_text("{}")
    (inner / "ln.json").symlink_to(sibling / "x.json")
    root = resolve_root(str(inner))
    for target in (str(inner / "ln.json"), str(sibling / "x.json"), str(inner)):
        with pytest.raises(InputRejectedError) as exc:
            confine(target, root, 100, "artifact")
        assert exc.value.reason == "out_of_scope"


def test_read_refuses_a_symlink_swapped_in_after_the_check(tmp_path):
    root = resolve_root(str(tmp_path))
    target = tmp_path / "a.json"
    target.write_text("{}")
    handle = confine(str(target), root, 100, "artifact")
    target.unlink()
    target.symlink_to(tmp_path / "other.json")
    (tmp_path / "other.json").write_text("{}")
    with pytest.raises(InputRejectedError):
        handle.read()


@pytest.mark.parametrize("bad", ["", "  ", "a\x00b", "http://h/x", "file:///x", "s3://b/k"])
def test_bad_path_strings(tmp_path, bad):
    with pytest.raises(InputRejectedError) as exc:
        confine(bad, resolve_root(str(tmp_path)), 100, "artifact")
    assert exc.value.reason == "invalid_path"


def test_no_expansion_of_tilde_or_env(tmp_path, monkeypatch):
    monkeypatch.setenv("HG_X", str(tmp_path))
    root = resolve_root(str(tmp_path))
    for raw in ("~/a.json", "$HG_X/a.json", "*.json"):
        with pytest.raises(InputRejectedError) as exc:
            confine(raw, root, 100, "artifact")
        assert exc.value.reason in {"missing", "out_of_scope"}
