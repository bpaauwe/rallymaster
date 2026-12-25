import os
import sys

APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)


def _load_env(path):
    """Settings from a .env file next to this one (KEY=value lines), for hosts where setting environment
    variables is awkward. Variables already set win. The file is kept out of git (.gitignore)."""
    if not os.path.exists(path):
        return
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env(os.path.join(APP_DIR, ".env"))

from app import app as application  # noqa: E402
