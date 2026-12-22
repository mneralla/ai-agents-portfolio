"""Mailbox access.

The agent only talks to the `Mailbox` protocol, so tests can use an in-memory
fake and the real Gmail client stays small. Note what is *not* here: there is
no remove-label, send, reply, forward, delete or archive method. The agent
cannot do those things because the code to do them does not exist.
"""

from __future__ import annotations

import base64
import io
import logging
import re
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Protocol

from .models import FREE_CASH_LABEL, USED_LABEL, Email
from .redact import normalize_spaces

log = logging.getLogger(__name__)

# gmail.readonly is enough for --dry-run. gmail.modify is the narrowest scope
# that allows adding labels, and is only requested with --apply.
SCOPE_READONLY = "https://www.googleapis.com/auth/gmail.readonly"
SCOPE_MODIFY = "https://www.googleapis.com/auth/gmail.modify"

# googleapiclient retries 429, 5xx and 403 rateLimitExceeded with exponential
# backoff when num_retries is set. Without it, one burst over Gmail's per-user
# quota crashes the run (found on the first live backfill).
RETRIES = 6

PAGE_SIZE = 100  # Gmail's maximum page size for messages.list is 500; 100 keeps calls small.

# Colors from Gmail's fixed label palette.
LABEL_COLORS = {
    FREE_CASH_LABEL: {"backgroundColor": "#16a765", "textColor": "#ffffff"},
    USED_LABEL: {"backgroundColor": "#666666", "textColor": "#ffffff"},
}


class Mailbox(Protocol):
    def search(
        self,
        query: str,
        max_results: int = 100,
        skip_threads: set[str] | None = None,
        skip_messages: set[str] | None = None,
    ) -> list[Email]: ...

    def thread_ids(self, query: str, max_results: int = 1000) -> set[str]: ...

    def thread_labels(self, thread_id: str) -> list[str]: ...

    def ensure_label(self, name: str) -> str: ...

    def add_label(self, thread_id: str, label_name: str) -> None: ...


def scopes_for(dry_run: bool) -> list[str]:
    return [SCOPE_READONLY] if dry_run else [SCOPE_MODIFY]


def token_path_for(token_file: Path, dry_run: bool) -> Path:
    """One cached token per scope.

    A token saved by a dry run only carries gmail.readonly, and google-auth
    does not re-check scopes when loading a token file. Sharing one file would
    make the first --apply run fail with 403. Separate files avoid that.
    """
    kind = "readonly" if dry_run else "modify"
    return token_file.with_name(f"{token_file.stem}.{kind}{token_file.suffix or '.json'}")


class GmailMailbox:
    """Thin wrapper over the Gmail API. Requires the `gmail` extra."""

    def __init__(self, service: Any) -> None:
        self._svc = service
        self._label_ids: dict[str, str] = {}

    @classmethod
    def connect(cls, credentials_file: Path, token_file: Path, dry_run: bool) -> GmailMailbox:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        scopes = scopes_for(dry_run)
        token_path = token_path_for(token_file, dry_run)
        creds = None
        if token_path.exists():
            creds = Credentials.from_authorized_user_file(str(token_path), scopes)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), scopes)
                creds = flow.run_local_server(port=0)
            token_path.write_text(creds.to_json())
        return cls(build("gmail", "v1", credentials=creds, cache_discovery=False))

    # -- reads ---------------------------------------------------------------
    def search(
        self,
        query: str,
        max_results: int = 100,
        skip_threads: set[str] | None = None,
        skip_messages: set[str] | None = None,
    ) -> list[Email]:
        """Full messages matching `query`, except those in `skip_threads` or `skip_messages`.

        Listing is cheap; fetching each message is what costs quota. Known
        threads are skipped before any fetch. Every matching message in the
        remaining threads is fetched, because one thread can hold several
        separate gift cards (e.g. three cards delivered together).
        """
        skip_t = skip_threads or set()
        skip_m = set(skip_messages or ())
        emails: list[Email] = []
        for ref in self._list(query, max_results):
            if ref["threadId"] in skip_t or ref["id"] in skip_m:
                continue
            skip_m.add(ref["id"])
            emails.append(self._get(ref["id"]))
        return emails

    def thread_ids(self, query: str, max_results: int = 1000) -> set[str]:
        """Thread IDs matching `query`, from list calls only (no per-message fetch)."""
        return {m["threadId"] for m in self._list(query, max_results)}

    def _list(self, query: str, max_results: int) -> list[dict]:
        """messages.list results ({id, threadId}), following nextPageToken up to max_results."""
        found: list[dict] = []
        page_token: str | None = None
        while len(found) < max_results:
            kwargs: dict[str, Any] = {
                "userId": "me",
                "q": query,
                "maxResults": min(PAGE_SIZE, max_results - len(found)),
            }
            if page_token:
                kwargs["pageToken"] = page_token
            resp = self._svc.users().messages().list(**kwargs).execute(num_retries=RETRIES)
            found += resp.get("messages", [])
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        if page_token and len(found) >= max_results:
            log.warning("search hit the %d-result cap; older matches were not read: %s", max_results, query)
        return found[:max_results]

    def thread_labels(self, thread_id: str) -> list[str]:
        thread = (
            self._svc.users()
            .threads()
            .get(userId="me", id=thread_id, format="minimal")
            .execute(num_retries=RETRIES)
        )
        ids = {lid for m in thread.get("messages", []) for lid in m.get("labelIds", [])}
        names = {v: k for k, v in self._all_labels().items()}
        return sorted(names.get(i, i) for i in ids)

    # -- writes (only labels) ------------------------------------------------
    def ensure_label(self, name: str) -> str:
        labels = self._all_labels()
        if name not in labels:
            body: dict[str, Any] = {"name": name}
            if name in LABEL_COLORS:
                body["color"] = LABEL_COLORS[name]
            created = self._svc.users().labels().create(userId="me", body=body).execute(num_retries=RETRIES)
            labels[name] = created["id"]
        return labels[name]

    def add_label(self, thread_id: str, label_name: str) -> None:
        label_id = self.ensure_label(label_name)
        self._svc.users().threads().modify(
            userId="me", id=thread_id, body={"addLabelIds": [label_id]}
        ).execute(num_retries=RETRIES)

    # -- helpers -------------------------------------------------------------
    def _all_labels(self) -> dict[str, str]:
        if not self._label_ids:
            resp = self._svc.users().labels().list(userId="me").execute(num_retries=RETRIES)
            self._label_ids = {lb["name"]: lb["id"] for lb in resp.get("labels", [])}
        return self._label_ids

    def _get(self, message_id: str) -> Email:
        msg = (
            self._svc.users()
            .messages()
            .get(userId="me", id=message_id, format="full")
            .execute(num_retries=RETRIES)
        )
        headers = {h["name"].lower(): h["value"] for h in msg["payload"].get("headers", [])}
        plain, html, attachments = self._walk(message_id, msg["payload"])
        body = pick_body(plain, html)
        names = {v: k for k, v in self._all_labels().items()}
        return Email(
            message_id=message_id,
            thread_id=msg["threadId"],
            sender=headers.get("from", ""),
            subject=headers.get("subject", ""),
            received_at=datetime.fromtimestamp(int(msg["internalDate"]) / 1000, tz=UTC),
            body=body,
            attachment_text=attachments,
            labels=[names.get(i, i) for i in msg.get("labelIds", [])],
            url=f"https://mail.google.com/mail/u/0/#all/{msg['threadId']}",
        )

    def _walk(self, message_id: str, part: dict) -> tuple[str, str, str]:
        """(plain text, HTML, attachment text) from a MIME tree."""
        plain, html, attachments = "", "", ""
        mime = part.get("mimeType", "")
        data = part.get("body", {}).get("data")
        if mime == "text/plain" and data:
            plain += base64.urlsafe_b64decode(data).decode("utf-8", "replace")
        elif mime == "text/html" and data:
            html += base64.urlsafe_b64decode(data).decode("utf-8", "replace")
        elif mime == "application/pdf" and part.get("body", {}).get("attachmentId"):
            attachments += self._pdf_text(message_id, part["body"]["attachmentId"])
        for sub in part.get("parts", []) or []:
            p, h, a = self._walk(message_id, sub)
            plain += p
            html += h
            attachments += a
        return plain, html, attachments

    def _pdf_text(self, message_id: str, attachment_id: str) -> str:
        from pypdf import PdfReader

        att = (
            self._svc.users()
            .messages()
            .attachments()
            .get(userId="me", messageId=message_id, id=attachment_id)
            .execute(num_retries=RETRIES)
        )
        raw = base64.urlsafe_b64decode(att["data"])
        reader = PdfReader(io.BytesIO(raw))
        return "\n".join(page.extract_text() or "" for page in reader.pages)


class _TextExtractor(HTMLParser):
    _SKIP = {"style", "script", "head", "title"}
    _CELLS = {"td", "th"}
    _BLOCK = re.compile(
        "address|article|blockquote|br|center|dd|div|dl|dt|footer|form|h[1-6]|header|hr|li|"
        "main|ol|p|pre|section|table|tbody|tfoot|thead|tr|ul"
    )

    def __init__(self) -> None:
        super().__init__()
        self.chunks: list[str] = []
        self._skipping = 0

    def _break(self, tag: str) -> None:
        if self._BLOCK.fullmatch(tag):
            self.chunks.append("\n")
        elif tag in self._CELLS:
            self.chunks.append(" ")

    def handle_starttag(self, tag: str, attrs: list) -> None:
        self._break(tag)
        if tag in self._SKIP:
            self._skipping += 1

    def handle_endtag(self, tag: str) -> None:
        self._break(tag)
        if tag in self._SKIP and self._skipping:
            self._skipping -= 1

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            # A line break in HTML source is just a space on screen.
            self.chunks.append(re.sub(r"[\r\n]+", " ", data))


def html_to_text(html: str) -> str:
    """Visible text of an HTML email, laid out roughly as a reader sees it. Standard library only.

    Only block elements start a new line. Text split across inline tags or
    table cells stays on one line, so `redact()` sees a card number whole even
    when each group has its own tag.
    """
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    lines = (normalize_spaces(line).strip() for line in "".join(parser.chunks).split("\n"))
    return "\n".join(line for line in lines if line)


def pick_body(plain: str, html: str) -> str:
    """The more informative of the plain-text and HTML parts.

    Many merchant emails put the real content only in HTML and ship a one-line
    "your email client does not support HTML" plain part. Reading only the
    plain part left the classifier with nothing (found on a live backfill:
    every card in a gift card thread was rejected for having no amount).
    """
    text = html_to_text(html) if html else ""
    return text if len(text.strip()) > len(plain.strip()) else plain
