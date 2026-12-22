from __future__ import annotations

import os

from free_cash_agent.cli import build_parser, load_env


def test_env_file_is_loaded_from_working_directory(tmp_path, monkeypatch):
    """Reviewer finding: .env was looked up next to cli.py, not where the user runs the command."""
    monkeypatch.delenv("FREE_CASH_TEST_VAR", raising=False)
    (tmp_path / ".env").write_text("FREE_CASH_TEST_VAR=loaded\n")
    monkeypatch.chdir(tmp_path)
    load_env()
    assert os.environ.get("FREE_CASH_TEST_VAR") == "loaded"
    monkeypatch.delenv("FREE_CASH_TEST_VAR")


def test_dry_run_is_the_default():
    args = build_parser().parse_args([])
    assert args.apply is False and args.backfill is False and args.days == 8


def test_main_loads_env_before_connecting(tmp_path, monkeypatch):
    """Reviewer nit: nothing checked that main() actually calls load_env()."""
    import pytest

    from free_cash_agent import gmail_client
    from free_cash_agent.cli import main

    monkeypatch.delenv("FREE_CASH_TEST_VAR", raising=False)
    (tmp_path / ".env").write_text("FREE_CASH_TEST_VAR=from-main\n")
    monkeypatch.chdir(tmp_path)

    def stop(*a, **k):
        raise RuntimeError("stop before network")

    monkeypatch.setattr(gmail_client.GmailMailbox, "connect", classmethod(stop))
    with pytest.raises(RuntimeError):
        main([])
    assert os.environ.get("FREE_CASH_TEST_VAR") == "from-main"
    monkeypatch.delenv("FREE_CASH_TEST_VAR")
