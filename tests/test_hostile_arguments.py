"""Arguments that would hang the server or cost the user a file.

The client is trusted, but a model can still write a pattern that never
finishes or be talked into a path that belongs to something else."""

from __future__ import annotations

import asyncio
import time
from unittest.mock import patch

import pytest

from bad_ass_mcp import server
from tests.fake_backend import FakeBackend

SLOW = r"^(a|a)*$"
SLOW_TEXT = "a" * 28 + "!"
PNG = b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def backend():
    b = FakeBackend()
    with patch.object(server, "_backend", lambda: b):
        yield b


def wait(**kw):
    return asyncio.run(server.wait_for_text(**kw))


def test_a_pattern_that_never_finishes_is_stopped(backend):
    backend.type_text("txt-name", SLOW_TEXT)
    start = time.monotonic()
    got = wait(handle_id="txt-name", pattern=SLOW, timeout=0.2)
    assert time.monotonic() - start < 3
    assert got["ok"] is False
    assert "too long" in got["error"]


def test_a_slow_pattern_fails_its_step_and_not_the_sequence(backend):
    backend.type_text("txt-name", SLOW_TEXT)
    start = time.monotonic()
    steps = [
        {"action": "wait_for_text", "handle": "txt-name", "pattern": SLOW, "timeout": 0.2},
        {"action": "get_value", "handle": "txt-name"},
    ]
    results = backend.run_sequence(steps, stop_on_error=False)
    assert time.monotonic() - start < 3
    assert [r["ok"] for r in results] == [False, True]
    assert "too long" in results[0]["error"]


@pytest.mark.parametrize(
    "pattern",
    [
        "a" * 5000,
        "((a{1000}){1000}){1000}",
        "((a{ 1000 }){1000,}){1000}",
        "(" * 450 + "a" + ")" * 450,
        "(",
        "a{99999999999999999999}",
    ],
    ids=["long", "nested counts", "spaced counts", "deep", "broken", "huge count"],
)
def test_a_pattern_too_big_to_read_in_is_refused(backend, pattern):
    start = time.monotonic()
    got = wait(handle_id="txt-name", pattern=pattern, timeout=0.2)
    assert time.monotonic() - start < 1
    assert got["ok"] is False
    assert "pattern" in got["error"]


@pytest.mark.parametrize("pattern", ["^Opened", r"\d{4}-\d{2}-\d{2}", r"(?i)opened .{1,200}"])
def test_an_ordinary_pattern_still_matches(backend, pattern):
    backend.type_text("txt-name", "Opened 2026-12-29")
    got = wait(handle_id="txt-name", pattern=pattern, timeout=0.2)
    assert got == {"ok": True, "value": "Opened 2026-12-29"}


def test_a_screenshot_does_not_replace_another_kind_of_file(backend, tmp_path):
    mine = tmp_path / "notes.txt"
    mine.write_text("keep me")
    got = server.screenshot(output_path=str(mine))
    assert got["ok"] is False
    assert "not a PNG" in got["error"]
    assert mine.read_text() == "keep me"


def test_a_screenshot_does_not_follow_a_link_onto_another_file(backend, tmp_path):
    mine = tmp_path / "notes.txt"
    mine.write_text("keep me")
    link = tmp_path / "shot.png"
    try:
        link.symlink_to(mine)
    except OSError:
        pytest.skip("links need a privilege here")
    assert server.screenshot(output_path=str(link))["ok"] is False
    assert mine.read_text() == "keep me"


def test_a_screenshot_does_not_go_onto_a_folder(backend, tmp_path):
    assert server.screenshot(output_path=str(tmp_path))["ok"] is False


@pytest.mark.parametrize("before", [None, b"", PNG + b"an older shot"])
def test_a_screenshot_goes_to_a_new_an_empty_or_a_png_file(backend, tmp_path, before):
    shot = tmp_path / "shot.png"
    if before is not None:
        shot.write_bytes(before)
    assert server.screenshot(output_path=str(shot))["ok"] is True
    assert shot.read_bytes() == PNG
