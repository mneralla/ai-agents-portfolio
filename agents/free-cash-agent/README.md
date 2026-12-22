# Free Cash Agent

Gift cards, survey payouts, store credit and travel vouchers arrive by email and are easy to forget. This agent searches a Gmail inbox for money the user has already been given but hasn't used, labels each item in Gmail, keeps a running list across runs, and flags anything that is about to expire. This package only reads mail and adds labels: it has no code to send, delete or redeem anything, and it never puts gift card codes or PINs in its output.

It started as a hosted Claude agent (a weekly scheduled task with a Gmail connection). This folder is the same design rebuilt as a standalone Python package with tests.

```mermaid
flowchart TD
    A[Search Gmail<br/>6 category queries<br/>last 8 days, or all history with --backfill] --> B{Already labelled<br/>Free cash or Used?}
    B -- yes --> SKIP[Skip]
    B -- no --> C{Prefilter<br/>sweepstakes / % off /<br/>was redeemed in subject?}
    C -- yes --> DROP[Discard, count reason]
    C -- no --> D[Claude classifies<br/>strict tool call<br/>validated by pydantic]
    D -- not real money, or a gift<br/>card the user bought --> DROP
    D -- real money --> E[Add 'Free cash' label]
    E --> F[Load active list<br/>label:free-cash minus label:free-cash-used]
    F --> G{Later 'was redeemed'<br/>email, same sender<br/>and amount?}
    G -- yes --> H[Add 'Free cash/Used' label]
    G -- no --> I[Expiry check<br/>past date: Expired section<br/>urgent &lt;3 days<br/>reminders at 14 and 3 days]
    I --> J["Markdown report<br/>every string passes through redact()"]
```

## Try the demo

Sort seven invented emails and see what the agent decides, and why.

**[Open the live demo](https://mneralla.github.io/ai-agents-portfolio/agents/free-cash-agent/demo/index.html)**, or run it on your computer:

```bash
# from the repository root, then open http://localhost:8000/agents/free-cash-agent/demo/
python3 -m http.server --bind 127.0.0.1
```

It replays answers from the test fixtures and doesn't call a model. `tests/test_demo.py` checks the emails, decisions and amounts against the code.

## Use it yourself

Three ways to run it, from no code to full code. Pick one.

| | **A. In the Claude app** | **B. With Claude Code** | **C. Python, by hand** |
|---|---|---|---|
| Best for | Anyone; no install | Developers who want Claude to set it up | Developers who want full control |
| You need | A Claude plan with connectors and scheduled tasks | Claude Code, Python 3.11+, a Google Cloud OAuth client, Anthropic API credits | Same as B |
| Runs | Weekly, in the cloud | On your computer, when you run it | On your computer, when you run it |
| Setup time | ~5 min | ~15–20 min | ~20–30 min |

**What it can touch:**
- **B and C (Python):** enforced in code. It reads your mail and, only with `--apply`, adds two Gmail labels (`Free cash`, `Free cash/Used`). The code has no way to send, reply, forward, archive or delete email or remove a label, and it redacts gift card codes and PINs before the model sees anything.
- **A (Claude app):** enforced only by the prompt. Claude's Gmail connector itself *can* send, reply, forward and change labels, and Claude reads emails in full, codes included. The prompt forbids all of that, but a model following instructions is not the same as code that can't do it. In Claude's connector settings, keep Gmail's send, reply, forward, archive and delete/trash actions set to ask for your approval (or turned off), so an unattended scheduled run can't take them. If you turn labelling on, allow the label action: adding a label is also a write, and a weekly run that has to wait for approval can't build its memory.

Start read-only in every option and check a report or two before allowing labels.

### A. In the Claude app (no code)

1. Connect Gmail to Claude: see Anthropic's guides to [connectors](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities) and the [Google Workspace connectors](https://support.claude.com/en/articles/10166901-use-google-workspace-connectors). On Team and Enterprise plans an admin may need to enable it first.
2. Open [`prompt-template.md`](prompt-template.md), copy the prompt in the box, and replace `<your Gmail address>`.
3. For the first run, set `Look back: all history` and keep `Labelling: off`. Paste it into a new chat and run it once.
4. If the report looks right, run it once more with `Look back: all history` and `Labelling: on`. This labels the backlog, the old forgotten cards that are the main point of the agent. Skip it and they never appear in a weekly report.
5. Then ask Claude to make it a weekly [scheduled task](https://support.claude.com/en/articles/13854387-schedule-recurring-tasks-in-claude-cowork) with `Look back: 8 days` and `Labelling: on`.

**Labels are the agent's memory.** Each scheduled run starts fresh, so the Gmail labels are the only way it remembers what it found before and what you've used. With `Labelling: off`, each report only covers its look-back window, and "this one is used" can't carry over to next week.

The hosted version relies on the model following the prompt. The Python version (B and C) enforces the same rules in tested code.

### B. With Claude Code

[Install Claude Code](https://code.claude.com/docs/en/quickstart), open it in an empty folder, and paste:

> Clone this repository: `<repository URL>`. Read `agents/free-cash-agent/README.md`. Set up the package in `agents/free-cash-agent` with Python 3.11+ and the `gmail` extra. Walk me through creating a Google Cloud OAuth client (Desktop app, Gmail API enabled) and saving it as `credentials.json` in `agents/free-cash-agent`, the folder you'll run `free-cash` from; I'll do the browser steps. Then run `free-cash --backfill` (dry-run only, never `--apply` unless I ask) and show me the report. Don't print any gift card codes, PINs or email addresses.

Claude Code will ask before running commands. Your Anthropic credentials come from the `ANTHROPIC_API_KEY` in `.env` (see `.env.example`) or an `ant auth login` profile.

### C. Python, by hand

Follow the Quickstart below.

## Quickstart

```bash
cd agents/free-cash-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[gmail,dev]"
cp .env.example .env   # add your ANTHROPIC_API_KEY (the CLI loads .env automatically)
```

Create a Google Cloud OAuth client (Desktop app) with the Gmail API enabled, save it as `credentials.json` in this folder (or point `GMAIL_CREDENTIALS_FILE` at it), then:

```bash
free-cash --backfill          # first run: all history, dry-run, prints the report
free-cash --backfill --apply  # same, and writes Gmail labels
free-cash --apply             # weekly: last 8 days + everything already labelled
```

Dry-run is the default and only requests the `gmail.readonly` scope. `--apply` requests `gmail.modify`, the narrowest scope that can add labels. Each scope gets its own cached token (`token.readonly.json`, `token.modify.json`), so your first `--apply` run asks for consent once more.

Run the tests (offline: Gmail and Claude are both faked):

```bash
pytest
```

## Sample output

From the test fixtures (all merchants invented):

```markdown
## All active free cash

| Item | Amount | Expiry | Email |
|---|---|---|---|
| **NEW** Contoso Research (Survey payout) | $30.00 | Jan 09, 2027 | [Open email](…) |
| Litware Coffee (Gift card) | $40.00 | Feb 03, 2027 | [Open email](…) |
| **NEW** Tailspin Books (Gift card) | $40.00 | Feb 28, 2027 | [Open email](…) |

Approximate total: **$110.00** (face value, not checked balances).

## Auto-marked used

- Fabrikam Air — $200.00 (a later email shows it was redeemed)
```

Full run: [sample-output.md](sample-output.md).

## How it's built

| Module | Responsibility |
|---|---|
| `queries.py` | Gmail search strings: six subject-scoped category queries, the tracked-threads query, the active-list query, the redemption query |
| `prefilter.py` | Deterministic subject-line rules that drop sweepstakes, discount and "credit was redeemed" emails before any LLM call |
| `classifier.py` | The single LLM step: Claude answers through a strict tool (schema enforced by the API), then pydantic validates it |
| `agent.py` | Orchestration: find new items (one per card, even when a thread holds several), label them, load the active list, auto-detect redeemed credits, compute expiry |
| `expiry.py` | Pure date logic: expired items, urgent window, 30-day report window, 14- and 3-day reminder dates |
| `redact.py` | Masks codes, PINs and card numbers; applied to text sent to the model and to the final report |
| `report.py` | Renders the Markdown report |
| `gmail_client.py` | `Mailbox` protocol plus the Gmail API implementation: paginated search, per-scope tokens, label colors, HTML and PDF attachment text |
| `cli.py` | `free-cash` command |

Design decisions and trade-offs are in [DESIGN.md](DESIGN.md). The original hosted agent's instructions are in [prompt.md](prompt.md).

## Differences from the hosted version

This compares the Python package with the original hosted agent in [prompt.md](prompt.md). [prompt-template.md](prompt-template.md) is a newer, reusable version of that prompt that already includes the rules learned from live testing.

- **Reminders:** the hosted agent creates one-time scheduled reminders and sends push notifications. This version lists the reminder dates in its report but does not schedule or send anything.
- **Marking items used:** the hosted agent also accepts a chat reply ("the coffee card is used"). Here, add the `Free cash/Used` label in Gmail.
- **Partly used cards:** the hosted agent can note "partly used" from a chat reply. This version has no partial-balance state.
- **Search coverage:** the hosted agent also looks for Zelle payments, FSA/HSA and expense reimbursements, employer reward points, and platform account balances (ride-share, delivery, app stores). The six queries in `queries.py` cover gift cards, survey payouts, credits and refunds, Venmo/PayPal/Cash App, rewards and points, and settlements.

## Limitations

- Amounts are face value from the email. The agent never checks live balances, because that would require entering card numbers on merchant sites.
- Auto-detecting "used" depends on the merchant sending a redemption email; most gift card issuers don't. The amount redeemed must equal the item's amount, so credit spent in parts stays listed until you label it used.
- Receipts for gift cards you bought are discarded, including ones you bought for yourself.
- Each run re-classifies the items on the active list (a few LLM calls per item per week). Fine for a personal inbox, but a cache would be needed at larger scale.
- Searches are capped per query (200 for weekly runs, 5,000 for `--backfill`, 1,000 for the active list, 5,000 for the tracked-threads lookup). Hitting a cap is logged, not silent.
- Labels apply to whole Gmail conversations. When one thread holds several cards, each is listed separately, but marking the thread used retires all of them.
- A reminder that arrives in a different Gmail thread from the original card is listed as a second item and counted twice in the total. Only reminders in the same thread are merged.
- Phrase searches match subject lines only, to keep API usage and cost down on large inboxes. A gift card whose subject doesn't mention it is missed unless it comes from a known payout sender.
- Gmail only.
