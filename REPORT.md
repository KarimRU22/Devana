# Devana: build report (night of 13 Dec 2026, 03:53–04:59)

Everything below was built in one session in `~/Desktop/Github/Devana`, starting from an empty folder.
The old code in `~/Desktop/ProjectDevana` was only used as a source for your API keys; nothing there was changed.

## TL;DR

Devana is now a working **music-personality party game** with a web UI, group rooms and a built-in
**validation layer** that checks whether readings beat chance. It runs with your OpenAI key (or offline in
mock mode). Spotify is optional, because the 2026 rules block most playlists anyway.

```bash
cd ~/Desktop/Github/Devana
./run.sh          # open http://127.0.0.1:8888
./run.sh --lan    # friends on the same Wi-Fi open the printed address
```

## Features built

### 1. Five ways to add music
| Input | How it's implemented |
|---|---|
| **Paste** | `devana/parsing.py` handles "Artist - Title", "Title by Artist", numbered lists, tab-separated (spreadsheet/Exportify), "Title, Artist", durations, bullets, comments, duplicates. Capped at 120 songs. |
| **Screenshots** | `/api/extract` sends up to 5 images to the OpenAI vision model (`detail: high`) with a "don't invent songs" prompt. The result goes into the editable text box so the user **fixes OCR typos before the reading** (tests showed it misreads small text, e.g. "Umm Kulthum"). |
| **Spotify login** | Authorization-code OAuth (`/spotify/login` → `/callback`) for **your own playlists**, which 2026 dev mode still allows (max 5 accounts that you add in the Spotify dashboard). Tries the new `/items` endpoint, then the old `/tracks`. |
| **Spotify link** | Client-credentials import for public playlists. Tested: Spotify returns 404 for editorial playlists, so the app shows a friendly "paste or screenshot instead" message. |
| **Samples** | 6 built-in playlists (Sad indie, Gym hype, Arabic classics…) for one-click demos. |

### 2. The reading (`devana/llm.py`)
- One JSON-mode call to `gpt-4o-mini` gives: archetype headline, musical identity, vibe tags, 5 scenario
  predictions (picked at random from a bank of 15, such as "someone steals the aux" or "you see your ex at the supermarket"),
  each **citing the songs it's based on**, green/red flag, Big Five guess with a one-line reason per trait,
  confidence and an honest caveat.
- **Output sanitizing:** scores are clamped to 0–100, missing traits filled, invalid confidence set to "low".
- **Prompt rules:** no Barnum statements, never cruel, no appearance/health/sexuality/religion/politics, never
  guess gender from a name (added after a test run where superlatives said "his/her").
- **7 languages**, including Egyptian Arabic (tested: natural Egyptian dialect output).

### 3. Group mode
- **Rooms** with 4-letter codes (no I/O to avoid confusion). Each phone remembers which member it is (localStorage).
  The member list updates live every 5 s without wiping a half-filled form. Layout tested at phone size.
- **Superlatives:** one award per person, each citing a song from that person's list, revealed one at a time (🥁 button).
- **Leaderboard:** best guessers and most recognisable readings.
- **Duo chemistry:** score, duo name, who controls the aux on a road trip, what they'd fight about, a
  "peace treaty" song.
- **"Whose reading is this?":** anonymous readings (song names hidden); each player matches them to friends and gets a score
  plus the chance level.

### 4. Validation, the CV part (`/api/validation`, "Does it work?" page)
| Test | What it measures | Stats |
|---|---|---|
| **Blind self-identification** | Can you pick your reading over a stranger's when songs are hidden? | accuracy vs 50%, one-sided binomial p |
| **Friends guessing game** | Can friends tell readings apart? | accuracy vs 1/(n−1), binomial p |
| **TIPI comparison** | Ten-Item Personality Inventory (Gosling et al. 2003) self-report vs Devana's Big Five guess | Pearson r per trait, mean gap |
| **Hallucination guard** | Song citations not in the input are removed and counted | hallucination rate |
| **Star ratings** | Shown on purpose next to the blind test, to illustrate the Barnum trap | average stars |

`devana/stats.py` implements the binomial test and Pearson r without numpy (and is unit-tested).

### 5. Automated evaluation (`eval/discrimination.py`)
An offline "Barnum test" that needs no humans: it makes a reading for each sample playlist (6 easy, 6 similar "hard" ones, or all 12), hides the song names,
and asks a separate judge call to match readings to playlists (chance = 1/N). It runs twice: once with a
**plain baseline prompt** and once with **Devana's anti-Barnum prompt**.

**Results so far** (gpt-4o-mini, raw JSON in `eval/results/`):

| Run | Playlists (chance) | Baseline prompt | Devana prompt |
|---|---|---|---|
| Easy: 6 different genres *(leaky redaction)* | 6 (17%) | 12/12 | 12/12 |
| Hard v1: 6 similar pop playlists *(leaky redaction)* | 6 (17%) | 12/12 | 10/12 |
| All 12, **redaction bug fixed** | 12 (8%) | 7/12 (58%), p = 1.5e-5 | 5/12 (42%), p = 0.002 |
| All 12, new prompt v3, 2 rounds | 12 (8%) | 11/24 (46%), p = 1.2e-6 | **13/24 (54%)**, p = 9.6e-9 |

What this means (write it like this in interviews):
1. **Readings are specific.** Even with song names hidden, a judge identifies the source playlist 5–7× above chance.
2. **The first runs were invalid:** redaction was case-sensitive, so song names leaked ("video games" ≠ "Video Games").
   Fixing it dropped accuracy from ~100% to ~50%. Finding and fixing your own evaluation's leak is the best story here.
3. **Prompt rules: no clear winner.** Run 3: 42% vs 58%. Run 4, after the no-title-puns rule: 54% vs 46%. With n = 12–24
   these differences are noise. Report it as a null result and say you'd need ~100+ matches to separate them.
4. **Limit:** this measures "specific to a playlist", not "accurate about a person". Only the human blind test and TIPI
   comparison measure the latter, and they need a game night with friends.


## Additions I made on my own
- Mock mode (no key → fake deterministic readings), so the app and tests run offline and for free.
- Hallucination guard and its metric.
- Screenshot review step, multi-screenshot support.
- Duo chemistry, share-as-text (native share sheet on phones), copy-link fallback for plain-http LAN.
- Per-device rate limit (20 AI calls/hour) so friends can't drain your OpenAI credit.
- Reading language selector.
- Automated discrimination eval with baseline comparison.
- Optional 3-question mode (your "ask the user a few questions" idea): answers add flavour, but readings must
  still cite songs, and answers are passed as data so they can't steer the prompt. Readings record `used_questions`,
  so you can later compare validation results with and without questions.
- "Delete my data" button (removes the reading, test answers and guesses) and an anonymous CSV export of all
  validation events (no names, no songs) for analysis in a notebook.
- Blind test never uses a reading with the same name as the decoy (it could be you).
- One automatic retry on OpenAI errors, then a friendly message instead of a crash.
- Arabic text renders right-to-left; no-cache headers so friends always get the latest UI.
- **Anti-cheat / privacy hardening** (found while testing):
  - Game cards and blind-test options use opaque HMAC tokens, so a card's ID no longer equals the player's ID.
  - Song and artist names are redacted from all reading text in the blind test and game. Predictions like
    "humming 'Video Games'" gave the answer away.
  - Rooms show public member tokens. The private reading ID (which can open and delete a reading) and other people's
    headlines (which appear on game cards) are never sent to other players.
  - The rate limit only counts real AI calls.
- Room leaderboard: best guessers and most recognisable readings.
- Dockerfile and a GitHub Actions workflow that runs the tests on every push (mock mode, no key needed).
- XSS-safe rendering (all model output is HTML-escaped), upload size/type checks.

## Bugs found and fixed during testing
| Bug | Fix |
|---|---|
| The model sometimes ignored the chosen language (English reading when Egyptian Arabic was picked) | Language instruction repeated in the user message; verified in the browser |
| Superlatives said "his/her", guessing gender from names | Prompt rule: names or "they" only |
| Readings leaned on song-title puns ("channel your inner 'Not Strong Enough'") | Prompt rule: describe behaviour from the *pattern* of taste |
| Screenshot OCR misspelled names | High-detail vision plus an editable review step |
| Browsers kept an old `app.js` | No-cache headers |
| Clipboard didn't work on plain-http LAN | Fallback copy method |
| Eval redaction was case-sensitive, so results were inflated | Fixed; numbers above are post-fix |

## Tests
`.venv/bin/pytest -q`: 18 tests cover parsing, grounding, sanitizing, TIPI scoring, stats, the full room/game/
blind/TIPI/validation API flow, rate limiting, screenshot extraction, Spotify routes, delete/export, optional
questions and AI-failure handling. All pass in mock mode.
Real-model smoke tests run during the night: an English and an Egyptian-Arabic reading, screenshot extraction, superlatives and duo
chemistry, plus the eval above. The whole night's OpenAI spend should be well under $0.50.

## Secrets
Your Spotify ID/secret and OpenAI key were copied into `Devana/.env`, which is **git-ignored** (checked before
every commit). `.env.example` documents the variables. The old `ProjectDevana/app/spotify_service.py` still
contains the hardcoded secret. Don't publish that folder, and consider rotating the Spotify secret since it sat
in plain text.

## Not done / needs you
- **GitHub push: not done.** SSH works (`KarimRU22`), but no `Devana` repo exists and creating one needs `gh` or a
  token, which this machine doesn't have. To finish, create an **empty private** repo named `Devana` at
  github.com/new, then:
  `cd ~/Desktop/Github/Devana && git remote add origin git@github.com:KarimRU22/Devana.git && git push -u origin main`
- **Spotify login not tested end-to-end.** It needs your interactive login. In the Spotify dashboard, make sure
  `http://127.0.0.1:8888/callback` is a Redirect URI (it was in your old code) and add friends' emails under
  User Management (max 5).
- **Friends outside your Wi-Fi** need a tunnel (e.g. `cloudflared tunnel --url http://127.0.0.1:8888`). Note that the
  Spotify redirect only works on 127.0.0.1.
- Real validation numbers need real people: play it with friends, then check the "Does it work?" page.

## Suggested CV line (fill in real numbers after a game night)
> **Devana**: LLM-powered music-personality game (FastAPI, OpenAI, SQLite, vanilla JS). Designed a validation
> layer against the Barnum effect: blind self-identification test, peer-guessing game and TIPI comparison,
> with binomial significance tests; automated LLM-judge eval showed readings identify their source playlist ~50% of the time
> vs 8% chance (12 playlists, song names redacted). Built a hallucination guard that removes song citations not in the input.
