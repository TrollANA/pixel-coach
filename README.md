# Pixel Coach

A personal League of Legends improvement tool for **2ManyPixels#NA1**. It runs locally, pulls my own ranked matches from the Riot Games API, and shows where I'm losing value. It focuses on farming, map position over time, and deaths.

> Personal, non-public project. It is not endorsed by Riot Games and does not reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games and all associated properties are trademarks or registered trademarks of Riot Games, Inc.

## What it analyzes

| Area | Source | Output |
|---|---|---|
| Rank / LP history | `league-v4` | LP and win rate trend for Solo/Duo and Flex |
| CS benchmarks | `match-v5` timeline frames | CS at 10 / 15 / 20 min vs. lane opponent |
| Mid-game farm leak | `match-v5` timeline frames | CS per minute after laning phase (14+ min) |
| Map position | `match-v5` timeline frames (x/y every 60s) | Heatmaps by game phase (0–14, 14–25, 25+) |
| Deaths | `match-v5` timeline `CHAMPION_KILL` events | Death locations and timestamps |
| Champion / role split | `match-v5` match details | Win rate and stats per champion + role |

## APIs used

- `account-v1`: Riot ID → PUUID (once)
- `league-v4`: ranked entries
- `match-v5`: match IDs, match details, match timelines

All requests are cached locally in `cache/`, so a match is only downloaded once.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
copy .env.example .env          # then paste your API key into .env
```

Get a key at <https://developer.riotgames.com>. Development keys expire every 24h.

## Usage

```bash
python -m pixelcoach fetch --count 30        # download your latest ranked games
python -m pixelcoach report                  # build report.html and open it
python -m pixelcoach report --champion MasterYi --role MIDDLE
```

## Rate limits

The client respects both the per-second and per-2-minute limits and retries on `429` using the `Retry-After` header.

## Privacy

- The API key lives only in `.env`, which is git-ignored.
- Only the configured player's matches are fetched. Other players' data from those matches (e.g. the lane opponent) is used only for side-by-side comparison and is never published.
