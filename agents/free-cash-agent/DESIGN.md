# Design notes

## Goal and boundaries

Find money in an inbox that already belongs to the user (gift cards, payouts, credits, points), keep a running list, and warn before anything expires. Out of scope by design: redeeming, checking balances, replying, or anything that moves money.

## Key decisions

### State lives in Gmail labels, not a database
**Chose:** two labels. `Free cash` marks an item; `Free cash/Used` retires it. The active list is a single search: `label:free-cash -label:free-cash-used`.
**Rejected:** a local SQLite/JSON store.
**Why:** the user can see and edit the state in the app they already use. Marking something used is one click in Gmail, with no separate UI to build. Each run is stateless and can be re-run safely. The trade-off is that items on the active list are re-classified every run instead of being read from a cache.

### Labels are per thread, items are per card
**Chose:** one item per gift card message. A thread can hold several separate cards (a rewards program delivered three in one conversation), so items are keyed by message, while labels stay on the thread. Every delivery email counts as its own card, even when two cards have the same value and identical text. A reminder email (the classifier's `is_reminder` flag) is merged into a delivery of the same merchant and value in the same thread, and kept only if that delivery isn't found.
**Rejected:** telling cards apart by their codes or by the email text. On the live case the codes weren't in the email at all (only behind a link), and the two equal-value emails had identical text, so either approach merged two real cards into one.
**Why:** for a "money you forgot" list, showing a duplicate is cheaper than hiding a card. The trade-off: an identical delivery email sent twice counts as two items, and because Gmail labels whole conversations, marking one card in a multi-card thread used retires all of them. (`test_regression_one_item_per_card_in_a_multi_card_thread`, `test_reminder_in_a_multi_card_thread_is_not_another_card`, `test_reminder_is_kept_when_its_delivery_is_missing`, `test_regression_labelled_multi_card_thread_keeps_every_card`, `test_multi_card_thread_is_labelled_once`, `test_used_label_retires_every_card_in_the_thread`)

### The agent can add labels but never remove them
**Chose:** the `Mailbox` protocol has `add_label` and no `remove_label`, `send`, `delete` or `archive`.
**Why:** the user's "this is used" decision must be permanent, and the safest way to guarantee a rule is to leave the code for the forbidden action out entirely. `test_real_gmail_client_has_no_destructive_methods` checks both the real `GmailMailbox` and the `Mailbox` protocol.

### LLM for judgment only
**Chose:** one LLM call per candidate email, answered through a `strict: true` tool whose schema the API enforces, then validated again with pydantic. Current models don't allow forcing a tool call (`tool_choice` must be `auto`), so the prompt tells the model to always call it; a text reply is skipped and counted as an error. Searching, dedup, label logic, dates, totals and redaction are plain Python.
**Rejected:** letting the model drive the whole loop (search, decide, label) as a tool-using agent.
**Why:** the hard part is judgment: "is a $300 ad credit free money?" (no, it requires spending first). The rest is deterministic and should be testable without a model. Invalid model output raises `ClassificationError`, and the email is skipped and counted rather than guessed at.

### Cheap prefilter before the model
**Chose:** subject-line regexes for sweepstakes ("enter to win", "chance to win") and discounts ("25% off").
**Rejected:** also scanning bodies.
**Why:** real gift card emails often carry marketing footers like "20% off your next order", so matching bodies would throw away real items (`test_prefilter_checks_subject_only`). Subject lines are a cleaner signal, and anything subtler goes to the classifier.

### Incremental scan plus one-time backfill
**Chose:** weekly runs search the last 8 days (one day of overlap with the weekly schedule). `--backfill` searches all history once.
**Why:** see the first failure case below.

### Redaction at both boundaries
**Chose:** `redact()` runs on email text *before* it is sent to the model, and on the final report.
**Why:** the model never needs a code to classify an email, so it never sees one, and the report can't leak one even if a merchant name somehow contains it (a test injects exactly that).

The patterns expect a plain space or hyphen between groups, so `redact()` first normalizes the text: every Unicode space becomes one normal space, hyphen look-alikes become `-`, and invisible characters are removed. The subject and sender lines are redacted as well as the body and attachments. Redaction is still pattern-based: a code in an unusual format, with no label like "code" or "PIN" near it, can get through.

### Least-privilege scopes
Dry-run (the default) requests `gmail.readonly`. `--apply` requests `gmail.modify`, the narrowest scope that allows adding labels. The agent never asks for `gmail.send` or full mail access (`test_scopes_are_least_privilege`).

Each scope has its own token file. google-auth does not re-check scopes when it loads a cached token, so a shared file would let a read-only token from a dry run be reused by `--apply`, which then fails with a 403 on the first label write (`test_token_file_is_separate_per_scope`).

### Expiry rules
- Reminders are only computed for items expiring within 60 days. Further out, a later weekly run will catch them.
- Reminder dates are 14 and 3 days before expiry, skipping dates already past.
- Under 3 days counts as urgent and goes at the top of the report instead of getting a reminder.
- Items past their expiry date move to an "Expired" section and don't count toward the total. An item is still active on the date itself. Expired items stay in that section until the user labels them used, in case the merchant will still honor them. (`test_regression_expired_items_leave_the_active_list`)
- `expires_on` is only set if a date is stated in the email or its attachment. The system prompt forbids guessing.

## Failure cases we hit

These came from running the hosted version on a real inbox. Each has a regression test.

1. **A one-year search window missed an old voucher.** The first sweep only looked at the past year, and a gift voucher from about two years earlier, with no expiry, was missed. → `--backfill` searches all history; weekly runs stay at 8 days, and the active list comes from labels, not the date window. (`test_regression_backfill_finds_vouchers_older_than_a_year`, `test_regression_old_labelled_items_stay_on_the_list`)
2. **Redeemed travel credits looked available.** An airline sent a "trip credit" email and, later, a "your trip credit was redeemed" email. Treated separately, the first looked like unused money. → For each active item, search later mail from the same sender domain for redemption language, and auto-apply `Free cash/Used` when one confirms the item was used. (`test_regression_redeemed_credit_is_auto_marked_used`) How a notice is recognized and matched was tightened later; see *Redemption notices were read as unused credit*.
3. **The amount and expiry were only in a PDF.** One voucher's email body said "see attached". → Extract PDF text and send it to the classifier with the body. (`test_regression_attachment_text_is_sent_to_the_model`)
4. **Noise outnumbered signal.** Most matches for "gift card" were sweepstakes, review-for-a-chance-to-win emails and spend-to-get credits. → A subject-line prefilter for sweepstakes and discounts, plus explicit DISCARD rules in the system prompt. The prefilter rules and the classifier's discard path are tested (`test_sweepstakes_and_discounts_never_reach_the_llm`, `test_spend_to_get_credit_is_discarded_by_classifier`). The prompt's other DISCARD rules (newsletters, receipts, scams) depend on the model and are not unit-tested; an eval set is listed under "What I'd do next".

## Found in review

The first review of this agent (by a separate reviewer agent that had not seen the build) found issues the Builder's own tests missed. Each now has a test.

- **NEW markers vanished in `--apply` mode.** New items were labelled, then re-loaded from the label search as "old". New items are now merged directly and skipped by the label search, which also stops them being classified twice. (`test_regression_new_markers_survive_apply_mode`, `test_new_items_are_classified_once`)
- **A dry-run token broke `--apply`.** See *Least-privilege scopes*.
- **Search stopped at 100 results.** `messages.list` pages via `nextPageToken`; the client now follows pages up to a per-query cap and logs when the cap is hit. (`test_search_follows_pages_past_100`, `test_search_stops_at_cap_and_logs`)
- **Three guardrails had no test:** the thread-wide Used check, "no destructive methods" on the real client, and the scope choice. (`test_used_label_on_any_message_in_thread_retires_it`, `test_real_gmail_client_has_no_destructive_methods`, `test_scopes_are_least_privilege`)
- **New mail in an already-tracked thread was counted as new.** New-mail detection now skips any thread that already carries either label, using one ID-only listing call per run rather than a lookup per message. (`test_new_mail_in_an_already_tracked_thread_is_not_new`, `test_thread_ids_use_list_calls_only`)
- **`.env` was never loaded**, then only from the package folder. The CLI now loads it from the working directory. (`test_env_file_is_loaded_from_working_directory`)
- Also: classification errors are redacted before logging (`test_classification_errors_are_redacted_before_logging`), and labels are created with their colors (`test_labels_are_created_with_their_colors`).

A second review round caught that this section first overstated test coverage, and that a scope re-check added alongside the per-scope token files did nothing (google-auth copies the requested scopes onto a loaded token, so the check compared them with themselves). The check was removed; the per-scope files are the actual fix.

## Found in live testing

The first run against a real inbox (full-history backfill, dry-run) failed within seconds with `403 rateLimitExceeded`: Gmail's per-user quota is counted in units per minute, each message fetch costs units, and the client fetched every matching message back to back. Offline tests could not catch this, or the other problems below. Each fix has a test:

- **Retries with backoff.** Every API call passes `num_retries`, so `googleapiclient` backs off and retries on 429, 5xx and 403 rate-limit responses. (`test_every_api_call_retries_on_rate_limits`)
- **Fetch less.** Listing is cheap; fetching is what costs quota. Search skips threads that are already tracked and messages already seen this run before fetching anything. (`test_search_skips_known_threads_and_messages_before_fetching`) It first fetched only one message per thread, but that hid cards; see *Several gift cards in one thread* below.
- **No forced tool use.** The first classifier call to `claude-sonnet-5-5` (the default model) returned `400: tool_choice type "tool" and "any" are not supported for this model`. Anthropic's Sonnet 5.5 and Opus 5.5 migration guides document this; the replacement they give is `tool_choice: auto` with a `strict: true` tool (API-enforced schema; every object needs `additionalProperties: false`) plus an instruction to always call it. We write nullable fields as `anyOf` with null (`["string", "null"]` type arrays are also accepted). (`test_request_avoids_forced_tool_use_and_uses_strict_schema`, `test_strict_schema_follows_documented_subset`)
- **The model left out optional fields.** The first full backfill finished, but every active item showed the sender domain as the merchant, the default "Gift card" category and often no amount. The model's `reason` named the merchant and amount correctly, but strict mode only guarantees the fields listed in `required`, and only three were. Every field is now required, with "unknown" sent as an explicit null. Without this, new items with an amount could also be dropped by the KEEP rule. (`test_regression_every_schema_field_is_required`)
- **HTML-only emails looked empty.** A later backfill missed a thread of three gift cards. Each email's plain-text part was a one-line "your email client does not support HTML" stub, and the client read only plain text, so the classifier saw no amount and rejected every card. The client now converts the HTML part to text (standard library `html.parser`, scripts and styles dropped) and uses whichever version has more text. The prompt didn't need changing: given the HTML text, the classifier accepted all three cards. (`test_regression_html_only_email_body_is_read`, `test_plain_text_part_is_kept_when_it_is_the_fuller_one`)
- **Several gift cards in one thread.** The same thread held three separate cards, two of them the same value. Search fetched one message per thread and items were keyed by thread, so at most one card could ever be reported. Search now returns every matching message in new threads, and items are per card (see *Labels are per thread, items are per card*). (`test_regression_search_returns_every_matching_message_in_a_thread`, `test_regression_one_item_per_card_in_a_multi_card_thread`) The fixture for this is a points-redemption gift card thread, like the live case.
- **Expired credit was listed as active.** Expiry dates only drove warnings, so an item past its date stayed in the active list and the total. See *Expiry rules*. (`test_regression_expired_items_leave_the_active_list`)
- **Redemption notices were read as unused credit.** An airline's "your trip credit was redeemed" email gave the amount redeemed but no remaining balance. The model described it as used in `reason` but answered `fully_used=false`, so the credit stayed active and the notice could be listed as a second credit. A subject saying a credit, gift card or voucher was redeemed is now recognized in code (`is_redemption_notice`), unless the email mentions a balance, in which case the classifier decides. The prompt covers the same case for other wordings. (`test_regression_notice_the_model_calls_unused_still_retires_the_credit`, `test_redemption_notice_rule_leaves_real_money_to_the_classifier`)
- **Redemptions were matched by merchant only.** With notices recognized reliably, one small redemption would have retired every credit from that merchant. Each notice now retires at most one item, of the same amount; if either amount is unknown, it must be the only candidate. A thread gets the Used label only once every card in it is used. Trade-off: a credit spent in several parts, or several credits redeemed in one notice, stays listed until the user marks it used. (`test_redemption_only_retires_one_credit_of_the_same_value`, `test_redemption_without_an_amount_needs_a_single_candidate`, `test_thread_is_not_labelled_used_while_a_card_in_it_is_unused`)
- **Gift cards bought for someone else were reported.** Some merchants reuse the "you've received a gift card" wording on the buyer's receipt. The classifier now has to answer a separate required question, `is_gift_purchase`, decided by whether the recipient of the email paid, and the KEEP rule rejects the email if the answer is yes, whatever `is_free_cash` says. An order number alone doesn't count, because emails about gifts from other people often show one; the first version of the prompt got this wrong. Tests cover the rule and the request, not the model's judgment, which needs the eval set below. Trade-off: the receipt for a card the user bought for themselves is also discarded. (`test_regression_gift_cards_the_user_bought_are_not_free_cash`, `test_model_is_asked_whether_the_user_bought_the_gift_card`, `test_regression_prompt_decides_gift_purchases_by_who_paid`, `test_gift_from_someone_else_is_kept_despite_an_order_number`)
- **HTML let codes past redaction.** (Found in review of the HTML change, before any merge.) `&nbsp;` decodes to a non-breaking space, which the redaction patterns didn't match, and groups in separate tags were put on separate lines, so codes and card numbers could reach the model. `redact()` now normalizes separators (see *Redaction at both boundaries*), and `html_to_text` only starts a new line at block elements. The subject line also went to the model unredacted; it no longer does. (`test_regression_codes_in_html_never_reach_the_model`, `test_regression_unicode_separated_codes_are_redacted_everywhere`, `test_invisible_characters_inside_a_code_do_not_hide_it`)
- **Subject-scoped queries.** Phrase searches like "gift card" now match the subject only; payout platforms are matched by sender domain. Full-text matching pulled in years of newsletters that mention gift cards, which also meant thousands of needless classifier calls. Trade-off: a real gift card whose subject never names it is only found if it comes from a known payout sender. (`test_phrase_queries_match_subject_not_body`)

## What I'd do next

- Cache classifications by message ID to avoid re-classifying active items every run. Items are now per card, so the active list classifies every labelled message, not one per thread, which makes the cache more worthwhile.
- Merge the same credit when it arrives in separate threads (e.g. an issue email and a later reminder with a different subject). Today only reminders in the same thread are merged.
- Optional calendar (.ics) output for reminder dates.
- A small eval set of real-looking (synthetic) emails to measure classifier precision and recall when changing prompts or models.
