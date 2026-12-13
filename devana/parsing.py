"""Turn messy pasted text (copied playlists, notes, CSV exports) into (title, artist) tracks."""
import re

_NUM = re.compile(r"^\s*(?:\d+[\.\)\-:]?|[-*•·])\s+")
_DUR = re.compile(r"\s*\(?\b\d{1,2}:\d{2}\b\)?\s*$")
_BY = re.compile(r"^(?P<title>.+?)\s+by\s+(?P<artist>.+)$", re.I)
_DASH = re.compile(r"^(?P<a>.+?)\s+[-–—]\s+(?P<b>.+)$")


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().strip('"').strip())


def parse_line(line: str):
    line = _DUR.sub("", _NUM.sub("", line)).strip()
    if not line or line.startswith("#"):
        return None
    if "\t" in line:  # spreadsheet / Exportify style: title<TAB>artist
        parts = [p for p in line.split("\t") if p.strip()]
        if len(parts) >= 2:
            return {"title": _clean(parts[0]), "artist": _clean(parts[1])}
    m = _BY.match(line)
    if m:
        return {"title": _clean(m["title"]), "artist": _clean(m["artist"])}
    m = _DASH.match(line)
    if m:  # most copy-pastes are "Artist - Title"
        return {"title": _clean(m["b"]), "artist": _clean(m["a"])}
    if line.count(",") == 1:
        t, a = line.split(",")
        return {"title": _clean(t), "artist": _clean(a)}
    return {"title": _clean(line), "artist": ""}


def parse_tracks(text: str, limit: int = 120):
    seen, out = set(), []
    for raw in text.splitlines():
        t = parse_line(raw)
        if not t or not t["title"]:
            continue
        key = (t["title"].lower(), t["artist"].lower())
        if key in seen:
            continue
        seen.add(key)
        out.append(t)
        if len(out) >= limit:
            break
    return out


def track_label(t) -> str:
    return f'{t["title"]} — {t["artist"]}' if t.get("artist") else t["title"]


def redact(text, tracks, mask="▇▇▇"):
    """Hide song titles and artist names inside free text (blind test, guessing game, eval)."""
    if not isinstance(text, str):
        return text
    names = sorted({x for t in tracks for x in (t.get("title", ""), *t.get("artist", "").split(", ")) if len(x) > 3},
                   key=len, reverse=True)
    for n in names:
        text = re.sub(re.escape(n), mask, text, flags=re.I)
    return text


def redact_reading(reading: dict, tracks, keys=("headline", "identity", "green_flag", "red_flag")) -> dict:
    out = dict(reading)
    for k in keys:
        if k in out:
            out[k] = redact(out[k], tracks)
    out["vibe_tags"] = [redact(t, tracks) for t in out.get("vibe_tags") or []]
    out["scenarios"] = [{"situation": s.get("situation"), "prediction": redact(s.get("prediction"), tracks)}
                        for s in out.get("scenarios") or []]
    if isinstance(out.get("traits"), dict):
        out["traits"] = {k: {**v, "why": redact(v.get("why", ""), tracks)} for k, v in out["traits"].items()}
    return out
