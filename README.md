# Devana

**What does your playlist say about you?** Devana is a music-personality party game. Drop in your songs and it
predicts how you'd act when someone steals the aux, at 2am after a breakup, or when the zombie apocalypse starts.
With friends you can share a room, hand out superlatives, test duo chemistry and play *"whose reading is this?"*.

What makes it more than a prompt wrapper: **it measures whether it works.** Horoscope-style readings feel accurate
to everyone (the [Barnum effect](https://en.wikipedia.org/wiki/Barnum_effect)), so Devana runs blind tests and
compares against chance instead of trusting star ratings.

<img src="docs/reading.jpg" width="62%"> <img src="docs/mobile-arabic.png" width="22%">

## Features

| | |
|---|---|
| **4 ways to add music** | paste a list (any format), screenshots (AI reads them, you fix typos), Spotify link, or a built-in sample |
| **Reading** | archetype, musical identity, scenario predictions with the songs behind them, green/red flag, Big Five guess with reasons, honest confidence + caveat |
| **Group rooms** | 4-letter code, join from your phone, live member list, AI superlatives, duo chemistry, leaderboard |
| **Optional questions** | 3 quick questions add flavour; readings still have to cite songs |
| **Privacy** | delete-my-data button; validation export is anonymous (no names or songs) |
| **"Whose reading is this?"** | anonymous readings, everyone guesses, scored against chance |
| **Blind self-identification test** | pick your own reading vs a stranger's with songs hidden |
| **TIPI comparison** | 10-question validated personality test vs Devana's Big Five guess |
| **Validation dashboard** | accuracy vs chance with one-sided binomial p-values, Pearson r per trait, hallucination rate |
| **Hallucination guard** | song citations not in your list are removed and counted |
| **7 languages** | including Egyptian Arabic |
| **Mock mode** | runs with no API key: fake, deterministic readings for development and tests |

## Run it

```bash
./run.sh            # http://127.0.0.1:8888
./run.sh --lan      # friends on the same Wi-Fi join at http://<your-ip>:8888
```

Configuration lives in `.env` (see `.env.example`). Without `OPENAI_API_KEY` it starts in mock mode.
AI calls are rate-limited to 20 per device per hour to protect the key.

Tests: `.venv/bin/pytest -q` (also run by GitHub Actions). Docker: `docker build -t devana . && docker run -p 8888:8888 --env-file .env devana`

Evaluation: see [`eval/README.md`](eval/README.md). Latest result: readings identify their source playlist ~50% of the time vs 8% chance.

## How it works

```
browser (vanilla JS, hash routes)
   │  form / JSON
FastAPI (devana/main.py) ── parsing.py   messy text → (title, artist)
   │                     ── spotify.py   optional client-credentials import
   │                     ── llm.py       OpenAI JSON-mode prompts, vision, grounding, mock mode
   │                     ── stats.py     binomial test, Pearson r (no numpy)
   │                     ── tipi.py      Ten-Item Personality Inventory scoring
SQLite (devana/db.py): readings, rooms, blind_trials, guesses, tipi, ratings
```

## About Spotify

Spotify's 2026 Development Mode rules (Premium owner, max 5 users, many endpoints removed) mean most playlists
can't be read by a hobby app. Devana treats Spotify as optional: if a link fails, it says why and suggests
pasting or a screenshot. Music taste is only weakly linked to personality in research (r ≈ 0.1–0.3); Devana says
so in every reading.
