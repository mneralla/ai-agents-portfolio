# CLAUDE.md

Instructions for Claude Code working in this repo.

## What this repo is

A portfolio of AI agents. Each agent lives in `agents/<slug>/` as a standalone Python package with its own README, DESIGN.md, prompt.md, sample output, and offline tests. `daily-mix-agent` is a deliberate exception: it's a hosted prompt plus one tested JavaScript file (`src/rules.js`), not a Python package. This repo is public or about to be, so **treat every committed file, commit message and PR description as public**.

Agents reach `main` through a pipeline:
1. **Builder** writes code + docs on a branch `agent/<slug>` and opens a PR.
2. **Reviewer** (a separate agent that didn't write the code) reviews the PR and posts a report.
3. **The owner** merges (squash). Nobody else merges.

## Hard rules

- **Commit only as the GitHub noreply identity** (`git config user.email <id>+<login>@users.noreply.github.com`). Commit names, emails and messages are published with the repo; the scan flags any other address.
- **Never push to `main`, never merge, never change repo visibility or settings.** Work on the agent's branch (`agent/<slug>`), or on a new `fix/...` branch, and push there.
- **Never commit personal data.** No real email addresses, people's names, real merchant + amount combinations, gift card codes/PINs/card numbers, Gmail thread/message IDs or links, addresses, phone or account numbers, API keys, OAuth client files or tokens. Fixtures and samples use obviously fake data (`*.example` domains, Contoso/Fabrikam/Northwind-style names).
- **Live runs produce real data.** Output from running an agent against a real account (reports, logs, tracebacks with real subjects or senders) must never be committed, pasted into docs, or used to build fixtures. If a live run reveals a bug, reproduce it with fake data in a test.
- **Run the privacy scan before every commit** and fix every hit:
  ```bash
  AUTHOR_SURNAME=<owner surname> sh scripts/redaction_scan.sh .
  ```
  It reads real names/merchants from a private denylist outside the repo (`~/.config/ai-agents-portfolio/denylist.txt`). Never copy denylist terms into the repo, commits, or PRs.
- **Never open, print or grep local credential files** (`credentials.json`, `token*.json`, `.env`, `~/.config/anthropic/`). The scan only reads git-tracked files for this reason; don't work around it with plain `grep -r`.
- **Docs must be true of the code.** When code changes, update README/DESIGN/sample-output in the same commit. Every test named in DESIGN.md must exist. Regenerate `sample-output.md` from the fixtures rather than editing it by hand.
- **Every bug fix gets a test that fails without the fix.** Check it: revert the fix locally, confirm the test fails, restore.

## Working on an agent

```bash
cd agents/<slug>
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"          # add ,gmail or other extras for live runs
ruff check . && ruff format --check . && pytest -q
```

For `daily-mix-agent`, run `npm test && npm run sample:check` instead (Node 20+, no install).

- Tests run offline: LLM and external APIs are mocked. Never add a test that needs network or credentials.
- Live runs default to dry-run (read-only). Only run with write flags (e.g. `--apply`) when the owner explicitly asks in the current session.
- LLM calls: Anthropic Python SDK. Claude Sonnet 5.5 and Opus 5.5 reject forced tool use (`tool_choice` of type `tool`/`any`; see their migration guides); use `tool_choice: auto` with `strict: true` tools (every object `additionalProperties: false`) or structured outputs, and say in the prompt when to call the tool.

## When you finish a change

1. `ruff check`, `ruff format --check`, `pytest -q` all pass.
2. Privacy scan prints `CLEAN`.
3. Commit with a message that explains *why* (no personal data in it), push the branch.
4. If the PR's description is now out of date (test counts, judgment calls), update it with `gh api -X PATCH repos/<owner>/<repo>/pulls/<n> -F body=@file`.
5. Tell the owner what changed and that the PR needs another review before merge.
