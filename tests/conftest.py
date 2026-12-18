import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(os.path.dirname(HERE), "tsd_rally")
sys.path.insert(0, APP_DIR)
os.environ.setdefault("SECRET_KEY", "test-secret")


@pytest.fixture()
def app(tmp_path):
    os.environ["RALLY_DATABASE"] = str(tmp_path / "module.sqlite3")   # the module-level app
    import app as app_module
    a = app_module.create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite3"), "SECRET_KEY": "test",
                               "ADMIN_EMAIL": "master@example.com", "ADMIN_PASSWORD": "masterpass1",
                               "ADMIN_NAME": "Master", "PROOF_DIR": str(tmp_path / "proof"),
                               "AVATAR_DIR": str(tmp_path / "avatars")})
    return a


class Client:
    """A test client that keeps the CSRF token and signs people up and in."""

    def __init__(self, app):
        self.app = app
        self.c = app.test_client()

    def token(self):
        with self.c.session_transaction() as s:
            if "csrf" not in s:
                s["csrf"] = "tok-" + os.urandom(6).hex()
            return s["csrf"]

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, data=None, csrf=True, **kw):
        data = dict(data or {})
        if csrf:
            data.setdefault("csrf_token", self.token())
        return self.c.post(url, data=data, **kw)

    def signup(self, name, email, verify=True, password="password123", plan="premium"):
        """A new account. Premium by default, so tests of features aren't tests of plans; the plan tests
        (test_plans.py) ask for plan="free"."""
        r = self.post("/signup", {"name": name, "email": email, "password": password, "terms": "1"})
        assert r.status_code == 302, r.data
        if verify:
            body = self.app.extensions["outbox"][-1]["body"]
            link = re.search(r"http://localhost(/verify/\S+)", body).group(1)
            assert self.get(link).status_code == 302
        if plan != "free":
            with self.app.app_context():
                import db
                db.run("UPDATE users SET plan = ? WHERE email = ?", plan, email)
        return self

    def login(self, email, password="password123"):
        return self.post("/login", {"email": email, "password": password})

    def logout(self):
        return self.post("/logout")


@pytest.fixture()
def client(app):
    return lambda: Client(app)


@pytest.fixture()
def master(app):
    """The master account (RALLY_ADMIN_EMAIL), signed in."""
    m = Client(app)
    assert m.login("master@example.com", "masterpass1").status_code == 302
    return m


@pytest.fixture()
def make_club(master):
    """make_club("Example SCC", "bob@example.com"): a site admin creates the club with that admin."""
    def make(name, admin_email=None, region=""):
        r = master.post("/admin/clubs/new", {"name": name, "region": region, "admin_email": admin_email or ""})
        assert r.status_code == 302
    return make


# The event stages (stages.py) replaced the old live status. Tests move an event straight to a stage;
# the moves themselves (and their rules) are tested in test_event_stages.py.
OLD_LIVE = {"closed": ("draft", "viewing"), "open": ("active", "viewing"), "running": ("active", "running"),
            "scoring": ("active", "scoring"), "final": ("closed", "scoring")}


def set_stage(client, eid, status, phase=None):
    import db
    with client.app.app_context():
        if phase:
            db.run("UPDATE events SET status = ?, live_status = ? WHERE id = ?", status, phase, eid)
        else:
            db.run("UPDATE events SET status = ? WHERE id = ?", status, eid)


def live_state(client, eid, old, **settings):
    """Live settings (self sign-up, live window), then the stage that matches an old live status."""
    if settings:
        set_stage(client, eid, "open")
        data = {"self_signup": "off", "live_from": "", "live_until": ""}
        data.update(settings)
        client.post(f"/events/{eid}/live", data)
    set_stage(client, eid, *OLD_LIVE[old])
