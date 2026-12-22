#!/bin/sh
# Privacy scan for ai-agents-portfolio. Exits 1 on any hit.
#
# Usage: scripts/redaction_scan.sh [repo-root]
#
# Scans files tracked by git (git grep) plus commit metadata and messages on
# the current branch since BASE (default: main), i.e. what a push publishes.
# When there is nothing after BASE, such as on main itself, it checks the whole history.
# Ignored local files such as credentials.json, token*.json and .env are
# never opened. Hits are reported as file:line only; matched text is never
# printed, so a hit on a secret doesn't leak it into logs.
#
# Real names, merchants and places from the owner's own data are NOT kept in
# this repo. Put them, one per line, in a private file outside the repo and
# point DENYLIST at it (default: ~/.config/ai-agents-portfolio/denylist.txt).
# Set AUTHOR_SURNAME to check the author's surname appears only in the places
# that credit the author: README.md, LICENSE and index.html (the portfolio page).

ROOT="${1:-.}"
DENYLIST="${DENYLIST:-$HOME/.config/ai-agents-portfolio/denylist.txt}"
BASE="${BASE:-main}"
cd "$ROOT" || exit 2
git rev-parse --git-dir >/dev/null 2>&1 || { echo "not a git repo: $ROOT"; exit 2; }
cd "$(git rev-parse --show-toplevel)" || exit 2  # path filters below are repo-relative
hits=0
SELF=':(exclude)scripts/redaction_scan.sh'

# git grep over tracked files; print file:line only.
scan() { git grep -n -I "$@" -- . "$SELF" | cut -d: -f1,2; }
report() { if [ -n "$1" ]; then printf '%s\n' "$1" | awk -v k="$2" '{print $0 ": " k}'; hits=1; fi; }

echo "== emails not on example domains =="
out=$(git grep -n -I -o -E '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]+' -- . "$SELF" \
  | grep -vE '@[a-z0-9.-]*\.example(\.(com|org))?$|@example\.(com|org)$|noreply@(github|anthropic)\.com$' \
  | cut -d: -f1,2)
report "$out" "email address"

echo "== private denylist =="
if [ -f "$DENYLIST" ]; then
  # -w: whole words only, so short terms don't match inside ordinary words.
  report "$(scan -i -w -F -f "$DENYLIST")" "denylist term"
else
  echo "WARNING: no denylist at $DENYLIST; real-name check skipped"
fi

echo "== author surname only in README, LICENSE and index.html =="
if [ -n "$AUTHOR_SURNAME" ]; then
  report "$(scan -F "$AUTHOR_SURNAME" | grep -vE '^(README\.md|LICENSE|index\.html):')" "author surname"
else
  echo "WARNING: AUTHOR_SURNAME not set; check skipped"
fi

echo "== gmail ids / links =="
report "$(scan -E 'thread-f:|msg-f:|authuser=' )" "gmail id"
report "$(git grep -n -I -E '[0-9a-f]{16}' -- . "$SELF" ':(exclude)*/tests/*' | cut -d: -f1,2)" "16+ hex chars"
report "$(scan -F 'mail.google.com' | grep -v 'gmail_client.py:')" "gmail link"

echo "== long digit runs outside tests =="
report "$(git grep -n -I -E '\b[0-9]{3}[- ][0-9]{3}[- ][0-9]{4}\b|\b[0-9]{10,}\b' -- . "$SELF" ':(exclude)*/tests/*' | cut -d: -f1,2)" "long number"

echo "== secrets in tracked files =="
report "$(scan -E 'sk-ant-|ANTHROPIC_API_KEY=.+|"client_secret": *"|"refresh_token": *"|GOCSPX-')" "secret-like value"

echo "== credential files tracked by git =="
report "$(git ls-files | grep -E '(^|/)(credentials\.json|token[^/]*\.json|\.env)$')" "credential file is tracked"

echo "== commit identities and messages since $BASE =="
if git rev-parse -q --verify "$BASE" >/dev/null; then
  RANGE="$BASE..HEAD"
  [ -n "$(git rev-list -n 1 "$RANGE")" ] || RANGE="HEAD"
  # Every author/committer email must be a noreply address.
  out=$(git log --format='%h %ae%n%h %ce' "$RANGE" \
    | grep -vE ' [^ ]*@users\.noreply\.github\.com$| noreply@(anthropic|github)\.com$' | cut -d' ' -f1 | sort -u)
  report "$out" "commit author or committer is not a noreply address"
  if [ -f "$DENYLIST" ]; then
    out=""
    for c in $(git rev-list "$RANGE"); do
      git log -1 --format='%an%n%cn%n%B' "$c" | grep -qiwF -f "$DENYLIST" && out="$out$(git rev-parse --short "$c")
"
    done
    report "$(printf '%s' "$out" | sed '/^$/d')" "denylist term in commit name or message"
  fi
else
  echo "WARNING: base '$BASE' not found; commit metadata check skipped"
fi

[ $hits -eq 0 ] && echo "CLEAN" || { echo "HITS FOUND"; exit 1; }
