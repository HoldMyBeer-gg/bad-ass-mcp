"""Regular expressions from the client, held to a time and a size.

Python's own `re` cannot be interrupted: one badly shaped pattern on a short
text can run for hours, and it holds the whole server while it does. The
`regex` package takes a time limit for a search, but not for reading the
pattern in, so the size is checked before that."""

from __future__ import annotations

import re
import time

import regex

MAX_PATTERN = 1000
# {1000} inside {1000} is laid out a million times over when read in.
MAX_REPEATS = 10_000
SEARCH_S = 1.0

_COUNT = re.compile(r"\{\s*(\d+)")


class Pattern:
    """A pattern whose searches together take at most SEARCH_S seconds."""

    def __init__(self, pattern: str) -> None:
        if len(pattern) > MAX_PATTERN:
            raise ValueError(f"pattern is longer than {MAX_PATTERN} characters")
        repeats = 1
        for count in _COUNT.findall(pattern):
            repeats *= max(1, int(count))
            if repeats > MAX_REPEATS:
                raise ValueError(f"pattern repeats a part more than {MAX_REPEATS} times")
        try:
            # `re` first: it refuses what only `regex` understands, so a
            # pattern means what the docs say it means.
            re.compile(pattern)
            self._rx = regex.compile(pattern)
        except (re.error, regex.error, RecursionError, OverflowError) as e:
            raise ValueError(f"pattern is not a usable regular expression: {e}") from e
        self._left = SEARCH_S

    def found_in(self, text: str) -> bool:
        start = time.monotonic()
        try:
            if self._left <= 0:
                raise TimeoutError
            return self._rx.search(text, timeout=self._left) is not None
        except TimeoutError:
            raise ValueError("pattern takes too long to search for; use a simpler one") from None
        finally:
            self._left -= time.monotonic() - start
