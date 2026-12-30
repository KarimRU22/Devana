import json
import random
import secrets
import string
import time
from collections import defaultdict
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, db, llm, spotify, stats, tipi
from .parsing import parse_tracks, redact_reading
from .samples import SAMPLES

app = FastAPI(title="Devana", description="Music-personality party game")
STATIC = config.ROOT / "devana" / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")
db.init()


@app.middleware("http")
async def no_stale_frontend(request: Request, call_next):
    """Browsers revalidate the UI files, so friends never run an old app.js after an update."""
    resp = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp

MAX_IMAGE = 6 * 1024 * 1024
RATE_LIMIT = (20, 3600)  # AI calls per IP per hour: protects the owner's OpenAI key when friends use it
_calls: dict[str, list[float]] = defaultdict(list)


def rate_limit(request: Request):
    if config.MOCK:
        return
    ip = request.client.host if request.client else "?"
    now = time.time()
    _calls[ip] = [t for t in _calls[ip] if now - t < RATE_LIMIT[1]]
    if len(_calls[ip]) >= RATE_LIMIT[0]:
        raise HTTPException(429, "Slow down! Too many readings from this device, try again later.")
    _calls[ip].append(now)


@app.exception_handler(llm.AIError)
async def ai_error(request: Request, exc: llm.AIError):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=502, content={"detail": "The AI is having a moment. Try again in a few seconds."})


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/info")
def info():
    return {"mock": config.MOCK, "model": None if config.MOCK else config.OPENAI_MODEL,
            "spotify": bool(config.SPOTIFY_CLIENT_ID), "languages": llm.LANGUAGES, "questions": llm.QUESTIONS, "samples": list(SAMPLES), "tipi_items": tipi.ITEMS}


def _room_exists(code):
    with db.conn() as c:
        return c.execute("SELECT 1 FROM rooms WHERE code=?", (code,)).fetchone() is not None


@app.post("/api/readings")
async def create_reading(request: Request, name: str = Form(..., max_length=40), text: str = Form(""),
                         spotify_url: str = Form(""), sample: str = Form(""),
                         room: str = Form(""), language: str = Form("English"),
                         q1: str = Form(""), q2: str = Form(""), q3: str = Form(""), image: Optional[UploadFile] = File(None)):
    """One endpoint, four input sources: pasted text, screenshot, Spotify link, built-in sample."""
    name = name.strip() or "Anonymous"
    if language not in llm.LANGUAGES:
        language = "English"
    room = room.strip().upper() or None
    if room and not _room_exists(room):
        raise HTTPException(404, "Room not found")
    tracks, source = [], None
    if image is not None and image.filename:
        data = await image.read()
        if len(data) > MAX_IMAGE:
            raise HTTPException(413, "Screenshot too large (max 6 MB)")
        if not (image.content_type or "").startswith("image/"):
            raise HTTPException(415, "Upload an image")
        rate_limit(request)
        tracks = await run_in_threadpool(llm.tracks_from_image, data, image.content_type)
        source = "screenshot"
    elif spotify_url.strip():
        try:
            _, tracks = await run_in_threadpool(spotify.fetch_playlist, spotify_url.strip(), config.MAX_TRACKS)
        except spotify.SpotifyUnavailable as e:
            raise HTTPException(422, str(e))
        source = "spotify"
    elif sample:
        if sample not in SAMPLES:
            raise HTTPException(404, "Unknown sample")
        tracks, source = parse_tracks(SAMPLES[sample]), "sample"
    else:
        tracks, source = parse_tracks(text, config.MAX_TRACKS), "paste"
    if len(tracks) < 3:
        raise HTTPException(422, "Need at least 3 songs to read your vibe.")
    if source != "screenshot":  # screenshots were already counted above
        rate_limit(request)
    # Blocking network calls run in a thread, so one slow AI reading doesn't freeze the app for everyone else.
    reading = await run_in_threadpool(llm.make_reading, tracks, seed=name + str(time.time()), language=language,
                                      answers=[q1, q2, q3])
    reading["language"] = language
    reading["used_questions"] = any(x.strip() for x in (q1, q2, q3))
    rid = db.save_reading(name, tracks, reading, source, room)
    return {"id": rid, "name": name, "source": source, "tracks": tracks, "reading": reading}


@app.post("/api/extract")
async def extract(request: Request, images: list[UploadFile] = File(...)):
    """Screenshots -> editable song list. Several screenshots can be sent for long playlists.
    The user reviews/fixes the list before a reading is made, because OCR misreads names."""
    if len(images) > 5:
        raise HTTPException(422, "Up to 5 screenshots at a time")
    rate_limit(request)
    tracks = []
    for img in images:
        data = await img.read()
        if len(data) > MAX_IMAGE:
            raise HTTPException(413, "Screenshot too large (max 6 MB)")
        if not (img.content_type or "").startswith("image/"):
            raise HTTPException(415, "Upload images only")
        tracks += await run_in_threadpool(llm.tracks_from_image, data, img.content_type)
    text = "\n".join(f'{t["artist"]} - {t["title"]}' if t["artist"] else t["title"] for t in tracks)
    return {"tracks": parse_tracks(text, config.MAX_TRACKS), "text": text}


@app.get("/api/readings/{rid}")
def get_reading(rid: str):
    r = db.get_reading(rid)
    if not r:
        raise HTTPException(404, "Reading not found")
    return r


@app.delete("/api/readings/{rid}")
def delete_reading(rid: str):
    """Privacy: the reading id is the only key, so whoever has the link can delete it (it's a party game)."""
    if not db.get_reading(rid):
        raise HTTPException(404, "Reading not found")
    with db.conn() as c:
        c.execute("DELETE FROM readings WHERE id=?", (rid,))
        c.execute("DELETE FROM tipi WHERE reading_id=?", (rid,))
        c.execute("DELETE FROM ratings WHERE reading_id=?", (rid,))
        c.execute("DELETE FROM guesses WHERE guesser_id=? OR target_id=? OR guessed_id=?", (rid, rid, rid))
        c.execute("DELETE FROM blind_trials WHERE reading_id=? OR decoy_id=?", (rid, rid))
    return {"deleted": rid}


# ---------- Spotify login (own playlists) ----------

@app.get("/spotify/login")
def spotify_login():
    if not config.SPOTIFY_CLIENT_ID:
        raise HTTPException(503, "Spotify is not configured")
    return RedirectResponse(spotify.login_url())


@app.get("/callback")
def spotify_callback(code: str = "", state: str = "", error: str = ""):
    if error or not code:
        return RedirectResponse("/#/spotify?error=denied")
    try:
        sid = spotify.finish_login(code, state)
    except spotify.SpotifyUnavailable:
        return RedirectResponse("/#/spotify?error=failed")
    resp = RedirectResponse("/#/spotify")
    resp.set_cookie("devana_sp", sid, httponly=True, samesite="lax", max_age=3600)
    return resp


@app.get("/api/spotify/playlists")
def spotify_playlists(request: Request):
    try:
        return {"playlists": spotify.my_playlists(request.cookies.get("devana_sp"))}
    except spotify.SpotifyUnavailable as e:
        raise HTTPException(401, str(e))


@app.get("/api/spotify/playlists/{pid}")
def spotify_playlist(pid: str, request: Request):
    if not pid.isalnum():
        raise HTTPException(422, "Bad playlist id")
    try:
        tracks = spotify.my_playlist_tracks(request.cookies.get("devana_sp"), pid, config.MAX_TRACKS)
    except spotify.SpotifyUnavailable as e:
        raise HTTPException(422, str(e))
    return {"tracks": tracks, "text": "\n".join(f'{t["artist"]} - {t["title"]}' for t in tracks)}


def token(*parts: str) -> str:
    """Opaque id: the browser can't map a game card or blind-test option back to a person (no cheating via devtools)."""
    import hashlib
    import hmac
    return hmac.new(db.secret(), "|".join(parts).encode(), hashlib.sha256).hexdigest()[:16]


# ---------- Rooms (group mode) ----------

@app.post("/api/rooms")
def create_room():
    alphabet = "".join(c for c in string.ascii_uppercase if c not in "IO")
    for _ in range(20):
        code = "".join(secrets.choice(alphabet) for _ in range(4))
        if not _room_exists(code):
            with db.conn() as c:
                c.execute("INSERT INTO rooms VALUES (?,?,NULL)", (code, time.time()))
            return {"code": code}
    raise HTTPException(500, "Could not allocate a room code")


def pub(rid: str) -> str:
    """Public member id shown to the room. The reading id stays private: it opens and deletes a reading."""
    return token("member", rid)


@app.get("/api/rooms/{code}")
def get_room(code: str, me: str = ""):
    code = code.upper()
    if not _room_exists(code):
        raise HTTPException(404, "Room not found")
    members = db.room_readings(code)
    with db.conn() as c:
        sup = c.execute("SELECT superlatives FROM rooms WHERE code=?", (code,)).fetchone()[0]
    # Headlines are only returned to their owner: they appear on game cards and would give answers away.
    return {"code": code, "members": [{"id": pub(m["id"]), "name": m["name"], "you": m["id"] == me,
                                       **({"headline": m["reading"].get("headline")} if m["id"] == me else {})}
                                      for m in members],
            "superlatives": json.loads(sup) if sup else None}


@app.post("/api/rooms/{code}/superlatives")
def superlatives(code: str, request: Request):
    code = code.upper()
    members = db.room_readings(code)
    if len(members) < 2:
        raise HTTPException(422, "Need at least 2 people in the room")
    rate_limit(request)
    langs = [m["reading"].get("language", "English") for m in members]
    out = llm.make_superlatives([{"name": m["name"], "reading": m["reading"], "tracks": m["tracks"]} for m in members],
                                language=max(set(langs), key=langs.count))
    with db.conn() as c:
        c.execute("UPDATE rooms SET superlatives=? WHERE code=?", (json.dumps(out), code))
    return out


@app.get("/api/rooms/{code}/compat")
def compat(code: str, a: str, b: str, request: Request):
    """Duo chemistry between two room members."""
    members = {pub(m["id"]): m for m in db.room_readings(code.upper())}
    if a not in members or b not in members or a == b:
        raise HTTPException(422, "Pick two different people from this room")
    rate_limit(request)
    out = llm.make_compat(members[a], members[b], members[a]["reading"].get("language", "English"))
    return {"a": members[a]["name"], "b": members[b]["name"], **out}


@app.get("/api/rooms/{code}/game")
def game(code: str, me: str = ""):
    """Anonymous readings for the 'whose reading is this?' game. Cards carry opaque tokens, not reading ids."""
    code = code.upper()
    members = db.room_readings(code)
    if len(members) < 3:
        raise HTTPException(422, "The guessing game needs at least 3 people")
    keep = ("headline", "identity", "vibe_tags", "scenarios", "green_flag", "red_flag")
    cards = [{"card": token("card", code, m["id"]),
              "reading": redact_reading({k: m["reading"].get(k) for k in keep}, m["tracks"])}
             for m in members if m["id"] != me]
    random.shuffle(cards)
    return {"cards": cards, "players": [{"id": pub(m["id"]), "name": m["name"]} for m in members if m["id"] != me]}


class GuessIn(BaseModel):
    guesser_id: str
    guesses: dict[str, str] = Field(description="card token -> guessed player's public id")


@app.post("/api/rooms/{code}/guesses")
def submit_guesses(code: str, body: GuessIn):
    code = code.upper()
    members = {m["id"]: m for m in db.room_readings(code)}
    if body.guesser_id not in members:
        raise HTTPException(403, "Only room members can guess")
    by_card = {token("card", code, rid): rid for rid in members}
    by_pub = {pub(rid): rid for rid in members}
    n_options = len(members) - 1  # you know which card is yours
    results, answers = {}, {}
    with db.conn() as c:
        c.execute("DELETE FROM guesses WHERE room_code=? AND guesser_id=?", (code, body.guesser_id))
        for card, guessed_pub in body.guesses.items():
            target, guessed = by_card.get(card), by_pub.get(guessed_pub)
            if not target or target == body.guesser_id or not guessed:
                continue
            c.execute("INSERT INTO guesses (room_code, guesser_id, target_id, guessed_id, n_options, created) "
                      "VALUES (?,?,?,?,?,?)", (code, body.guesser_id, target, guessed, n_options, time.time()))
            results[card] = target == guessed
            answers[card] = members[target]["name"]
    return {"correct": sum(results.values()), "total": len(results), "results": results, "answers": answers,
            "chance_per_guess": round(1 / n_options, 3) if n_options else None}


@app.get("/api/rooms/{code}/leaderboard")
def leaderboard(code: str):
    """Best guessers, and whose reading friends recognised most (a per-person 'how readable are you' score)."""
    code = code.upper()
    members = {m["id"]: m["name"] for m in db.room_readings(code)}
    with db.conn() as c:
        rows = c.execute("SELECT guesser_id, target_id, guessed_id FROM guesses WHERE room_code=?", (code,)).fetchall()
    guessers, targets = {}, {}
    for g, t, x in rows:
        guessers.setdefault(g, [0, 0])
        targets.setdefault(t, [0, 0])
        guessers[g][0] += t == x
        guessers[g][1] += 1
        targets[t][0] += t == x
        targets[t][1] += 1
    fmt = lambda d: sorted(({"name": members.get(k, "?"), "correct": v[0], "total": v[1]} for k, v in d.items()),
                           key=lambda r: (-r["correct"] / r["total"], -r["total"]))
    return {"players_who_guessed": len(guessers), "best_guessers": fmt(guessers), "most_recognisable": fmt(targets)}


# ---------- Validation: blind self-identification ----------

def _decoy_for(rid):
    others = db.other_readings(rid)
    if others:
        return others[0]
    name = random.choice(list(SAMPLES))
    tracks = parse_tracks(SAMPLES[name])
    reading = llm.make_reading(tracks, seed=name)
    did = db.save_reading(f"sample:{name}", tracks, reading, "sample", is_decoy=True)
    return db.get_reading(did)


@app.get("/api/blind/{rid}")
def blind_test(rid: str):
    own = db.get_reading(rid)
    if not own:
        raise HTTPException(404, "Reading not found")
    decoy = _decoy_for(rid)
    keys = ("headline", "identity", "vibe_tags", "traits", "scenarios")
    # Song names are redacted everywhere (citations and free text): they would give the answer away.
    def strip(r):
        return redact_reading({k: r["reading"].get(k) for k in keys}, r["tracks"])
    trial = f'{decoy["id"]}.{token("trial", rid, decoy["id"])}'
    options = [{"option": token("opt", rid, own["id"]), "reading": strip(own)},
               {"option": token("opt", rid, decoy["id"]), "reading": strip(decoy)}]
    random.shuffle(options)
    return {"trial": trial, "options": options}


class BlindIn(BaseModel):
    trial: str
    picked: str


@app.post("/api/blind/{rid}")
def blind_answer(rid: str, body: BlindIn):
    decoy, _, sig = body.trial.partition(".")
    import hmac
    if not db.get_reading(rid) or not hmac.compare_digest(sig, token("trial", rid, decoy)) \
            or body.picked not in (token("opt", rid, rid), token("opt", rid, decoy)):
        raise HTTPException(422, "Invalid trial")
    chose_own = body.picked == token("opt", rid, rid)
    with db.conn() as c:
        c.execute("INSERT INTO blind_trials (reading_id, decoy_id, chose_own, created) VALUES (?,?,?,?)",
                  (rid, decoy, int(chose_own), time.time()))
    return {"chose_own": chose_own}


# ---------- Validation: self-report ----------

class TipiIn(BaseModel):
    answers: list[int]


@app.post("/api/readings/{rid}/tipi")
def submit_tipi(rid: str, body: TipiIn):
    r = db.get_reading(rid)
    if not r:
        raise HTTPException(404, "Reading not found")
    try:
        scores = tipi.score(body.answers)
    except ValueError as e:
        raise HTTPException(422, str(e))
    with db.conn() as c:
        c.execute("INSERT OR REPLACE INTO tipi VALUES (?,?,?)", (rid, json.dumps(scores), time.time()))
    predicted = {k: v["score"] for k, v in r["reading"]["traits"].items()}
    return {"self_report": scores, "predicted": predicted,
            "mean_abs_diff": round(sum(abs(scores[k] - predicted[k]) for k in scores) / 5, 1)}


class RatingIn(BaseModel):
    stars: int = Field(ge=1, le=5)


@app.post("/api/readings/{rid}/rating")
def rate(rid: str, body: RatingIn):
    if not db.get_reading(rid):
        raise HTTPException(404, "Reading not found")
    with db.conn() as c:
        c.execute("INSERT OR REPLACE INTO ratings VALUES (?,?,?)", (rid, body.stars, time.time()))
    return {"ok": True}


@app.get("/api/validation")
def validation():
    with db.conn() as c:
        blind = c.execute("SELECT COUNT(*), COALESCE(SUM(chose_own),0) FROM blind_trials").fetchone()
        g = c.execute("SELECT COUNT(*), COALESCE(SUM(target_id=guessed_id),0), AVG(1.0/n_options) FROM guesses").fetchone()
        tip = c.execute("SELECT t.scores, r.reading FROM tipi t JOIN readings r ON r.id=t.reading_id").fetchall()
        rat = c.execute("SELECT COUNT(*), AVG(stars) FROM ratings").fetchone()
        rows = c.execute("SELECT reading FROM readings WHERE is_decoy=0").fetchall()
    n, k = blind
    gn, gk, gchance = g
    corr = {}
    for t in llm.TRAITS:
        xs = [json.loads(p)["traits"][t]["score"] for _, p in tip]
        ys = [json.loads(s)[t] for s, _ in tip]
        r = stats.pearson(xs, ys)
        corr[t] = None if r is None else round(r, 2)
    kept = dropped = 0
    for (rd,) in rows:
        gr = json.loads(rd).get("grounding", {})
        kept += gr.get("kept", 0)
        dropped += gr.get("dropped", 0)
    # Rating is the Barnum trap: high stars alone prove nothing. Shown next to the blind test on purpose.
    return {
        "blind_test": {"trials": n, "chose_own": k, "accuracy": round(k / n, 3) if n else None,
                       "chance": 0.5, "p_value": round(stats.binomial_p_greater(k, n, 0.5), 4) if n else None},
        "guess_game": {"guesses": gn, "correct": gk, "accuracy": round(gk / gn, 3) if gn else None,
                       "chance": round(gchance, 3) if gchance else None,
                       "p_value": round(stats.binomial_p_greater(gk, gn, gchance), 4) if gn else None},
        "tipi": {"participants": len(tip), "pearson_r": corr},
        "ratings": {"count": rat[0], "average_stars": round(rat[1], 2) if rat[1] else None},
        "grounding": {"citations_kept": kept, "citations_dropped": dropped,
                      "hallucination_rate": round(dropped / (kept + dropped), 3) if kept + dropped else None},
    }


@app.get("/api/validation/export.csv", response_class=PlainTextResponse)
def export_csv():
    """Anonymous per-event rows for analysis in a notebook/spreadsheet (no names, no songs)."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["kind", "reading_id", "other_id", "correct", "chance", "created"])
    with db.conn() as c:
        for r in c.execute("SELECT reading_id, decoy_id, chose_own, created FROM blind_trials"):
            w.writerow(["blind", r[0], r[1], r[2], 0.5, r[3]])
        for r in c.execute("SELECT guesser_id, target_id, target_id=guessed_id, n_options, created FROM guesses"):
            w.writerow(["guess", r[0], r[1], r[2], round(1 / r[3], 3) if r[3] else "", r[4]])
        for r in c.execute("SELECT t.reading_id, t.scores, r.reading, t.created FROM tipi t JOIN readings r ON r.id=t.reading_id"):
            selfr, pred = json.loads(r[1]), json.loads(r[2])["traits"]
            for trait in llm.TRAITS:
                w.writerow([f"tipi_{trait}", r[0], "", f"{pred[trait]['score']}|{selfr[trait]}", "", r[3]])
    return buf.getvalue()
