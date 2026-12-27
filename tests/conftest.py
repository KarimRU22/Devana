import os
import sys
import tempfile
from pathlib import Path

os.environ["DEVANA_MOCK"] = "1"
os.environ["SPOTIFY_CLIENT_ID"] = "test-id"  # dummy values: tests must not depend on a local .env
os.environ["SPOTIFY_CLIENT_SECRET"] = "test-secret"
os.environ["DEVANA_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
