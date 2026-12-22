"""The real Gmail client, against a fake Gmail service object (no network)."""

from __future__ import annotations

import base64
from pathlib import Path

from free_cash_agent.gmail_client import (
    LABEL_COLORS,
    SCOPE_MODIFY,
    SCOPE_READONLY,
    GmailMailbox,
    html_to_text,
    scopes_for,
    token_path_for,
)
from free_cash_agent.models import FREE_CASH_LABEL

RETRY_LOG: list[int] = []


class _Call:
    def __init__(self, fn):
        self._fn = fn

    def execute(self, num_retries=0):
        RETRY_LOG.append(num_retries)
        return self._fn()


class FakeGmailService:
    """Mimics googleapiclient's users().messages()... chaining for the calls we use."""

    def __init__(self, n_messages: int, page_size_cap: int = 100, payload: dict | None = None):
        self.n = n_messages
        self.payload = payload
        self.page_size_cap = page_size_cap
        self.list_calls: list[dict] = []
        self.created_labels: list[dict] = []
        self.modified: list[tuple[str, dict]] = []

    # chaining
    def users(self):
        return self

    def messages(self):
        return _Messages(self)

    def labels(self):
        return _Labels(self)

    def threads(self):
        return _Threads(self)


class _Messages:
    def __init__(self, svc):
        self.svc = svc

    def list(self, **kw):
        self.svc.list_calls.append(kw)
        start = int(kw.get("pageToken", 0))
        size = min(kw["maxResults"], self.svc.page_size_cap)
        end = min(start + size, self.svc.n)
        resp = {"messages": [{"id": f"m{i}", "threadId": f"t{i // 2}"} for i in range(start, end)]}
        if end < self.svc.n:
            resp["nextPageToken"] = str(end)
        return _Call(lambda: resp)

    def attachments(self):
        return _Attachments()

    def get(self, userId, id, format):  # noqa: A002 - mirrors the API
        body = base64.urlsafe_b64encode(b"hello").decode()
        payload = self.svc.payload or {"mimeType": "text/plain", "body": {"data": body}}
        headers = [{"name": "From", "value": "a@b.example"}, {"name": "Subject", "value": "s"}]
        return _Call(
            lambda: {
                "threadId": f"t-{id}",
                "internalDate": "1797000000000",
                "labelIds": [],
                "payload": {**payload, "headers": headers},
            }
        )


def _blank_pdf_b64() -> str:
    import io

    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(width=72, height=72)
    buf = io.BytesIO()
    w.write(buf)
    return base64.urlsafe_b64encode(buf.getvalue()).decode()


class _Attachments:
    def get(self, userId, messageId, id):  # noqa: A002
        return _Call(lambda: {"data": _blank_pdf_b64()})


class _Labels:
    def __init__(self, svc):
        self.svc = svc

    def list(self, userId):
        return _Call(lambda: {"labels": []})

    def create(self, userId, body):
        self.svc.created_labels.append(body)
        return _Call(lambda: {"id": "Label_1"})


class _Threads:
    def __init__(self, svc):
        self.svc = svc

    def get(self, userId, id, format):  # noqa: A002
        return _Call(lambda: {"messages": [{"labelIds": []}]})

    def modify(self, userId, id, body):  # noqa: A002
        self.svc.modified.append((id, body))
        return _Call(lambda: {})


def test_search_follows_pages_past_100():
    """Reviewer finding: backfill stopped at 100 results per query."""
    svc = FakeGmailService(n_messages=250)
    emails = GmailMailbox(svc).search("q", max_results=5000)
    assert len(svc.list_calls) == 3
    assert len(emails) == 250  # every page read, every message fetched


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode()


def test_search_skips_known_threads_and_messages_before_fetching():
    """Live run: fetching every message hit Gmail's per-user rate limit, so known ones are never fetched."""
    svc = FakeGmailService(n_messages=20)  # two messages per thread: m0,m1 in t0; m2,m3 in t1; ...
    emails = GmailMailbox(svc).search("q", max_results=100, skip_threads={"t0", "t1"}, skip_messages={"m5"})
    fetched = [e.message_id for e in emails]
    assert fetched == [f"m{i}" for i in range(4, 20) if i != 5]


def test_regression_search_returns_every_matching_message_in_a_thread():
    """Live run: three gift cards delivered in one thread; only the newest message was fetched."""
    svc = FakeGmailService(n_messages=6)
    fetched = {e.message_id for e in GmailMailbox(svc).search("q")}
    assert {"m0", "m1"} <= fetched  # both messages of thread t0


def test_regression_html_only_email_body_is_read():
    """Live run: the plain part was a "your client does not support HTML" stub, so the
    classifier saw no amount and rejected every card. The HTML part holds the content."""
    html = (
        "<html><head><title>t</title><style>p {color: red}</style></head><body>"
        "<p>You redeemed 12,000 points for a</p><p><b>$120.00</b> Proseware gift card</p>"
        "<script>track()</script></body></html>"
    )
    payload = {
        "mimeType": "multipart/alternative",
        "parts": [
            {"mimeType": "text/plain", "body": {"data": _b64("Your email client does not support HTML.")}},
            {"mimeType": "text/html", "body": {"data": _b64(html)}},
        ],
    }
    (email,) = GmailMailbox(FakeGmailService(n_messages=1, payload=payload)).search("q")
    assert "You redeemed 12,000 points for a\n$120.00 Proseware gift card" in email.body
    assert "does not support HTML" not in email.body
    assert "color" not in email.body and "track()" not in email.body


def test_plain_text_part_is_kept_when_it_is_the_fuller_one():
    PLAIN = "Your $40.00 Litware Coffee gift card is ready."  # noqa: N806
    payload = {
        "mimeType": "multipart/alternative",
        "parts": [
            {"mimeType": "text/plain", "body": {"data": _b64(PLAIN)}},
            {"mimeType": "text/html", "body": {"data": _b64("<p>View online</p>")}},
        ],
    }
    (email,) = GmailMailbox(FakeGmailService(n_messages=1, payload=payload)).search("q")
    assert email.body == PLAIN


def test_every_api_call_retries_on_rate_limits():
    """Live run: a 403 rateLimitExceeded crashed the backfill. Covers every call path."""
    RETRY_LOG.clear()
    svc = FakeGmailService(n_messages=3)
    mb = GmailMailbox(svc)
    mb.search("q")  # messages.list, messages.get, labels.list
    mb.thread_labels("t0")  # threads.get
    mb._pdf_text("m0", "att-1")  # messages.attachments.get
    mb.add_label("t1", FREE_CASH_LABEL)  # labels.create, threads.modify
    assert len(RETRY_LOG) >= 7
    assert all(n >= 5 for n in RETRY_LOG)


def test_thread_ids_use_list_calls_only():
    svc = FakeGmailService(n_messages=250)
    ids = GmailMailbox(svc).thread_ids("label:x", max_results=5000)
    assert len(ids) == 125  # two messages per thread in the fake
    assert len(svc.list_calls) == 3


def test_search_stops_at_cap_and_logs(caplog):
    svc = FakeGmailService(n_messages=250)
    emails = GmailMailbox(svc).search("q", max_results=120)
    assert len(emails) == 120  # stops listing at the cap
    assert "cap" in caplog.text


def test_scopes_are_least_privilege():
    """Reviewer finding: scope choice had no test."""
    assert scopes_for(dry_run=True) == [SCOPE_READONLY]
    assert scopes_for(dry_run=False) == [SCOPE_MODIFY]
    # Nothing beyond these two, so never gmail.send or full mailbox access.
    assert set(scopes_for(True) + scopes_for(False)) == {SCOPE_READONLY, SCOPE_MODIFY}


def test_token_file_is_separate_per_scope():
    """Reviewer finding: a dry-run token was reused by --apply and failed with 403."""
    base = Path("token.json")
    assert token_path_for(base, dry_run=True) == Path("token.readonly.json")
    assert token_path_for(base, dry_run=False) == Path("token.modify.json")
    assert token_path_for(base, True) != token_path_for(base, False)


def test_labels_are_created_with_their_colors():
    svc = FakeGmailService(n_messages=0)
    GmailMailbox(svc).add_label("t1", FREE_CASH_LABEL)
    assert svc.created_labels == [{"name": FREE_CASH_LABEL, "color": LABEL_COLORS[FREE_CASH_LABEL]}]
    assert svc.modified == [("t1", {"addLabelIds": ["Label_1"]})]


def test_html_to_text_uses_plain_spaces():
    """Reviewer finding: redact() normalizes too, but the body should be clean at the source."""
    html = "<p>ABCD&nbsp;EFGH&thinsp;JKLM</p><p>4111&#8239;&nbsp;2222</p>"
    assert html_to_text(html) == "ABCD EFGH JKLM\n4111 2222"
