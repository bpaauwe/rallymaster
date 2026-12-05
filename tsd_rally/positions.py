"""Where a route's stops are, and their photos: organizer-only data, in each stop's row.

  route_stops           one row per stop per route version (stopstore.py): with the stop's
                        definition, the captured position (with accuracy, readings used and
                        scatter), an optional adjusted pin, a photo and a note
  stop_drafts           whole stops changed and not saved yet (deleted=1 for one removed); Save
                        version turns them all into one new route version, so a session in the
                        field doesn't make a version per stop
  event_stop_overrides  a pin corrected on an event's results page; it wins for that event only

Stops are copied forward whenever a new version is made from an old one (copy_forward), so
editing the route text never loses them. Distances are meters, as GPS reports them.

Photos are files in instance/photos (RALLY_PHOTOS) named by a hash of their content, so versions
share them and a name can't be guessed. Only the route's editors, the event's organizers and
helpers once the event is active, and teams the route is open to may see one (can_view_photo).
"""
import hashlib
import os

from flask import current_app

import db
import perms

FIELDS = ("lat", "lon", "accuracy_m", "samples", "spread_m", "adj_lat", "adj_lon", "photo", "note")


def for_version(vid):
    """{STOP_KEY: row} for a route version (route_stops rows)."""
    return {r["stop_key"]: r for r in db.all("SELECT * FROM route_stops WHERE route_version_id = ?", vid)}


def drafts(route_id):
    return {r["stop_key"]: r for r in db.all("SELECT * FROM stop_drafts WHERE route_id = ?", route_id)}


def current(route, key):
    """A stop's draft if it has one, else its saved row in the route's current version (or None)."""
    key = key.upper()
    d = db.one("SELECT * FROM stop_drafts WHERE route_id = ? AND stop_key = ?", route["id"], key)
    return d or db.one("SELECT * FROM route_stops WHERE route_version_id = ? AND stop_key = ?",
                       route["current_version_id"], key)


def copy_forward(from_vid, to_vid, kind_map=None):
    """Give a new version the stops (and positions) of the version it was made from."""
    import stopstore
    stopstore.copy_forward(from_vid, to_vid, kind_map)


def save_draft(route_id, key, values, user_id):
    """Keep a change to one stop as a draft: `values` are the columns that change (position
    fields here; the stop editors also change its definition). The rest comes from the stop as it
    stands (its draft, else its saved row)."""
    import stopstore
    route = db.one("SELECT * FROM routes WHERE id = ?", route_id)
    base = current(route, key)
    row = {c: (base[c] if base is not None and c in base.keys() else None) for c in stopstore.COLS}
    row.update({k: v for k, v in values.items() if k in stopstore.COLS})
    row["note"] = row["note"] or ""
    for c in ("place", "options_json", "title", "details"):
        row[c] = row[c] if row[c] is not None else ("{}" if c == "options_json" else "")
    cols = ", ".join(stopstore.COLS)
    db.run(f"INSERT OR REPLACE INTO stop_drafts (route_id, stop_key, {cols}, deleted, updated_by, updated_at) "
           f"VALUES (?, ?, {', '.join('?' * len(stopstore.COLS))}, ?, ?, ?)",
           route_id, key.upper(), *[row[c] for c in stopstore.COLS], int(bool(values.get("deleted"))), user_id,
           db.now())


def discard_drafts(route_id):
    db.run("DELETE FROM stop_drafts WHERE route_id = ?", route_id)


def apply_drafts(route, user_id):
    """Save every draft as one new version of the route. Returns (version number, keys)."""
    import stopstore
    return stopstore.save_version(route, user_id, None)


def overrides(event_id):
    return {r["stop_key"]: r for r in db.all("SELECT * FROM event_stop_overrides WHERE event_id = ?", event_id)}


def reference_point(row, override=None, stop=None):
    """Where a stop is for scoring: the event's corrected pin, else the adjusted pin, else the
    capture, else a position typed on the stop's [STOPS] line (38.7421,-120.7987)."""
    if override is not None:
        return override["lat"], override["lon"]
    if row is not None:
        if row["adj_lat"] is not None and row["adj_lon"] is not None:
            return row["adj_lat"], row["adj_lon"]
        if row["lat"] is not None and row["lon"] is not None:
            return row["lat"], row["lon"]
    if stop is not None and stop.place == "coords":
        return stop.lat, stop.lon
    return None


# ---------------------------------------------------------------- photos

def photo_dir():
    return current_app.config.get("PHOTO_DIR") or os.path.join(current_app.instance_path, "photos")


def sniff_image(data):
    """File extension for JPEG, PNG or WebP bytes, else None (the file name is never trusted)."""
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def save_photo(data):
    """Store image bytes; returns the file name. Raises ValueError if it isn't an image we take."""
    ext = sniff_image(data)
    if not ext:
        raise ValueError("That file isn't a JPEG, PNG or WebP image.")
    name = hashlib.sha256(data).hexdigest()[:32] + ext
    os.makedirs(photo_dir(), exist_ok=True)
    path = os.path.join(photo_dir(), name)
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(data)
    return name


def can_view_ref_photo(name, user, team=None, team_event=None):
    """A reference photo (a question's sign, say) is the organizers': the route's editors and an
    event's organizers (not helpers) see it, and a team only once its event's results are out."""
    import stages
    versions = {r["route_version_id"] for r in db.all("SELECT route_version_id FROM route_stops WHERE ref_photo = ?", name)}
    route_ids = {r["route_id"] for r in db.all("SELECT route_id FROM stop_drafts WHERE ref_photo = ?", name)}
    if versions:
        route_ids |= {r["route_id"] for r in db.all(
            "SELECT DISTINCT route_id FROM route_versions WHERE id IN (%s)" % ",".join("?" * len(versions)), *versions)}
    if not route_ids:
        return False
    if team is not None and team_event is not None and team_event["route_version_id"] in versions \
            and stages.results_public(team_event):
        return True
    if user is None:
        return False
    for rid in route_ids:
        r = db.one("SELECT * FROM routes WHERE id = ?", rid)
        if r is not None and perms.can_edit_route(r, user):
            return True
    if versions:
        for e in db.all("SELECT * FROM events WHERE route_version_id IN (%s)" % ",".join("?" * len(versions)), *versions):
            if perms.can_edit_event(e, user):
                return True
    return False


def can_view_photo(name, user, team=None, team_event=None):
    """May this person (or this phone's team) see the photo? A team sees its event's photos once the
    route is open to it (stages.team_sees_route); people see them as they may see the route or the
    event's content (perms)."""
    import stages
    if can_view_ref_photo(name, user, team, team_event):
        return True
    # (a clue trail place's story photo is a team's as its clue photo is: shown once it's found)
    versions = {r["route_version_id"] for r in db.all("SELECT route_version_id FROM route_stops WHERE photo = ? OR story_photo = ?",
                                                      name, name)}
    route_ids = {r["route_id"] for r in db.all("SELECT route_id FROM stop_drafts WHERE photo = ? OR story_photo = ?", name, name)}
    if versions:
        route_ids |= {r["route_id"] for r in db.all(
            "SELECT DISTINCT route_id FROM route_versions WHERE id IN (%s)" % ",".join("?" * len(versions)), *versions)}
    if not route_ids:
        return False
    if team_event is not None and team_event["route_version_id"] in versions and stages.team_sees_route(team_event, team):
        return True
    if user is None:
        return False
    for rid in route_ids:
        r = db.one("SELECT * FROM routes WHERE id = ?", rid)
        if r is not None and perms.can_edit_route(r, user):
            return True
    if versions:
        for e in db.all("SELECT * FROM events WHERE route_version_id IN (%s)" % ",".join("?" * len(versions)),
                        *versions):
            if perms.can_see_event_content(e, user):
                return True
    return False
