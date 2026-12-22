from __future__ import annotations

from free_cash_agent.queries import CATEGORY_QUERIES, tracked_threads_query


def test_phrase_queries_match_subject_not_body():
    """Live run: full-text 'gift card' over years of mail matched thousands of newsletters."""
    import re

    for name, query in CATEGORY_QUERIES.items():
        # A from:(...) group, optionally ANDed with a phrase group (scoped to those
        # senders), is fine. Everything else must be inside subject:(...).
        rest = re.sub(r"from:\([^)]*\)(\s*\((?:[^()]|\([^()]*\))*\))?", "", query)
        rest = re.sub(r"subject:\((?:[^()]|\([^()]*\))*\)", "", rest)
        rest = re.sub(r"\bOR\b|[()\s]", "", rest)
        assert rest == "", f"{name}: phrase outside subject:/from: -> {rest!r}"


def test_tracked_threads_query_covers_both_labels():
    """Reviewer nit: the fake ignores queries, so pin the exact string."""
    assert tracked_threads_query() == "label:free-cash OR label:free-cash-used"
