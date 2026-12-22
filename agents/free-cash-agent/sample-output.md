# Sample output

A full report from `pytest` fixtures (`tests/fixtures/inbox.json`), run with `today = 2026-12-20` in `--apply` mode (the dry-run report is identical). Every merchant, address and link is invented.

What happened in this run:
- 18 emails in the fake inbox. Five of them are from 2023, so only a `--backfill` run reads them: a thread holding three gift cards and a reminder (three items; see `test_regression_one_item_per_card_in_a_multi_card_thread`), and a gift card someone else sent.
- 3 discarded by the prefilter (a sweepstakes, a 25% off promo and a "your credit was redeemed" notice), 1 by the classifier (an ad credit that requires spending).
- 2 new items found and labelled; 2 already-labelled items loaded from earlier runs.
- 1 previously tracked airline credit auto-marked used, because a later email says it was redeemed.
- 2 gift cards the user had marked used are never shown, including one where the user put the Used label on a different message in the same thread.
- A reminder email arriving in an already-tracked gift card's thread is not counted as a new item.
- The survey payout code and card number in the fixture never appear below.

---

# Free cash report — Dec 20, 2026

## Expiring in the next 30 days

- **NEW** Contoso Research (Survey payout) — $30.00, expires Jan 09, 2027 [Open email](https://mail.example/thread/t-survey)

## All active free cash

| Item | Amount | Expiry | Email |
|---|---|---|---|
| **NEW** Contoso Research (Survey payout) | $30.00 | Jan 09, 2027 | [Open email](https://mail.example/thread/t-survey) |
| Litware Coffee (Gift card) | $40.00 | Feb 03, 2027 | [Open email](https://mail.example/thread/t-coffee) |
| **NEW** Tailspin Books (Gift card) | $40.00 | Feb 28, 2027 | [Open email](https://mail.example/thread/t-pdf) |

Approximate total: **$110.00** (face value, not checked balances).

## Auto-marked used

- Fabrikam Air — $200.00 (a later email shows it was redeemed)

## Reminder dates

- Contoso Research — $30.00: remind on Dec 26, Jan 06
- Litware Coffee — $40.00: remind on Jan 20, Jan 31

Used one? Add the gray "Free cash/Used" label to its email in Gmail and it won't come up again.
