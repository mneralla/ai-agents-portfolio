# Design notes

## Goal and boundaries

Remove the slow part of making a mashup, which is finding two popular songs that share a key and a speed. Listening, choosing, mixing and posting stay with a person.

## Key decisions

### A prompt, not a Python app
**Chose:** keep the agent as a scheduled Claude prompt, and write only the matching rules as code.
**Rejected:** a full Python rebuild like the [Free Cash Agent](../free-cash-agent/).
**Why:** most of the work is reading chart websites that change their layout, which a model handles and a scraper would keep breaking on. The part with exact right and wrong answers is the matching, so that part is code with tests. The trade-off is that the hosted agent follows the rules by instruction and is not forced to by `rules.js`.

### No TikTok login and no scraping of TikTok
**Chose:** public sites that publish US TikTok charts.
**Rejected:** logging in with the owner's account, or automating TikTok pages.
**Why:** TikTok's terms bar automated extraction, and the account at risk is the one the mixes are posted from. A daily screenshot would have been the most accurate source, but it would make a person do the agent's job every day. The chart sites have their own terms, so check them before running this at any scale.

### Trending means TikTok; popular can mean Spotify
A main song must be on a US TikTok list that day. A match only has to be popular in the US, on either chart. The trending song brings the audience; its partner only needs to be one people already like.
(`a match doesn't need to be on TikTok, but must be popular somewhere in the US`)

### Ranking order
Key, then BPM, then TikTok, then US Spotify. A hit in a slightly worse key ranks below a lesser-known song in the same key, because a clash can be heard and a chart position can't.
(`order: key, then BPM band, then TikTok, then US Spotify`)

BPM is compared in bands (0–5, 6–10, 11–12) so that a one-beat difference doesn't outrank a much more popular song.

### A disputed key goes last, not away
When websites disagree on a match's key, the song is kept below the solid matches with a note and its usual details, because the person can settle it by ear in seconds. It never counts towards the three matches a song needs. A trending song with a disputed key is still skipped, since every match under it would depend on a guess.
(`a match with a disputed key goes to the bottom, with a note and its details`, `a disputed match is a fourth, and never one of the three a song needs`)

### Repeat until it's made
A pair keeps coming back while it ranks, because a song can trend for weeks and an unused idea is still a good one. Once it's marked "Mixed it", it never returns, in either order.
(`a mixed pair never comes back, in either order`)

### Listening history is a tag, not a ranking
The report notes songs the owner already plays, from Spotify's recent plays. It never changes the picks, which are for an audience, and the history itself isn't logged.

### Say what was skipped
Every higher-ranked song that was passed over is listed with a reason. Without it, a missing #1 looks like a bug.
(`regression: every higher-ranked song that was passed over has a reason`)

## Measuring the trend source

To check the source, its list was compared with what TikTok showed in its own app under "Hot, United States" that day. Sounds that aren't songs were removed, leaving 18.

| Source | Songs found, of 18 |
|---|---|
| First list tried | 5 (28%) |
| US Popular and US Viral charts, the current main source | 10 (56%) |
| Those charts plus the backup list and US Spotify | 12 (67%) |

This is one day and 18 songs. The 67% combination was picked after seeing the answers, so it probably flatters itself. It needs repeating on a new day before it means much.

## Failure cases we hit

1. **A ±10 BPM limit would have ruled out a proven mix.** A mashup that had already done well for the owner pairs songs 11 BPM apart. The limit is now 12, and gaps over 10 BPM or 8% carry a warning. (`regression: an 11 BPM gap is allowed, with a warning`)
2. **A wrong key pairing.** An early draft paired a 1B song with a 12A one. Neighbours must share a letter, and changing the letter only works on the same number. (`regression: 1B does not fit 12A`)
3. **A song in 12/8.** One recommended song fit on key and BPM but had a 12/8 beat and a key change. Trending songs now have to be in 4/4. The rule was first written for trending songs only, and a review of a real run showed matches could still slip through. (`regression: matches must be in 4/4 too, not only the trending song`)
4. **The same pair listed twice.** Two trending songs fit each other, so each appeared under the other and used up a slot. (`regression: no pair appears twice in one report`)
5. **Searches that made playlists.** Asking Spotify's connector for a key, a BPM or several songs at once generated an AI playlist instead of results. The prompt now allows one song per search. This rule isn't covered by a test, because it lives only in the prompt.

## Found in review

A separate reviewer agent checked this folder before merge and found problems the Builder's tests had missed:

- **The code was looser than the prompt.** Sounds could still be suggested as matches, and so could songs with disputed keys, with no warning. (`holiday songs, sounds, odd beats and key changes are out in both roles`, `a match with a disputed key goes to the bottom, with a note and its details`)
- **An unconfirmed beat was only flagged on the match,** not when the trending song was the unknown one. (`an unconfirmed beat on the trending song is flagged on its matches`)
- **The three-match rule had no test,** and its reason could be wrong. (`a song with fewer than three matches is skipped, not shown short`, `a song left short only by the no-repeat rule gets that reason`)
- **The headline ignored the disputed-key rule.** Once a song's three solid matches were mixed, the report page featured its disputed one with no note. (`regression: the page headline prefers a settled key on any song over a disputed one`)
- **The prompt template had lost the key-name table.** A Camelot code in the chart address opens the wrong chart without an error.
- **The demo command exposed the whole folder to the local network,** including ignored credential files. It now listens on this computer only.

## What isn't proven yet

- The prompt has completed real runs and updated the report page by itself, but it doesn't have weeks of daily runs behind it.
- The labels New, Rising, Steady and Fading need seven days of history, so they haven't been used.
- Nothing automatic compares a hosted run with `rules.js`.

## What I'd do next

- Repeat the source comparison on several days.
- Run `rules.js` on each day's report and flag any pick that breaks a rule.
- Compare the ranking with how the posted mixes perform.
