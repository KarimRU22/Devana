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
