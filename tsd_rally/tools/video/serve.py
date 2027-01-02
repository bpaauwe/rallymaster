"""A throwaway CarRallys for filming: a fresh database, Bob (Premium) signed up, the road map, served on
http://127.0.0.1:5077. Prints the session cookie Bob's browser should carry.

    python3 serve.py
"""
import os
import pathlib
import re
import sys
import tempfile
import threading

from paths import APP, WORK, ROAD_MAP, PORT
sys.path.insert(0, str(APP))
sys.path.insert(0, str(APP / "tools"))
tmp = pathlib.Path(tempfile.mkdtemp(prefix="film-"))
os.environ["RALLY_DATABASE"] = str(tmp / "module.sqlite3")
os.environ["RALLY_MAP_IN_PROCESS"] = "1"

import app as app_module  # noqa: E402
from screenshots import Client  # noqa: E402

app = app_module.create_app({"TESTING": True, "DATABASE": str(tmp / "film.sqlite3"), "SECRET_KEY": "film",
                             "ADMIN_EMAIL": "master@example.com", "ADMIN_PASSWORD": "masterpass1",
                             "ADMIN_NAME": "Site admin", "PUBLIC_URL": "https://car-rallys.com",
                             "PHOTO_DIR": str(tmp / "photos"), "PROOF_DIR": str(tmp / "proof"),
                             "ROAD_MAP": ROAD_MAP})
app.config["TESTING"] = False
bob = Client(app).signup("Bob Paauwe", "bob@example.com")
with bob.c.session_transaction() as s:
    pass
cookie = bob.c.get_cookie("session")
(WORK / "cookie.txt").write_text(cookie.value)
print("cookie written", flush=True)

from werkzeug.serving import make_server  # noqa: E402
srv = make_server("127.0.0.1", PORT, app, threaded=True)
srv.serve_forever()
