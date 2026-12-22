"""Make sure codes, PINs and card numbers never reach a report or a log.

The rule from the hosted agent was "never include gift card numbers, codes or
PINs in any message". Here it is enforced in code: every string that leaves
the agent passes through `redact()`.
"""

from __future__ import annotations

import re

_PATTERNS: list[re.Pattern[str]] = [
    # Labelled secrets: "PIN: 1234", "code: ABCD-EFGH", "Card number 6006..."
    re.compile(
        r"(?i)\b(pin|code|claim code|gift card code|card number|security code|redemption code)"
        r"\s*[:#]?\s*[A-Z0-9][A-Z0-9 \-]{3,}"
    ),
    # Long digit runs (card numbers), with optional spaces/dashes.
    re.compile(r"\b(?:\d[ -]?){12,19}\b"),
    # Grouped alphanumeric codes like ABCD-EFGH-IJKL or ABCD EFGH IJKL.
    re.compile(r"\b[A-Z0-9]{4}(?:[ -][A-Z0-9]{4}){2,}\b"),
]

MASK = "[redacted]"

# Every horizontal space Unicode has (nbsp, thin, narrow, tab...) plus the
# zero-width space, in runs. Line breaks are kept.
_SPACES = re.compile(r"(?:[^\S\r\n]|\u200b)+")
# Invisible characters that can sit inside a code: soft hyphen, joiners, BOM.
_INVISIBLE = re.compile(r"[\u00ad\u200c\u200d\u2060\ufeff]")
# Hyphen look-alikes. The em dash is left alone: it is punctuation, not a separator.
_HYPHENS = re.compile(r"[\u2010-\u2013\u2212]")


def normalize_spaces(text: str) -> str:
    """Plain single spaces and hyphens, so a code can't slip past the patterns on its separators."""
    return _HYPHENS.sub("-", _SPACES.sub(" ", _INVISIBLE.sub("", text)))


def redact(text: str) -> str:
    text = normalize_spaces(text)
    for pattern in _PATTERNS:
        text = pattern.sub(MASK, text)
    return text
