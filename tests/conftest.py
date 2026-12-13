import os
import sys
import tempfile
from pathlib import Path

os.environ["DEVANA_MOCK"] = "1"
os.environ["DEVANA_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
