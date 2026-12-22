![AI agents portfolio: a record labelled 5A, 86 BPM, and a gift card in an envelope](assets/banner.png)

AI agents I built for my own chores, then tested, documented and written up so you can set up your own. Each folder has a demo you can click through, setup steps, and notes on what went wrong along the way.

**Jump to:** [Daily Mix Agent](#daily-mix-agent) | [Free Cash Agent](#free-cash-agent) | [Run the demos](#run-the-demos) | [How they're built](#how-theyre-built)

## Daily Mix Agent

Finds songs trending on TikTok each morning and pairs them with songs in a matching key and speed, ready to mash up in Spotify Mix. I use it for my TikTok page, [@djspottie](https://www.tiktok.com/@djspottie).

- **Set it up:** [Use it yourself](agents/daily-mix-agent/README.md#use-it-yourself), about 15 minutes, no code
- **See the result:** [sample report](agents/daily-mix-agent/sample-output.md)
- **Read the thinking:** [design notes](agents/daily-mix-agent/DESIGN.md)
- **Made with:** a scheduled Claude agent, Spotify connector, JavaScript matching rules with tests

## Free Cash Agent

Searches Gmail for gift cards, payouts and credits you forgot about, keeps a running list, and flags the ones about to expire.

- **Set it up:** [Use it yourself](agents/free-cash-agent/README.md#use-it-yourself), from about 5 minutes with no code
- **See the result:** [sample report](agents/free-cash-agent/sample-output.md)
- **Read the thinking:** [design notes](agents/free-cash-agent/DESIGN.md)
- **Made with:** Python, Claude tool use, Gmail API, pydantic, pytest

## Run the demos

The portfolio site and both demos run in your browser with invented data. No accounts or keys needed.

```bash
git clone <repository URL>
cd ai-agents-portfolio
python3 -m http.server --bind 127.0.0.1
```

Then open **http://localhost:8000**.

## How they're built

```mermaid
flowchart LR
    A[An agent I use] --> B[Builder agent<br/>code, docs, tests]
    B --> C[Reviewer agent<br/>privacy, tests, docs]
    C --> D[I read the review<br/>and merge]
```

The reviewer never sees the build being made, so it isn't checking its own work.

Every agent folder follows the same layout:

| File | What's in it |
|---|---|
| `README.md` | What it does and how to run it |
| `DESIGN.md` | Decisions, trade-offs and failures |
| `prompt.md` | The agent's instructions |
| `sample-output.md` | A full example run |
| `demo/` | The interactive demo |
| `src/` and `tests/` | Code, and tests that run offline |

No real personal data is in this repo. Names, companies, songs and amounts in the demos and samples are invented.

## Using this work

The code is here to read and to try. You're welcome to set up an agent for your own personal use by following its guide. Please don't copy the code into other projects, republish it or use it commercially without asking me first (open an issue here). The full terms are in [LICENSE](LICENSE).

---

Author: Maanasa Neralla
