"""An event's own copy of its route (docs/design/courses-and-events.md, phase 1).

An event on a **private** route its organizer can edit uses that route directly: editing it from the
event edits the route, as before. An event on a **published** route (public, public after the event, or
shared with a club), or on one its organizer can't edit, uses the version it was given, as published.
To change anything for the event, the organizer makes the event its own copy (Make this event's own
copy): the version, with its stops and positions, is copied into a route that belongs to the event
(routes.event_id), and the event moves to the copy. The copy:

- never shows in the library, My routes, Featured, counts or region counts (no route_regions rows);
- is seen and edited by the event's organizers (and its club's admins), never shared or published;
- remembers its source (copied_from_id) and the source version it was made from (source_version_id),
  so the event page can offer the source's newer versions (Use version N: the copy takes the newer
  course, keeping its own layer and stops: take_source_update);
- is deleted with its event, and dropped when the event switches to another route.
"""
from flask import g

import db
import perms

COPY_COLS = ("description", "author_name", "attribution_note", "start_address", "end_address", "area_towns",
             "area_counties", "area_note", "difficulty", "tags", "measured_on", "distance", "driving_time_s", "photo",
             "mileages_from_map")
POSITION_COLS = ("lat", "lon", "accuracy_m", "samples", "spread_m", "adj_lat", "adj_lon", "photo", "note")


def migrate(con):
    have = {r[1] for r in con.execute("PRAGMA table_info(routes)")}
    if "event_id" not in have:
        con.execute("ALTER TABLE routes ADD COLUMN event_id INTEGER")
    if "source_version_id" not in have:
        con.execute("ALTER TABLE routes ADD COLUMN source_version_id INTEGER")
    con.execute("CREATE INDEX IF NOT EXISTS ix_routes_event ON routes(event_id)")


def is_copy(route):
    return route is not None and "event_id" in route.keys() and route["event_id"] is not None


def published(route):
    """Shared beyond its editors: public, public after the event, or with a club."""
    return route["visibility"] != "private"


def uses_as_published(e, route, user=None):
    """Does the event use this route as it was published, so that a change needs the event's own copy?
    True for a published route, or one the user can't edit; False for the event's own copy, and for a
    private route the user can edit (used directly)."""
    user = g.get("user") if user is None else user
    if is_copy(route):
        return route["event_id"] != e["id"]          # another event's copy: never edited from this one
    return published(route) or not perms.can_edit_route(route, user)


def can_edit_for_event(e, route, user=None):
    """Can the user change the event's route from the event (its editor, stop editors, checkpoints,
    positions, measuring, route type)?"""
    user = g.get("user") if user is None else user
    return perms.can_edit_event(e, user) and not uses_as_published(e, route, user)


def make_copy(e, user, version_id=None, source_id=None, source_version_id=None):
    """Copy the event's route version (or `version_id`) into a route of the event's own, and move the
    event to it. The source defaults to the version's route. Returns the copy's id."""
    vid = version_id or e["route_version_id"]
    v = db.one("SELECT * FROM route_versions WHERE id = ?", vid)
    route = db.one("SELECT * FROM routes WHERE id = ?", v["route_id"])
    if source_id is None:
        source_id, source_version_id = route["id"], v["id"]
    stamp = db.now()
    new = db.insert("routes", name=route["name"], kind=route["kind"], owner_user_id=user["id"],
                    owner_club_id=e["club_id"], visibility="private", event_id=e["id"], copied_from_id=source_id,
                    source_version_id=source_version_id, created_at=stamp, updated_at=stamp,
                    **{k: route[k] for k in COPY_COLS})
    nvid = db.insert("route_versions", route_id=new, number=1, text=v["text"], extra_info=v["extra_info"],
                     distance_mi=v["distance_mi"], perfect_time_s=v["perfect_time_s"],
                     n_instructions=v["n_instructions"], n_checkpoints=v["n_checkpoints"], n_transit=v["n_transit"],
                     text_before_stops=v["text_before_stops"],
                     note=f"This event's own copy of {route['name']} v{v['number']}", created_by=user["id"],
                     created_at=stamp)
    import positions
    positions.copy_forward(v["id"], nvid)
    track = db.one("SELECT * FROM route_tracks WHERE version_id = ?", v["id"])
    if track:
        db.insert("route_tracks", route_id=new, version_id=nvid, points_json=track["points_json"],
                  length_m=track["length_m"], recorded_by=track["recorded_by"], recorded_at=track["recorded_at"])
    db.update("routes", "id = ?", [new], current_version_id=nvid)
    db.update("events", "id = ?", [e["id"]], route_version_id=nvid, updated_at=stamp)   # same content: nothing to clear
    return new


def tsd_roads(course_text):
    """TSD rally text for a course's roads alone: its instructions, mileages and positions, in the odometer
    check and rally sections, with no speeds, pauses, out points or checkpoints yet."""
    import course
    out, section = [], None
    for c in course.course_lines(course_text):
        if c["section"] != section:
            section = c["section"]
            out += ([""] if out else []) + ["[ODOMETER CHECK]" if section == "odo" else "[RALLY]"]
        if c["note"]:
            out.append(f"NOTE | {c['text']}")
        else:
            out.append(course._join(course._trim([c["mileage"], c["text"], "", "", "", "", c["where"]])))
    return "\n".join(out) + "\n"


def roads_body(v, src_kind, kind):
    """A version's roads, without what was laid on them (speeds and checkpoints, stops), as the body of
    a route of type `kind`."""
    import convert
    import course
    import kinds
    import routeinfo
    import stops
    if kinds.layout(src_kind) == "tsd":
        body = tsd_roads(course.stored(v["id"])[0])
    else:
        body = routeinfo.body(stops.strip(v["text"]))
    return convert.convert(body, src_kind, kind)[0] if kind != src_kind else body


def has_layer(route, vid=None):
    """Has the course something laid on it of its own: a TSD rally's speeds, out points or checkpoints,
    or a live type's stops? (Run this course then offers it As published.)"""
    import course
    import stopstore
    vid = vid or route["current_version_id"]
    if route["kind"] == "tsd":
        layer = course.stored(vid)[2]
        if any(lay["out"] or any(lay["rest"]) for lay in layer.get("lines", {}).values()):
            return True
        return any(course._is_cp((raw.split("|") + [""] * 6)[5].strip()) for _, raw in layer.get("extras", []))
    return bool(stopstore.rows(vid))


def make_bare_copy(e, user, kind):
    """The event's own copy of its course's roads alone, as type `kind`: Run this course, Just the roads.
    The copy keeps the course as its source, so a newer course is offered as usual. Returns its id."""
    import routeinfo
    v = db.one("SELECT * FROM route_versions WHERE id = ?", e["route_version_id"])
    route = db.one("SELECT * FROM routes WHERE id = ?", v["route_id"])
    text = routeinfo.compose(kind, route["name"], roads_body(v, route["kind"], kind))
    stamp = db.now()
    new = db.insert("routes", name=route["name"], kind=kind, owner_user_id=user["id"], owner_club_id=e["club_id"],
                    visibility="private", event_id=e["id"], copied_from_id=route["id"], source_version_id=v["id"],
                    created_at=stamp, updated_at=stamp, **{k: route[k] for k in COPY_COLS})
    nvid = db.insert("route_versions", route_id=new, number=1, text=text, extra_info="",
                     note=f"The roads of {route['name']} v{v['number']}, for this event", created_by=user["id"],
                     created_at=stamp, **routeinfo.stats(kind, text))
    track = db.one("SELECT * FROM route_tracks WHERE version_id = ?", v["id"])
    if track:
        db.insert("route_tracks", route_id=new, version_id=nvid, points_json=track["points_json"],
                  length_m=track["length_m"], recorded_by=track["recorded_by"], recorded_at=track["recorded_at"])
    db.update("routes", "id = ?", [new], current_version_id=nvid)
    db.update("events", "id = ?", [e["id"]], route_version_id=nvid, updated_at=stamp)
    return new


def derive(e, user):
    """Change the roads: the event's own copy becomes a course of the organizer's own, private and based
    on the copy's source ("Based on Gold Country Loop by Bob"), with the event's layer and stops on it. The
    event moves to it (a private course of their own is used directly, so its roads change freely) and
    the copy is dropped. Returns the new course's id."""
    import regions
    import routeinfo
    v = db.one("SELECT * FROM route_versions WHERE id = ?", e["route_version_id"])
    copy = db.one("SELECT * FROM routes WHERE id = ?", v["route_id"])
    src = source_of(copy)
    base = src["name"] if src else copy["name"]
    name = f"{base} ({e['title']})" if e["title"].strip().lower() != base.strip().lower() else f"{base} (variation)"
    stamp = db.now()
    new = db.insert("routes", name=name, kind=copy["kind"], owner_user_id=user["id"], visibility="private",
                    copied_from_id=src["id"] if src else None, created_at=stamp, updated_at=stamp,
                    **{k: copy[k] for k in COPY_COLS})
    if src:
        regions.copy_route(src["id"], new)
    text = routeinfo.compose(copy["kind"], name, routeinfo.body(v["text"]))
    nvid = db.insert("route_versions", route_id=new, number=1, text=text, extra_info=v["extra_info"],
                     note=f"Based on {base}, with the roads changed for {e['title']}", created_by=user["id"],
                     created_at=stamp, **routeinfo.stats(copy["kind"], text))
    import positions
    positions.copy_forward(v["id"], nvid)
    track = db.one("SELECT * FROM route_tracks WHERE version_id = ?", v["id"])
    if track:
        db.insert("route_tracks", route_id=new, version_id=nvid, points_json=track["points_json"],
                  length_m=track["length_m"], recorded_by=track["recorded_by"], recorded_at=track["recorded_at"])
    db.update("routes", "id = ?", [new], current_version_id=nvid)
    db.update("events", "id = ?", [e["id"]], route_version_id=nvid, updated_at=stamp)    # same content
    drop(copy["id"], keep_event=e["id"])
    return new


def source_of(route):
    """The route an event's copy was made from, if it still exists."""
    if not is_copy(route) or not route["copied_from_id"]:
        return None
    return db.one("SELECT * FROM routes WHERE id = ?", route["copied_from_id"])


def source_update(route):
    """The source's newer version, for an event's copy, when its **course** has changed since the copy
    was made (a change to the source's own layer, such as its speeds, is nothing for the event), or None."""
    src = source_of(route)
    if src is None or not src["current_version_id"] or src["current_version_id"] == route["source_version_id"]:
        return None
    newer = db.one("SELECT * FROM route_versions WHERE id = ?", src["current_version_id"])
    base = db.one("SELECT number, course_revision_id FROM route_versions WHERE id = ?", route["source_version_id"])
    if base is not None and newer["number"] <= base["number"]:
        return None
    if base is not None and base["course_revision_id"] == newer["course_revision_id"]:
        return None
    return newer


def take_source_update(route, user):
    """Give the event's copy the source's newer **course**, keeping everything the event laid on it: a
    TSD rally's speeds, pauses, sections, checkpoints and notes stay on their lines (matched by line id,
    course.py), and the event's stops, with their positions, stay as they are. Changes the source made to
    its own layer (its speeds, its stops) don't come across. Returns the new version's id."""
    import course
    newer = source_update(route)
    cur = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
    src = source_of(route)
    if src["kind"] == route["kind"]:
        src_course, src_uids, _ = course.stored(newer["id"])
        _, _, own_layer = course.stored(cur["id"])
        text = course.compose(src_course, src_uids, own_layer, route["kind"])
    else:                                   # run as another type (Just the roads): its roads, in this type
        import routeinfo
        body = roads_body(newer, src["kind"], route["kind"])
        if route["kind"] == "tsd":
            own_course, own_uids, own_layer = course.stored(cur["id"])
            c, uids, _ = course.split(body, "tsd")
            text = course.compose(c, course.carry(own_course, own_uids, c, uids), own_layer, "tsd")
        else:
            text = routeinfo.compose(route["kind"], route["name"], body)
    stamp = db.now()
    number = db.one("SELECT MAX(number) AS n FROM route_versions WHERE route_id = ?", route["id"])["n"] + 1
    src = source_of(route)
    import routeinfo
    st = routeinfo.stats(route["kind"], text)
    nvid = db.insert("route_versions", route_id=route["id"], number=number, text=text, extra_info=cur["extra_info"],
                     note=f"The course of {src['name']} v{newer['number']}, with this event's own layer",
                     created_by=user["id"], created_at=stamp, **st)
    import positions
    positions.copy_forward(cur["id"], nvid)            # the event's own stops and positions
    db.update("routes", "id = ?", [route["id"]], current_version_id=nvid, source_version_id=newer["id"],
              measured_on=src["measured_on"], mileages_from_map=src["mileages_from_map"],   # the new roads' own
              updated_at=stamp)
    return nvid


def drop(route_id, keep_event=None):
    """Delete an event's copy that no event uses any more (keep_event: an event still pointing at it,
    which is about to move)."""
    route = db.one("SELECT * FROM routes WHERE id = ?", route_id)
    if not is_copy(route):
        return
    still = db.one("SELECT 1 FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                   "WHERE v.route_id = ? AND e.id != ?", route_id, keep_event or 0)
    if still:
        return
    db.run("DELETE FROM routes WHERE id = ?", route_id)
    import routephoto
    routephoto.forget(route["photo"])
