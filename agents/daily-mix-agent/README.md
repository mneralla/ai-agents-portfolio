# Daily Mix Agent

Picks the songs for [@djspottie](https://www.tiktok.com/@djspottie), my TikTok page of Spotify Mix mashups. Every morning it finds songs trending on TikTok in the US, pairs each one with songs that share its key and speed, and sends a report.

Finding a pair by hand means looking up the key and BPM of song after song. This agent does the looking up. A person still listens, picks one and makes the mix.

```mermaid
flowchart TD
    A[US TikTok charts] --> B{Real song, in 4/4,<br/>key confirmed twice?}
    B -- no --> S[Skip it and say why]
    B -- yes --> C[Songs popular in the US<br/>in the same or next key]
    C --> D{Within 12 BPM and<br/>not already mixed?}
    D -- no --> X[Drop]
    D -- yes --> E[Rank by key, BPM,<br/>TikTok, then Spotify]
    E --> F[Report page and<br/>morning message]
    F --> G["'Mixed it' button"]
    G -. never suggested again .-> D
```

## Try the demo

Turn the key wheel, change the BPM and see which songs fit, and why the others don't. All songs are invented.

**[Open the live demo](https://mneralla.github.io/ai-agents-portfolio/agents/daily-mix-agent/demo/index.html)**, or run it on your computer:

```bash
# from the repository root, then open http://localhost:8000/agents/daily-mix-agent/demo/
python3 -m http.server --bind 127.0.0.1
```

A full example of the morning message and report is in [sample-output.md](sample-output.md).

## Use it yourself

This agent is a prompt that Claude runs on a schedule, so there's nothing to install.

| | |
|---|---|
| **You need** | A Claude plan with scheduled tasks and connectors, and Spotify Premium (Spotify's Mix feature needs it) |
| **Runs** | Daily, in the cloud |
| **Setup time** | ~15 min |

1. **Connect Spotify** to Claude. See Anthropic's guide to [connectors](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities).
2. **Make the report page.** Give Claude [`page/index.html`](page/index.html) and [`page/report.json`](page/report.json) and ask: *"Publish these two files as a private artifact, with a database so the Mixed it button can save."*
3. **Make the log.** Ask: *"Create a Claude Sheet with these four tabs and columns:"*
   - **Daily picks:** Date, Trending song, Best match, Song key, Song BPM, Match key, Match BPM, Match US chart, Trending on, Other matches
   - **My mixes:** Date posted, Song 1, Song 2, and any results you want to track
   - **Confirmed keys:** Song, Key, BPM
   - **Trend history:** Date, Song, TikTok Popular, TikTok Viral, US Spotify
4. **Fill in the prompt.** Copy the box in [`prompt.md`](prompt.md) and replace each `<your ...>` and `<link ...>` placeholder.
5. **Run it once in a chat.** Listen to a pair or two in Spotify Mix before you trust it.
6. **Schedule it.** Ask Claude to run it every morning as a [scheduled task](https://support.claude.com/en/articles/13854387-schedule-recurring-tasks-in-claude-cowork).

**What it can touch.** It reads public chart sites and searches Spotify. It also reads your recently played songs, and whether a song is saved in your library, to tag songs you already know. To turn that off, delete the "My listening" line from step 5 of the prompt. It writes to two places you own: the report page's data file and the log sheet. The prompt tells it never to log in to TikTok, make playlists or change your library. Those limits are instructions the model follows, not locks, so keep Spotify's playlist and library actions set to ask for approval.

## What's in this folder

| File | What it is |
|---|---|
| [`prompt.md`](prompt.md) | The agent's instructions, ready to fill in |
| [`src/rules.js`](src/rules.js) | The matching rules as code: key fit, BPM limit, half and double tempo, ranking, skipped songs |
| [`tests/`](tests/rules.test.js) | Tests for those rules |
| [`page/`](page/index.html) | The report page template |
| [`demo/`](demo/index.html) | The interactive demo, which runs on `src/rules.js` |
| [`DESIGN.md`](DESIGN.md) | Why it works this way, and what went wrong on the way |

The hosted agent follows the prompt; it doesn't run `rules.js`. The code covers choosing trending songs, matching, ranking, warnings and skipped songs, so those rules can be tested and the picks can be checked. The rest is only in the prompt: finding and reading the sources, filtering out sped-up or background versions, reading past mixes, writing the log, and the labels, links and messages.

```bash
cd agents/daily-mix-agent
npm test            # Node 20 or newer, nothing to install
npm run sample      # rebuild sample-output.md and page/report.json
```

## Limitations

- **TikTok ranks can be days old.** The main source is a weekly chart, so the top songs may stay the same for days.
- **Trend coverage is partial.** On the one day it was compared with TikTok's own list, the main source had 10 of the 18 songs.
- **Keys come from websites that are sometimes wrong.** A match with only one source is flagged. If sites disagree, it goes to the bottom of the list with a note.
- **Numbers aren't taste.** Two songs can fit on paper and still sound bad together.
- **Some songs have no clip or direct link,** because Spotify's connector doesn't return them. Those buttons open a Spotify search.
- **It can't open or control Spotify Mix.** You build the mix yourself.
- US charts only.
