import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "")
# Mock mode: no network calls, deterministic fake readings. On automatically without an OpenAI key.
MOCK = os.getenv("DEVANA_MOCK", "0") == "1" or not OPENAI_API_KEY
# Must match a Redirect URI registered in the Spotify developer dashboard.
SPOTIFY_REDIRECT_URI = os.getenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback")
DB_PATH = os.getenv("DEVANA_DB", str(ROOT / "devana.db"))
MAX_TRACKS = 120
