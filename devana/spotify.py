"""Optional Spotify import. Uses the client-credentials flow, which in 2026 dev mode only reliably
reads public playlists the API still exposes; any failure is turned into a friendly message so the
app can fall back to paste/screenshot input."""
import re
import httpx
from . import config


class SpotifyUnavailable(Exception):
    pass


def playlist_id_from_url(url: str):
    m = re.search(r"playlist[/:]([A-Za-z0-9]{22})", url)
    return m.group(1) if m else None


def _token() -> str:
    if not (config.SPOTIFY_CLIENT_ID and config.SPOTIFY_CLIENT_SECRET):
        raise SpotifyUnavailable("Spotify keys are not configured.")
    r = httpx.post("https://accounts.spotify.com/api/token", data={"grant_type": "client_credentials"},
                   auth=(config.SPOTIFY_CLIENT_ID, config.SPOTIFY_CLIENT_SECRET), timeout=10)
    if r.status_code != 200:
        raise SpotifyUnavailable("Spotify rejected the app credentials.")
    return r.json()["access_token"]


def fetch_playlist(url: str, limit: int = 120):
    pid = playlist_id_from_url(url)
    if not pid:
        raise SpotifyUnavailable("That doesn't look like a Spotify playlist link.")
    headers = {"Authorization": f"Bearer {_token()}"}
    name, tracks = None, []
    with httpx.Client(timeout=15, headers=headers) as c:
        meta = c.get(f"https://api.spotify.com/v1/playlists/{pid}", params={"fields": "name"})
        if meta.status_code == 200:
            name = meta.json().get("name")
        nxt = f"https://api.spotify.com/v1/playlists/{pid}/tracks?limit=100"
        while nxt and len(tracks) < limit:
            r = c.get(nxt)
            if r.status_code != 200:
                raise SpotifyUnavailable(
                    "Spotify won't share this playlist with a development-mode app "
                    f"(HTTP {r.status_code}). Paste the songs or upload a screenshot instead.")
            data = r.json()
            for item in data.get("items", []):
                t = item.get("track") or item.get("item") or {}
                if t.get("name"):
                    tracks.append({"title": t["name"],
                                   "artist": ", ".join(a["name"] for a in t.get("artists", []))})
            nxt = data.get("next")
    if not tracks:
        raise SpotifyUnavailable("Spotify returned no songs for that playlist.")
    return name, tracks[:limit]


# ---------- OAuth: the user's *own* playlists (still allowed in 2026 Development Mode) ----------
import secrets
import time
from urllib.parse import urlencode

SCOPES = "playlist-read-private playlist-read-collaborative"
_states: dict[str, float] = {}
_sessions: dict[str, dict] = {}  # session id -> token info (in memory: logging in again after a restart is fine)


def login_url() -> str:
    state = secrets.token_urlsafe(16)
    _states[state] = time.time()
    return "https://accounts.spotify.com/authorize?" + urlencode({
        "client_id": config.SPOTIFY_CLIENT_ID, "response_type": "code", "scope": SCOPES,
        "redirect_uri": config.SPOTIFY_REDIRECT_URI, "state": state})


def finish_login(code: str, state: str) -> str:
    if _states.pop(state, 0) < time.time() - 600:
        raise SpotifyUnavailable("Login expired, try again.")
    r = httpx.post("https://accounts.spotify.com/api/token", timeout=10,
                   auth=(config.SPOTIFY_CLIENT_ID, config.SPOTIFY_CLIENT_SECRET),
                   data={"grant_type": "authorization_code", "code": code, "redirect_uri": config.SPOTIFY_REDIRECT_URI})
    if r.status_code != 200:
        raise SpotifyUnavailable("Spotify login failed. Is your account added as a user of the app (max 5)?")
    sid = secrets.token_urlsafe(24)
    _sessions[sid] = r.json()
    return sid


def _user_get(sid: str, url: str, **params):
    tok = _sessions.get(sid or "")
    if not tok:
        raise SpotifyUnavailable("Not logged in to Spotify.")
    r = httpx.get(url, params=params, timeout=15, headers={"Authorization": f"Bearer {tok['access_token']}"})
    if r.status_code == 401:
        _sessions.pop(sid, None)
        raise SpotifyUnavailable("Spotify session expired, log in again.")
    if r.status_code != 200:
        raise SpotifyUnavailable(f"Spotify said no (HTTP {r.status_code}).")
    return r.json()


def my_playlists(sid: str):
    out, url = [], "https://api.spotify.com/v1/me/playlists"
    while url and len(out) < 200:
        d = _user_get(sid, url, limit=50) if "?" not in url else _user_get(sid, url)
        out += [{"id": p["id"], "name": p["name"], "image": (p.get("images") or [{}])[0].get("url")}
                for p in d.get("items", []) if p]
        url = d.get("next")
    return out


def my_playlist_tracks(sid: str, pid: str, limit: int = 120):
    tracks = []
    for path in ("items", "tracks"):  # Spotify renamed /tracks to /items in 2026; try both
        try:
            d = _user_get(sid, f"https://api.spotify.com/v1/playlists/{pid}/{path}", limit=100)
        except SpotifyUnavailable:
            continue
        for it in d.get("items", []):
            t = it.get("item") or it.get("track") or {}
            if t.get("name"):
                tracks.append({"title": t["name"], "artist": ", ".join(a["name"] for a in t.get("artists", []))})
        if tracks:
            return tracks[:limit]
    raise SpotifyUnavailable("Couldn't read that playlist. Spotify only allows playlists you own or collaborate on.")
