"""Events and the signed-in home page (dashboard).

An event is one running of one route version, for a club, with its own title, date, start time,
logo, organizers and print list. Only club organizers and admins create events, and events are
never public. The print list is in event_documents, one row per kind, printed in DOC_ORDER.
"""
import io
import json
import re
from datetime import date, timedelta

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for

import auth
import clubs
import db
import drive
import kinds as route_kinds
import live
import perms
import plans
import routeinfo
import sheet
import stages
import stopstore
import audience
import eventroute
import paper
import units

bp = Blueprint("events", __name__)

# Paper photo, Q&A and poker sheets (paper.py) come last: optional backups for an event that runs live.
DOC_ORDER = ("cover", "general_instructions", "participant", "master", "measure", "info") + tuple(paper.ALL)
DOC_LABELS = {"cover": "Cover page", "general_instructions": "General instructions",
              "participant": "Participant route sheets", "master": "Rally master sheet", "measure": "Measure sheet",
              "info": "Additional information", **paper.ALL}
SHEET_KINDS = ("participant", "master", "measure", "info")
# What a share link for an event opens: (label, print list kinds)
SHARE_SCOPES = {
    "info": ("Cover page and general instructions", ("cover", "general_instructions")),
    "entrant": ("What entrants need: cover page, general instructions, participant sheets, additional information, "
                "and on paper the photo sheet, question sheet and scorecards",
                ("cover", "general_instructions", "participant", "info", "photos", "questions", "scorecard")),
    "all": ("Everything in the print list, including the rally master and measure sheets", DOC_ORDER),
}


PAPER_FOR_TEAMS = ("photos", "questions", "scorecard")      # the paper sheets teams get (not the keys)


def doc_applies(kind, route_kind):
    """Whether a print list item belongs on an event with this route type."""
    if kind == "master":
        return route_kind == "tsd"
    if kind in paper.ALL:
        return kind in paper.modes_for(route_kind)
    return True


def doc_defaults(kind, cars, has_gi=False, on_paper=False):
    """A new print list item's include and copies. The paper sheets start unticked, but ticked for an
    event on paper (their keys stay unticked); the photo and question sheets are one per car, and
    scorecards are two to a page."""
    if kind in paper.ALL:
        include = 1 if on_paper and kind in PAPER_FOR_TEAMS else 0
    else:
        include = 0 if kind in ("measure", "info") or (kind == "general_instructions" and not has_gi) else 1
    copies = cars if kind in PER_CAR else (cars + 1) // 2 if kind == "scorecard" else 1
    return include, copies


def doc_label(kind, route_kind):
    if kind == "participant" and route_kinds.is_drive_layout(route_kind):
        return "Driver sheets"
    return DOC_LABELS[kind]


# ---------------------------------------------------------------- dashboard

# The dashboard's tables can be sorted by their headers; the choice is kept in the user's prefs.
# Each key: (header, how to read the value from a row). Empty values sort last either way.
STATUS_ORDER = {s: i for i, s in enumerate(stages.STAGES + ("cancelled",))}
EVENT_SORTS = {
    "title": ("Event", lambda e: e["title"].lower()),
    "date": ("Date", lambda e: e["event_date"]),
    "club": ("Club", lambda e: e["club_name"].lower()),
    "route": ("Course", lambda e: e["route_name"].lower()),
    "role": ("Your role", lambda e: e["role"]),
    "status": ("Status", lambda e: STATUS_ORDER.get(e["status"], 9)),
}
ROUTE_SORTS = {
    "name": ("Course", lambda r: r["name"].lower()),
    "type": ("Type", lambda r: r["kind_label"]),
    "miles": ("Miles", lambda r: r["eff_distance"]),
    "visibility": ("Visibility", lambda r: r["vis_label"]),
    "role": ("Your role", lambda r: r["my_role"]),
    "updated": ("Updated", lambda r: r["updated_at"]),
}
SORT_DEFAULTS = {"events": ("date", "desc"), "routes": ("updated", "desc")}
VIS_FILTER = {"private": "Private", "public_after": "Public on a date", "public": "Public"}


def table_sort(table, keys, prefs):
    """(key, direction) for a table: from the link just clicked (and remembered), or remembered, or
    the default."""
    key, direction = request.args.get(f"{table}_sort"), request.args.get(f"{table}_dir")
    if key in keys and direction in ("asc", "desc"):
        prefs[f"sort_{table}"] = [key, direction]
        return key, direction, True
    saved = prefs.get(f"sort_{table}")
    if isinstance(saved, list) and len(saved) == 2 and saved[0] in keys and saved[1] in ("asc", "desc"):
        return saved[0], saved[1], False
    return (*SORT_DEFAULTS[table], False)


def sorted_rows(rows, keys, key, direction):
    read = keys[key][1]
    have = [r for r in rows if read(r) not in (None, "")]
    empty = [r for r in rows if read(r) in (None, "")]
    return sorted(have, key=read, reverse=direction == "desc") + empty


def sort_headers(table, keys, key, direction):
    """For the template: each header's label, link and state (aria-sort)."""
    out = []
    for k, (label, _) in keys.items():
        current = k == key
        nxt = "desc" if current and direction == "asc" else "asc"
        out.append({"label": label, "current": current,
                    "aria": ("ascending" if direction == "asc" else "descending") if current else None,
                    "arrow": ("▲" if direction == "asc" else "▼") if current else "",
                    "url": url_for("events.dashboard", **{f"{table}_sort": k, f"{table}_dir": nxt}) + f"#my-{table}"})
    return out


# Long lists (design 1.1.0): each list can be searched and filtered in the browser (static/lists.js).
# The filters (not the search) are kept in the user's prefs, as the sort order is.
LIST_FILTERS = {"events": {"when": ("upcoming", "past", "all"), "club": None},
                "routes": {"kind": None, "vis": None, "role": ("", "Owner", "Editor")}}
LIST_DEFAULTS = {"events": {"when": "upcoming", "club": ""}, "routes": {"kind": "", "vis": "", "role": ""}}
LIST_BOX = {"events": 6, "routes": 12}          # past this many rows, a list scrolls in its own box


def list_filters(prefs):
    """{table: {filter: value}} from the prefs, each value checked, falling back to the default."""
    out = {}
    for table, allowed in LIST_FILTERS.items():
        saved = prefs.get(f"filter_{table}") if isinstance(prefs.get(f"filter_{table}"), dict) else {}
        f = dict(LIST_DEFAULTS[table])
        for k, ok in allowed.items():
            v = saved.get(k)
            if isinstance(v, str) and len(v) <= 40 and (ok is None or v in ok):
                f[k] = v
        f["all_rows"] = bool(saved.get("all_rows"))
        out[table] = f
    return out


@bp.route("/dashboard/lists", methods=["POST"])
@auth.login_required
def save_list_filters():
    """Remember a list's filters (static/lists.js sends them as they change)."""
    table = request.form.get("table")
    if table not in LIST_FILTERS:
        abort(400)
    try:
        prefs = json.loads(g.user["prefs"] or "{}")
    except ValueError:
        prefs = {}
    prefs[f"filter_{table}"] = {k: request.form.get(k, "") for k in LIST_FILTERS[table]} | {"all_rows": request.form.get("all_rows") == "1"}
    prefs = dict(prefs, **{f"filter_{table}": list_filters(prefs)[table]})
    db.update("users", "id = ?", [g.user["id"]], prefs=json.dumps(prefs))
    return ("", 204)


@bp.route("/dashboard")
@auth.login_required
def dashboard():
    uid = g.user["id"]
    events = db.all(
        "SELECT e.*, CASE WHEN c.personal_user_id IS NULL THEN c.name ELSE 'My own' END AS club_name, "
        "c.personal_user_id, r.id AS route_id, r.name AS route_name, v.number AS version_number "
        "FROM events e JOIN clubs c ON c.id = e.club_id JOIN route_versions v ON v.id = e.route_version_id "
        "JOIN routes r ON r.id = v.route_id "
        "WHERE e.id IN (SELECT event_id FROM event_organizers WHERE user_id = ?) "
        "OR e.club_id IN (SELECT club_id FROM club_members WHERE user_id = ? AND role = 'admin' AND status = 'active') "
        "ORDER BY e.event_date IS NULL, e.event_date DESC", uid, uid)
    events = [dict(e, role="organizer" if e["personal_user_id"] else perms.event_role(e, g.user), stage_label=stages.label(e), stage_badge=stages.BADGES[stages.status(e)],
                   upcoming=stages.status(e) in ("draft", "open", "active"))
              for e in events if perms.can_view_event(e, g.user)]
    routes = db.all(
        f"SELECT r.*, {routeinfo.DISTANCE_SQL} AS eff_distance, v.number AS version_number, c.name AS club_name, "
        "CASE WHEN r.owner_user_id = ? THEN 'Owner' ELSE 'Editor' END AS my_role "
        "FROM routes r JOIN route_versions v ON v.id = r.current_version_id LEFT JOIN clubs c ON c.id = r.owner_club_id "
        "WHERE r.event_id IS NULL AND (r.owner_user_id = ? OR r.id IN (SELECT route_id FROM route_editors WHERE user_id = ?)) "
        "ORDER BY r.updated_at DESC", uid, uid, uid)
    routes = [dict(r, kind_label=route_kinds.label(r["kind"])) for r in routes]
    from library import visibility_label
    for r in routes:
        r["vis_label"] = visibility_label(r)
        r["can_share"] = perms.can_share_route(r, g.user)
        r["is_public"] = perms.is_public(r)
    my_clubs = db.all(
        "SELECT c.*, m.role, m.status, (SELECT COUNT(*) FROM club_members x WHERE x.club_id = c.id AND x.status = 'active') AS n_members "
        "FROM clubs c JOIN club_members m ON m.club_id = c.id WHERE m.user_id = ? AND c.personal_user_id IS NULL "
        "ORDER BY c.name", uid)
    # Requests waiting for this user: edit access to their routes, and people asking to join their clubs
    route_requests = [q for q in db.all(
        "SELECT q.*, u.name AS user_name, u.email AS user_email, r.name AS route_name, r.owner_user_id, r.owner_club_id "
        "FROM access_requests q JOIN users u ON u.id = q.user_id JOIN routes r ON r.id = q.target_id "
        "WHERE q.target = 'route' AND q.status = 'pending' ORDER BY q.created_at")
        if perms.can_manage_route({"owner_user_id": q["owner_user_id"], "owner_club_id": q["owner_club_id"]}, g.user)]
    join_requests = db.all(
        "SELECT c.name AS club_name, c.slug, COUNT(*) AS n FROM club_members m JOIN clubs c ON c.id = m.club_id "
        "WHERE m.status = 'pending' AND m.club_id IN (SELECT club_id FROM club_members WHERE user_id = ? "
        "AND role = 'admin' AND status = 'active') GROUP BY c.id ORDER BY c.name", uid)
    org_clubs = plans.can_create_events(g.user)
    all_clubs = db.all("SELECT name FROM clubs WHERE personal_user_id IS NULL ORDER BY name")
    try:
        prefs = json.loads(g.user["prefs"] or "{}")
    except ValueError:
        prefs = {}
    ek, ed, e_new = table_sort("events", EVENT_SORTS, prefs)
    rk, rd, r_new = table_sort("routes", ROUTE_SORTS, prefs)
    if e_new or r_new:
        db.update("users", "id = ?", [uid], prefs=json.dumps(prefs))
    events = sorted_rows(events, EVENT_SORTS, ek, ed)
    routes = sorted_rows(routes, ROUTE_SORTS, rk, rd)
    filters = list_filters(prefs)
    return render_template("dashboard.html", events=events, routes=routes, my_clubs=my_clubs, filters=filters, box=LIST_BOX,
                           event_clubs=sorted({e["club_name"] for e in events}, key=str.lower),
                           route_kinds_here=sorted({(r["kind"], r["kind_label"]) for r in routes}, key=lambda kv: kv[1]),
                           route_vis_here=sorted({(r["visibility"], VIS_FILTER.get(r["visibility"], r["visibility"])) for r in routes},
                                                 key=lambda kv: list(VIS_FILTER).index(kv[0]) if kv[0] in VIS_FILTER else 9),
                           route_roles_here=sorted({r["my_role"] for r in routes}),
                           event_headers=sort_headers("events", EVENT_SORTS, ek, ed),
                           bulk_clubs=db.all("SELECT id, name FROM clubs WHERE personal_user_id IS NULL ORDER BY name")
                           if perms.is_site_admin(g.user) else
                           db.all("SELECT c.id, c.name FROM clubs c JOIN club_members m ON m.club_id = c.id WHERE m.user_id = ? "
                                  "AND m.status = 'active' AND c.personal_user_id IS NULL ORDER BY c.name", uid),
                           bulk_back=url_for("events.dashboard") + "#my-routes",
                           route_headers=sort_headers("routes", ROUTE_SORTS, rk, rd),
                           route_requests=route_requests, join_requests=join_requests, org_clubs=org_clubs,
                           all_clubs=all_clubs)


# ---------------------------------------------------------------- creating and loading

def get_event(eid):
    e = db.one("SELECT * FROM events WHERE id = ?", eid)
    if e is None or not perms.can_view_event(e, g.user):
        abort(404)
    return e


def shared_kinds(eid):
    """Print list kinds this browser may open through share links for the event (empty: none)."""
    return {k for scope in perms.share_scopes("event", eid) for k in SHARE_SCOPES.get(scope, ("", ()))[1]}


def doc_event(eid, kind=None):
    """The event for a document request: (event, kinds or None for everything, response).
    Organizers and helpers see everything; someone with a share link sees what the link allows."""
    e = db.one("SELECT * FROM events WHERE id = ?", eid)
    if e is None:
        abort(404)
    if perms.can_see_event_content(e, g.user):
        return e, None, None
    seen = audience.doc_kinds(e)
    if seen is None:                       # a closed public event, for a signed-in member: everything
        return e, None, None
    kinds = shared_kinds(eid) | seen
    if not kinds:
        if g.user is None:
            flash("Sign in to continue.")
            return None, None, redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        abort(404)
    if kind is not None and kind not in kinds:
        abort(404)
    return e, kinds, None


def editable_event(eid):
    e = get_event(eid)
    if not perms.can_edit_event(e, g.user):
        abort(403)
    return e


def route_for_version(vid):
    return db.one("SELECT r.*, v.id AS version_id, v.number AS version_number, v.text AS version_text, "
                  "v.extra_info AS version_extra "
                  "FROM route_versions v JOIN routes r ON r.id = v.route_id WHERE v.id = ?", vid)


def bump_public_after(route_id, event_date):
    """A route that is Public after the event becomes public the day after its last event."""
    if not event_date:
        return
    r = db.one("SELECT * FROM routes WHERE id = ?", route_id)
    if r["visibility"] != "public_after" or not perms.can_edit_route(r, g.user):   # only its own editors' events
        return
    day_after = (date.fromisoformat(event_date) + timedelta(days=1)).isoformat()
    if not r["public_after"] or r["public_after"] < day_after:
        db.update("routes", "id = ?", [route_id], public_after=day_after)


def _clean_date(s):
    try:
        return date.fromisoformat((s or "").strip()).isoformat()
    except ValueError:
        return None


def _clean_checkin(s):
    """'HH:MM' from the form's time box, or '' (not said)."""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})", s or "")
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return ""
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def _clean_time(s):
    s = (s or "").strip()
    try:
        return sheet.tsd.fmt_clock(sheet.tsd.parse_clock(s)) if s else "09:00:00"
    except (ValueError, AttributeError):
        return "09:00:00"


def event_owner_choices(user):
    """[(value, label)] for the New event page's "Run it for": the clubs this person creates events for,
    and their own events ("personal", made on first use: plans.personal_club; on paper on Free)."""
    out = [(str(c["id"]), "My own events" if c["personal_user_id"] else c["name"]) for c in plans.event_clubs(user)]
    if not plans.personal_club(user):
        out.append(("personal", "My own events"))
    return out


def owner_paper_only(user, club_value):
    """Must an event for "Run it for" = club_value run on paper? (A Free member's own events.)"""
    if club_value == "personal":
        return not plans.is_premium(user)
    club = db.one("SELECT * FROM clubs WHERE id = ?", int(club_value)) if str(club_value).isdigit() else None
    return plans.paper_only(club)


def paper_choice(kind, paper_only, asked):
    """(paper flag, error) for a new event of this type: paper_only for a Free member's own events; else
    the photo, Q&A and poker types choose (asked: 'paper' or 'phones')."""
    if paper_only:
        if kind not in plans.PAPER_EVENT_KINDS:
            return None, ("Clue trails and course marker rallies run on the teams' phones, so they need Premium "
                          "or a club account's event.")
        return 1, None
    if kind in plans.PHONE_OPTIONAL:
        return (1 if asked == "paper" else 0), None
    return 0, None


def editable_routes(cols, join=""):
    """The routes this person can edit (an event's route is edited for each event: its stops, spots and
    checkpoints), by name: the only ones an event can use."""
    vis_sql, vis_args = perms.visible_sql(g.user)
    rows = db.all(f"SELECT r.*, {cols} FROM routes r {join} WHERE {vis_sql} ORDER BY r.name COLLATE NOCASE LIMIT 1000",
                  *vis_args)
    return [r for r in rows if perms.can_edit_route(r, g.user)][:500]


def _new_event_page(form, error=None, status=200):
    """The New event page: like New route, a page of its own (from My Dashboard, or a route's
    Create an event with ?route=)."""
    org_clubs = event_owner_choices(g.user)
    routes = editable_routes("r.id, r.name, r.kind, v.number", "JOIN route_versions v ON v.id = r.current_version_id")
    picked = db.one("SELECT r.id, r.name, r.kind, v.number FROM routes r JOIN route_versions v ON v.id = r.current_version_id "
                    "WHERE r.id = ?", form.get("route_id", type=int) if hasattr(form, "getlist") else form.get("route_id"))
    if picked and not any(r["id"] == picked["id"] for r in routes):
        full = db.one("SELECT * FROM routes WHERE id = ?", picked["id"])
        if perms.can_view_route(full, g.user) and not eventroute.is_copy(full):
            routes = [picked] + list(routes)        # a route seen in the library (Create an event)
    routes = [dict(r, kind_label=route_kinds.label(r["kind"]), live=live.is_live(r["kind"]),
                   choose=r["kind"] in plans.PHONE_OPTIONAL) for r in routes]
    paper_clubs = [v for v, _ in org_clubs if owner_paper_only(g.user, v)]
    return render_template("new_event.html", org_clubs=org_clubs, routes=routes, f=form, error=error,
                           paper_clubs=paper_clubs), status


def create_event(f, route, kind, paper_flag, values=None, version_id=None):
    """A new draft event on the route's current version, from the New event or Run this course form f
    (club_id, title, event_date, start_time, car_count), for an event of type `kind`. Returns its id."""
    # after the checks, so a refused event doesn't leave a personal club behind
    club_id = (plans.personal_club(g.user, create=True)["id"] if f.get("club_id") == "personal"
               else int(f.get("club_id")))
    title = f.get("title", "").strip() or route["name"]
    event_date = _clean_date(f.get("event_date"))
    stamp = db.now()
    club = db.one("SELECT * FROM clubs WHERE id = ?", club_id)
    is_live = live.is_live(kind) and not paper_flag
    cars = 1 if is_live else max(f.get("car_count", type=int) or 1, 1)        # a live event's follows its teams
    eid = db.insert("events", club_id=club_id, route_version_id=version_id or route["current_version_id"], title=title, paper=paper_flag,
                    event_date=event_date, start_time=_clean_time(f.get("start_time")), status="draft",
                    live_status="viewing", car_count=cars, logo_source="club" if club["logo"] else "none",
                    created_by=g.user["id"], created_at=stamp, updated_at=stamp, **(values or {}))
    db.insert("event_organizers", event_id=eid, user_id=g.user["id"], role="organizer")
    default_gi = db.one("SELECT id FROM documents WHERE club_id = ? AND kind = 'general_instructions' AND archived = 0 "
                        "AND is_default = 1", club_id)
    for pos, dkind in enumerate(DOC_ORDER):
        if not doc_applies(dkind, kind):
            continue
        include, copies = doc_defaults(dkind, cars, bool(default_gi), paper_flag)
        db.insert("event_documents", event_id=eid, kind=dkind, position=pos,
                  document_id=default_gi["id"] if dkind == "general_instructions" and default_gi else None,
                  include=include, copies=copies)
    bump_public_after(route["id"], event_date)
    return eid


@bp.route("/events/new", methods=["GET", "POST"])
@auth.login_required
def new_event():
    if not plans.can_create_events(g.user):
        return redirect(url_for("auth.login", next=request.full_path))
    if request.method == "GET":
        return _new_event_page({"route_id": request.args.get("route", type=int)})
    f = request.form
    allowed = dict(event_owner_choices(g.user))
    if f.get("club_id") not in allowed:
        return _new_event_page(f, "Choose who the event is for.", 403)
    route = db.one("SELECT * FROM routes WHERE id = ?", f.get("route_id", type=int))
    if route is None or not perms.can_view_route(route, g.user):
        return _new_event_page(f, "Choose a course for the event.", 400)
    if eventroute.is_copy(route):
        return _new_event_page(f, "Choose a course for the event.", 400)
    # Any route the organizer can see: a published one (or one they can't edit) is used as published, and
    # changes for the event go to the event's own copy (eventroute.py).
    paper_flag, why = paper_choice(route["kind"], owner_paper_only(g.user, f.get("club_id")), f.get("run_on"))
    if why:
        return _new_event_page(f, why, 403)
    eid = create_event(f, route, route["kind"], paper_flag)
    flash("Event created. Fill in the details and the print list.")
    return redirect(url_for("events.event", eid=eid))


PER_CAR = stages.PER_CAR


# ---------------------------------------------------------------- the event page

def ensure_docs(e):
    """Give an event made before a print list item existed (such as Additional information or the paper
    sheets) its row, and drop paper sheets that don't fit the route's type (after a type change)."""
    kind = route_for_version(e["route_version_id"])["kind"]
    have = {d["kind"] for d in db.all("SELECT kind FROM event_documents WHERE event_id = ?", e["id"])}
    for k in have:
        if k in paper.ALL and not doc_applies(k, kind):
            db.run("DELETE FROM event_documents WHERE event_id = ? AND kind = ?", e["id"], k)
    for pos, k in enumerate(DOC_ORDER):
        if k not in have and doc_applies(k, kind):
            copies = doc_defaults(k, e["car_count"] or 1)[1] if k in paper.ALL else 1
            db.insert("event_documents", event_id=e["id"], kind=k, position=pos, include=0, copies=copies)


def edocs(eid):
    return db.all("SELECT x.*, d.name AS doc_name, d.pages AS doc_pages, d.club_id AS doc_club_id, d.archived AS doc_archived "
                  "FROM event_documents x LEFT JOIN documents d ON d.id = x.document_id "
                  "WHERE x.event_id = ? ORDER BY x.position", eid)


@bp.route("/events/<int:eid>")
def event(eid):
    e = db.one("SELECT * FROM events WHERE id = ?", eid)
    if e is not None and not perms.can_view_event(e, g.user) and audience.level(e):
        return public_event(e)            # its announcement, or once closed its documents (audience.py)
    if g.user is None:                    # anyone else signs in first
        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
    e = get_event(eid)
    ensure_docs(e)
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    route = route_for_version(e["route_version_id"])
    latest = db.one("SELECT * FROM route_versions WHERE id = ?", route["current_version_id"])
    docs = edocs(eid)
    gi_row = next((d for d in docs if d["kind"] == "general_instructions"), None)
    choices = [dict(d) for d in clubs.gi_versions(e["club_id"])]
    if gi_row and gi_row["document_id"] and not any(c["id"] == gi_row["document_id"] for c in choices):
        choices.insert(0, {"id": gi_row["document_id"], "name": gi_row["doc_name"] +
                           (" (this event only)" if gi_row["doc_club_id"] is None else " (replaced at the club)")})
    organizers = db.all("SELECT u.id, u.name, u.email, o.role FROM event_organizers o JOIN users u ON u.id = o.user_id "
                        "WHERE o.event_id = ? ORDER BY o.role DESC, u.name", eid)
    other_routes = editable_routes("r.id, r.name")
    st = stages.status(e)
    can_edit = perms.can_edit_event(e, g.user)
    lv = live.event_context(e, route)
    n_teams = len(lv["teams"]) if lv else 0
    blurbs = stages.BLURBS if lv else stages.BLURBS_PRINTED
    stage = {"status": st, "label": stages.LABELS[st], "badge": stages.BADGES[st], "steps": [
                 (k, stages.LABELS[k], blurbs[k]) for k in stages.STAGES],
             "index": stages.STAGES.index(st) if st in stages.STAGES else -1,
             "next": stages.FORWARD.get(st), "back": stages.BACK.get(st), "back_problem": stages.back_problem(e),
             "locked": stages.setup_locked(e), "content": perms.can_see_event_content(e, g.user),
             "teams_open": stages.teams_open(e), "scoring_editable": stages.scoring_editable(e),
             "uncancel_to": _uncancel_to(e) if st == "cancelled" else None}
    return render_template(
        "event.html", paper_about=paper.ABOUT, e=e, club=club, route=route, latest=latest, docs=docs, choices=choices,
        organizers=organizers, role=perms.event_role(e, g.user), can_edit=can_edit,
        other_routes=other_routes, label=lambda k: doc_label(k, route["kind"]),
        pretty_date=sheet.pretty_date(e["event_date"] or ""), logo=event_logo(e, club),
        kind_label=route_kinds.label(route["kind"]), live=lv, stage=stage, n_teams=n_teams,
        units_label=units.SYSTEMS, unit=live.units_of(e), drive=__import__("drive_mode").context(e, can_edit),
        timing=__import__("tsd_live").context(e, route, can_edit),
        aud=audience_context(e), publishable=_publishable(e, route),
        run_on=run_on_context(e, route, club, can_edit), based_on=lineage(e),
        estimated=__import__("library")._estimated_label(route),
        route_edit=eventroute.can_edit_for_event(e, route), as_published=eventroute.uses_as_published(e, route),
        own_copy=eventroute.is_copy(route), source=eventroute.source_of(route),
        source_update=eventroute.source_update(route) if eventroute.is_copy(route) else None,
        results=_results_summary(e, route) if lv and st == "closed" else None,
        registration=__import__("registration").setup_summary(e))


def _uncancel_to(e):
    row = db.one("SELECT from_status FROM event_stage_log WHERE event_id = ? AND to_status = 'cancelled' "
                 "ORDER BY id DESC LIMIT 1", e["id"])
    return row["from_status"] if row and row["from_status"] in stages.STAGES[:3] else "draft"


def _results_summary(e, route):
    if route["kind"] == "hunt":
        import qa_views
        d = qa_views.scored(e)[2]
        return [dict(r, total_text=f"{r['total']} point{'s' if r['total'] != 1 else ''}", missing=r["right"])
                for r in d["ranked"][:10]]
    if route["kind"] == "poker":
        import poker_results
        return [{"rank": r["place_label"], "tied": False, "team": r["team"], "total_text": r["name"],
                 "missing": " ".join(__import__("poker_hands").short(c) for c in r["five"])}
                for r in poker_results.standings(e)["rows"][:10]]
    import tsd_live
    if route["kind"] == "tsd" and tsd_live.app_timed(e, "tsd"):
        import tsd_results
        return [{"rank": r["place"], "tied": False, "team": r["team"],
                 "total_text": f"{r['total']} point{'s' if r['total'] != 1 else ''}", "missing": r["zeros"]}
                for r in tsd_results.standings(e)["all"][:10]]
    if route["kind"] != "photo":
        return None
    import photo
    u = live.units_of(e)
    return [dict(r, total_text=units.fmt_distance(r["result"]["total"], u), missing=r["result"]["missing"])
            for r in photo.compute(e)["ranked"][:10]]


@bp.route("/events/<int:eid>/stage", methods=["POST"])
@auth.login_required
def change_stage(eid):
    """Move the event a stage on or back, cancel it, or take it out of cancelled."""
    e = editable_event(eid)
    st = stages.status(e)
    route = route_for_version(e["route_version_id"])
    is_live = live.event_is_live(e, route["kind"])
    action = request.form.get("action")
    back = redirect(url_for("events.event", eid=eid))
    if action == "forward" and stages.FORWARD.get(st):
        to = stages.FORWARD[st]
        if to == "active" and route["kind"] == "tsd" and is_live:
            import tsd_live
            blocks = tsd_live.active_blocks(e)
            if blocks:
                flash("The event can't go active yet. " + " ".join(blocks))
                return back
        if to == "active" and is_live:
            n_tests, n_marks = stages.test_summary(eid)
            if n_tests:
                keep = request.form.get("tests") == "keep"
                stages.clear_tests(eid, delete_teams=not keep)
                stages.sync_car_count(eid)
        stages.move(e, to, g.user["id"], live=is_live)
        flash({"open": "The event is open. Add teams; their phones see only the name and date until it's active.",
               "active": "The event is active. Every team now sees the course" + (" and photo spots" if route["kind"] == "photo" else "")
                         + "; details, course and print list are locked.",
               "closed": "The event is closed." + (" Teams can now see the final results." if is_live else "")}[to])
    elif action == "back" and stages.BACK.get(st):
        problem = stages.back_problem(e)
        if problem:
            flash(f"The event can't go back to {stages.LABELS[stages.BACK[st]].lower()}: {problem}")
            return back
        stages.move(e, stages.BACK[st], g.user["id"], live=is_live)
        flash(f"The event is back to {stages.LABELS[stages.BACK[st]].lower()}.")
    elif action == "cancel" and st in ("draft", "open", "active"):
        stages.move(e, "cancelled", g.user["id"])
        flash("The event is cancelled. Teams can't join or mark.")
    elif action == "uncancel" and st == "cancelled":
        to = _uncancel_to(e)
        stages.move(e, to, g.user["id"], live=is_live)
        flash(f"The event is {stages.LABELS[to].lower()} again.")
    else:
        abort(400)
    return back


@bp.route("/events/<int:eid>/copy", methods=["POST"])
@auth.login_required
def copy(eid):
    """A new draft from this event: same route version, details, rules and print list; no teams."""
    e = editable_event(eid)
    stamp = db.now()
    skip = {"id", "status", "live_status", "join_code", "created_by", "created_at", "updated_at", "title"}
    values = {k: e[k] for k in e.keys() if k not in skip}
    route = route_for_version(e["route_version_id"])
    if live.event_is_live(e, route["kind"]):
        values["car_count"] = 1
    values["based_on_event_id"] = eid
    values["allow_rerun"] = 0
    new = db.insert("events", **values, title=f"{e['title']} (copy)", status="draft", live_status="viewing",
                    created_by=g.user["id"], created_at=stamp, updated_at=stamp)
    db.insert("event_organizers", event_id=new, user_id=g.user["id"], role="organizer")
    for o in db.all("SELECT * FROM event_organizers WHERE event_id = ? AND user_id != ?", eid, g.user["id"]):
        db.insert("event_organizers", event_id=new, user_id=o["user_id"], role=o["role"])
    full = db.one("SELECT * FROM routes WHERE id = ?", route["id"])
    if eventroute.is_copy(full):            # the new event gets its own copy of this event's copy
        eventroute.make_copy(db.one("SELECT * FROM events WHERE id = ?", new), g.user, e["route_version_id"],
                             full["copied_from_id"], full["source_version_id"])
    for d in db.all("SELECT * FROM event_documents WHERE event_id = ?", eid):
        row = {k: d[k] for k in d.keys() if k != "event_id"}
        if live.event_is_live(e, route["kind"]) and row["kind"] in stages.PER_CAR:
            row["copies"] = 1
        db.insert("event_documents", event_id=new, **row)
    flash("A new draft of this event, to run it again: the same course, layer, rules and print list, and no teams. "
          "Set its date, then open it when you're ready.")
    return redirect(url_for("events.event", eid=new))


def event_logo(e, club):
    if e["logo_source"] == "own":
        return e["logo"]
    if e["logo_source"] == "club":
        return club["logo"]
    return ""


@bp.route("/events/<int:eid>/details", methods=["POST"])
@auth.login_required
def details(eid):
    e = editable_event(eid)
    if stages.setup_locked(e):
        flash("Event details are locked once the event is active.")
        return redirect(url_for("events.event", eid=eid))
    f = request.form
    route = route_for_version(e["route_version_id"])
    is_live = live.event_is_live(e, route["kind"])
    source = f.get("logo_source") if f.get("logo_source") in ("club", "own", "none") else e["logo_source"]
    logo = f["logo"] if sheet.logo_bytes(f.get("logo")) else e["logo"]
    if source == "own" and not logo:
        source = "none"
    values = dict(title=f.get("title", "").strip() or e["title"], subtitle=f.get("subtitle", "").strip(),
                  event_date=_clean_date(f.get("event_date")), start_time=_clean_time(f.get("start_time")),
                  checkin_time=_clean_checkin(f.get("checkin_time")) if "checkin_time" in f else e["checkin_time"],
                  time_resolution="decimal" if f.get("time_resolution") == "decimal" else "second",
                  logo_source=source, logo=logo, updated_at=db.now())
    if "units" in f:
        s = live.settings(e)
        s["units"] = units.system(f.get("units"))
        values["settings_json"] = json.dumps(s)
    db.update("events", "id = ?", [eid], **values)
    bump_public_after(route["id"], values["event_date"])
    note = ""
    if not is_live and "car_count" in f:          # a live event's number of cars follows its teams
        cars = max(f.get("car_count", type=int) or 1, 1)
        moved = stages.set_car_count(eid, e["car_count"], cars)
        if moved:
            note = f" Copies of {moved} print list item{'s' if moved != 1 else ''} changed to {cars}."
    flash("Event details saved." + note)
    return redirect(url_for("events.event", eid=eid) + "#details")


def run_on_context(e, route, club, can_edit):
    """The event details' "Runs on": paper or the teams' phones, for the types that choose."""
    paper_now = live.is_paper(e)
    # photo, Q&A and poker choose; a TSD rally or group drive on paper can come off it (a TSD rally then
    # chooses its timing); clue trails and course markers are always on phones
    switchable = route["kind"] in plans.PHONE_OPTIONAL or (paper_now and route["kind"] in plans.PAPER_EVENT_KINDS)
    if not switchable and not paper_now:
        return None
    n_teams = db.one("SELECT COUNT(*) n FROM teams WHERE event_id = ?", e["id"])["n"]
    why = None
    if stages.status(e) not in ("draft", "open"):
        why = "It can't change once the event is active."
    elif paper_now and plans.paper_only(club):
        why = plans.NEED_PREMIUM_LIVE
    elif not paper_now and n_teams:
        why = f"Teams have joined on their phones ({n_teams}). Remove them to run it on paper."
    return {"paper": paper_now, "why": why, "can_switch": can_edit and why is None and switchable,
            "phones_label": "The teams' phones" if live.is_live(route["kind"]) or route["kind"] == "tsd" else "Not on paper"}


@bp.route("/events/<int:eid>/run-on", methods=["POST"])
@auth.login_required
def run_on(eid):
    """Switch an event between the teams' phones and paper (photo, Q&A and poker), before it's active."""
    e = editable_event(eid)
    route = route_for_version(e["route_version_id"])
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    back = redirect(url_for("events.event", eid=eid) + "#details")
    ctx = run_on_context(e, route, club, True)
    to_paper = request.form.get("run_on") == "paper"
    if ctx is None or not ctx["can_switch"]:
        flash((ctx or {}).get("why") or "This event's type doesn't choose between phones and paper.")
        return back
    if to_paper == ctx["paper"]:
        return back
    if to_paper:
        db.update("events", "id = ?", [eid], paper=1, self_signup="off", updated_at=db.now())
        db.run(f"UPDATE event_documents SET include = 1 WHERE event_id = ? AND kind IN "
               f"({', '.join('?' * len(PAPER_FOR_TEAMS))})", eid, *PAPER_FOR_TEAMS)
        flash("The event runs on paper now: teams get the printed sheets, ticked in the print list. "
              "Set the number of cars in the details.")
    else:
        db.update("events", "id = ?", [eid], paper=0, updated_at=db.now())
        if live.is_live(route["kind"]):
            stages.set_car_count(eid, e["car_count"], 1)   # a live event's number of cars follows its teams
            flash("The event runs on the teams' phones now. Add teams, or turn on self sign-up, in Live settings.")
        else:
            flash("The event isn't limited to paper any more." + (" Choose its timing in Timing and scoring."
                                                                  if route["kind"] == "tsd" else ""))
    return back


@bp.route("/events/<int:eid>/route", methods=["POST"])
@auth.login_required
def change_route(eid):
    e = editable_event(eid)
    if stages.setup_locked(e):
        flash("The course is locked once the event is active.")
        return redirect(url_for("events.event", eid=eid))
    f = request.form
    if f.get("action") == "latest":
        route = route_for_version(e["route_version_id"])
        vid = route["current_version_id"]
        flash("The event now uses the latest version of the course.")
    else:
        route = db.one("SELECT * FROM routes WHERE id = ?", f.get("route_id", type=int))
        if route is None or not perms.can_view_route(route, g.user) or eventroute.is_copy(route):
            abort(404)
        vid = route["current_version_id"]
        new_kind, old_kind = route["kind"], route_for_version(e["route_version_id"])["kind"]
        if new_kind != old_kind:
            flash(f"Choose a course of the same type ({route_kinds.label(old_kind)}) as the event's current course, "
                  f"or use Change course type.")
            return redirect(url_for("events.event", eid=eid) + "#route")
        flash(f"The event now uses \"{route['name']}\".")
    old = route_for_version(e["route_version_id"])["id"]
    _switch_to(e, vid)
    if old != route["id"]:
        eventroute.drop(old)                # the event's own copy of the route it used before
    bump_public_after(route["id"], e["event_date"])
    return redirect(url_for("events.event", eid=eid) + "#route")


def _publishable(e, route):
    """The course to offer Make the course public for, once the event has run: the course the event used
    (or its copy's source), if it isn't public yet and the user manages it."""
    if e["status"] != "closed":
        return None
    r = db.one("SELECT * FROM routes WHERE id = ?", route["id"])
    course = db.one("SELECT * FROM routes WHERE id = ?", r["copied_from_id"]) if r["event_id"] else r
    if course is None or perms.is_public(course) or not perms.can_manage_route(course, g.user):
        return None
    return course


def audience_context(e):
    """The Who can see it section: the setting, the clubs it's shared with, and the clubs to choose from
    (the event's own club and the organizer's clubs)."""
    shared = audience.shared_clubs(e["id"])
    choices = {c["id"]: c for c in shared}
    own = db.one("SELECT * FROM clubs WHERE id = ? AND personal_user_id IS NULL", e["club_id"])
    if own:
        choices.setdefault(own["id"], own)
    if g.user:
        for c in db.all("SELECT c.* FROM clubs c JOIN club_members m ON m.club_id = c.id WHERE m.user_id = ? "
                        "AND m.status = 'active' AND c.personal_user_id IS NULL", g.user["id"]):
            choices.setdefault(c["id"], c)
    vis = e["visibility"] or "private"
    return {"vis": vis, "label": audience.VISIBILITIES.get(vis, vis), "shared": shared,
            "shared_ids": {c["id"] for c in shared},
            "choices": sorted(choices.values(), key=lambda c: c["name"].lower())}


@bp.route("/events/<int:eid>/audience", methods=["POST"])
@auth.login_required
def audience_settings(eid):
    """Private, shared with clubs, or public; which clubs; the announcement."""
    e = editable_event(eid)
    f = request.form
    vis = f.get("visibility") if f.get("visibility") in audience.VISIBILITIES else "private"
    allowed = {c["id"] for c in audience_context(e)["choices"]}
    picked = [int(c) for c in f.getlist("club") if c.isdigit() and int(c) in allowed]
    if vis == "clubs" and not picked:
        flash("Choose at least one club to share the event with. It's private for now.")
        vis = "private"
    db.update("events", "id = ?", [eid], visibility=vis, announcement=(f.get("announcement") or "").strip() or None,
              allow_rerun=1 if f.get("allow_rerun") and vis != "private" else 0, updated_at=db.now())
    db.run("DELETE FROM event_clubs WHERE event_id = ?", eid)
    for cid in (picked if vis == "clubs" else []):
        db.insert("event_clubs", event_id=eid, club_id=cid)
    flash({"private": "The event is private.", "public": "The event is public: anyone sees its announcement, and "
           "once it closes, its documents.", "clubs": "The event is shared with "
           + ", ".join(c["name"] for c in audience.shared_clubs(eid)) + "."}[vis])
    return redirect(url_for("events.event", eid=eid) + "#audience")


def public_event(e):
    """An event for someone in its audience (audience.py): the announcement, and once it closes the
    documents they may open, and the results link for the shared clubs' admins."""
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    route = route_for_version(e["route_version_id"])
    level = audience.level(e)
    docs = []
    if level in ("details", "secrets"):
        ensure_docs(e)
        kinds = audience.doc_kinds(e)
        for d in edocs(e["id"]):
            k = d["kind"]
            if not d["include"] or (kinds is not None and k not in kinds):
                continue
            if k == "general_instructions" and not d["document_id"]:
                continue
            if k == "info" and not (route["version_extra"] or "").strip():
                continue
            docs.append({"kind": k, "label": doc_label(k, route["kind"]),
                         "printable": k in SHEET_KINDS or (k == "cover" and not d["document_id"])})
    full = db.one("SELECT * FROM routes WHERE id = ?", route["id"])
    course = db.one("SELECT * FROM routes WHERE id = ?", full["copied_from_id"]) if full["event_id"] else full
    import registration
    rs = registration.settings(e["id"])
    reg_link = url_for("reg.public", slug=rs["slug"]) if rs and registration.page_visible(e, rs) else None
    return render_template("event_public.html", e=e, club=None if club["personal_user_id"] else club, route=route,
                           reg_link=reg_link,
                           level=level, docs=docs, kind_label=route_kinds.label(route["kind"]),
                           pretty_date=sheet.pretty_date(e["event_date"] or ""), logo=event_logo(e, club),
                           course=course if course is not None and perms.can_view_route(course, g.user) else None,
                           based_on=lineage(e), can_rerun=can_rerun(e),
                           results=audience.can_see_results(e) and live.is_live(route["kind"]))


@bp.route("/events/<int:eid>/publish-course", methods=["POST"])
@auth.login_required
def publish_course(eid):
    """Once an event has run, make the course it used public (its owner's step, phase 3)."""
    e = editable_event(eid)
    r = db.one("SELECT * FROM routes WHERE id = ?", route_for_version(e["route_version_id"])["id"])
    course = db.one("SELECT * FROM routes WHERE id = ?", r["copied_from_id"]) if r["event_id"] else r
    if e["status"] != "closed" or course is None or not perms.can_manage_route(course, g.user):
        abort(403)
    if not g.user["email_verified_at"]:
        flash("Confirm your email address before making a course public.")
    else:
        db.update("routes", "id = ?", [course["id"]], visibility="public", public_after=None, updated_at=db.now())
        flash(f"\"{course['name']}\" is public now: anyone can find it, and see that this event ran on it.")
    return redirect(url_for("events.event", eid=eid) + "#route")


@bp.route("/events/<int:eid>/route/own-copy", methods=["POST"])
@auth.login_required
def own_copy(eid):
    """Make the event its own copy of the route it uses as published, to change it for this event."""
    e = editable_event(eid)
    route = route_for_version(e["route_version_id"])
    if stages.setup_locked(e):
        flash("The course is locked once the event is active.")
    elif eventroute.uses_as_published(e, route):
        eventroute.make_copy(e, g.user)
        flash(f"This event now has its own copy of \"{route['name']}\". Changes you make from here are this "
              f"event's only; \"{route['name']}\" itself isn't changed.")
    return redirect(url_for("events.event", eid=eid) + "#route")


@bp.route("/events/<int:eid>/route/change-roads", methods=["POST"])
@auth.login_required
def change_roads(eid):
    """The event's own copy becomes a course of the organizer's own (a derived course), so its roads can
    change for the event: a different lunch stop, a detour."""
    e = editable_event(eid)
    route = route_for_version(e["route_version_id"])
    if stages.setup_locked(e) or not eventroute.is_copy(db.one("SELECT * FROM routes WHERE id = ?", route["id"])):
        flash("Only an event's own copy, before the event is active, changes its roads this way.")
        return redirect(url_for("events.event", eid=eid) + "#route")
    new = eventroute.derive(e, g.user)
    name = db.one("SELECT name FROM routes WHERE id = ?", new)["name"]
    flash(f"The event now uses \"{name}\", a course of your own based on the one it was made from. It's private, "
          "so change its roads freely. Make it public later and it shows as a variation of the original.")
    return redirect(url_for("library.edit_route", rid=new))


@bp.route("/events/<int:eid>/route/source-update", methods=["POST"])
@auth.login_required
def take_source_update(eid):
    """Bring the source's newer version into the event's own copy, keeping the event's stop positions."""
    e = editable_event(eid)
    route = db.one("SELECT * FROM routes WHERE id = ?", route_for_version(e["route_version_id"])["id"])
    if stages.setup_locked(e):
        flash("The course is locked once the event is active.")
    elif route["event_id"] == e["id"] and eventroute.source_update(route) is not None:
        newer = eventroute.source_update(route)
        vid = eventroute.take_source_update(route, g.user)
        _switch_to(e, vid)
        flash(f"The event's copy now has version {newer['number']} of \"{eventroute.source_of(route)['name']}\", "
              "with this event's stop positions kept.")
    return redirect(url_for("events.event", eid=eid) + "#route")


def _switch_to(e, vid, fresh=False):
    """Point the event at route version vid. Pre-run teams' marks and answers were made on the old
    route, so they're cleared; so are grading decisions and corrected pins for keys that now name a
    different stop, or all of them when the route type changed (fresh)."""
    eid = e["id"]
    db.update("events", "id = ?", [eid], route_version_id=vid, updated_at=db.now())
    if vid == e["route_version_id"]:
        return
    stages.clear_results([t["id"] for t in db.all("SELECT id FROM teams WHERE event_id = ? AND prerun = 1", eid)])
    s = live.settings(e)
    if (s.get("tsd") or {}).get("thrown_out"):          # TSD checkpoints thrown out: by line, which may now be another
        s["tsd"] = {k: v for k, v in s["tsd"].items() if k != "thrown_out"}
        db.update("events", "id = ?", [eid], settings_json=json.dumps(s))
    if fresh:
        db.run("DELETE FROM qa_rulings WHERE event_id = ?", eid)
        db.run("DELETE FROM event_stop_overrides WHERE event_id = ?", eid)
        return
    for key in stopstore.changed_keys(e["route_version_id"], vid):
        db.run("DELETE FROM qa_rulings WHERE event_id = ? AND question_key = ?", eid, key)
        db.run("DELETE FROM event_stop_overrides WHERE event_id = ? AND stop_key = ?", eid, key)


def type_change_blocks(e, route, kind):
    """(why the event can't change to route type kind at all, why the route itself can't be changed
    in place); None where it can."""
    if stages.setup_locked(e):
        return "The course is locked once the event is active.", None
    if live.is_paper(e) and kind not in plans.PAPER_EVENT_KINDS:
        return (f"This event runs on paper, and a {route_kinds.in_sentence(kind)} runs on the teams' phones."), None
    n_teams = db.one("SELECT COUNT(*) n FROM teams WHERE event_id = ?", e["id"])["n"]
    if n_teams and not live.is_live(kind):
        return (f"The event has {n_teams} team{'s' if n_teams != 1 else ''}, and a "
                f"{route_kinds.in_sentence(kind)} doesn't run from phones. Remove the teams first."), None
    if not eventroute.can_edit_for_event(e, route):
        return None, ("The event uses this course as it was published, so its type isn't changed here; "
                      "you can make a copy.")
    if not perms.can_manage_route(route, g.user):
        return None, "Only the course's owner or managers can change its type; you can make a copy."
    others = db.one("SELECT COUNT(DISTINCT e.id) n FROM events e JOIN route_versions v ON v.id = e.route_version_id "
                    "WHERE v.route_id = ? AND e.id != ?", route["id"], e["id"])["n"]
    if others:
        return None, (f"{others} other event{'s use' if others != 1 else ' uses'} this course and would change "
                      f"type too; make a copy for this event instead.")
    return None, None


@bp.route("/events/<int:eid>/route-type", methods=["GET", "POST"])
@auth.login_required
def route_type(eid):
    """Change the event's route to another type: change the route itself (a new version, converted
    as Copy as… does) or copy it as the new type, and switch the event to the result. Before the
    event is active only."""
    import bulk
    import library
    e = editable_event(eid)
    route = route_for_version(e["route_version_id"])
    choices = {k: l for k, l in routeinfo.KIND_LABELS.items() if k != route["kind"]}
    kind = request.values.get("kind")
    if kind not in choices:
        kind = next(iter(choices))
    blocked, no_change = type_change_blocks(e, route, kind)
    full = db.one("SELECT * FROM routes WHERE id = ?", route["id"])
    v = library.version_of(full)
    label = route_kinds.in_sentence(kind)
    copy_name = f"{route['name']} ({label})"
    if request.method == "POST":
        if blocked:
            flash(blocked)
            return redirect(url_for("events.event", eid=eid) + "#route")
        if request.form.get("action") == "change":
            if no_change:
                flash(no_change)
                return redirect(url_for("events.route_type", eid=eid, kind=kind))
            n_bad = bulk.change_kind(full, kind)
            vid = db.one("SELECT current_version_id v FROM routes WHERE id = ?", route["id"])["v"]
            msg = f"\"{route['name']}\" is now a {label}, and the event uses its new version."
            if n_bad:
                msg += f" {n_bad} line{'s' if n_bad != 1 else ''} need{'s' if n_bad == 1 else ''} checking in the course editor."
        else:
            body = library.converted(full, v, kind)[0]
            new = library.save_copy(full, v, kind, copy_name, body,
                                    f"Copied from {route['name']} v{v['number']} as a {label} for {e['title']}")
            vid = db.one("SELECT current_version_id v FROM routes WHERE id = ?", new)["v"]
            msg = (f"Copied to your courses as \"{copy_name}\", and the event uses the copy. "
                   f"\"{route['name']}\" isn't changed.")
        _switch_to(e, vid, fresh=True)
        bump_public_after(route["id"], e["event_date"])
        flash(msg)
        return redirect(url_for("events.event", eid=eid) + "#route")
    body, changes, problems = library.converted(full, v, kind)
    return render_template("event_route_type.html", e=e, route=route, v=v, kind=kind, label=label, choices=choices,
                           from_label=route_kinds.in_sentence(route["kind"]), blocked=blocked, no_change=no_change,
                           copy_name=copy_name, body=body, changes=changes, problems=problems,
                           older=e["route_version_id"] != full["current_version_id"])


def save_print_list(e):
    f = request.form
    for d in edocs(e["id"]):
        k = d["kind"]
        vals = {"include": 1 if f.get(f"include_{k}") else 0,
                "copies": min(max(f.get(f"copies_{k}", type=int) or 1, 1), 500)}
        if k == "cover":
            vals.update(cover_text=f.get("cover_text", d["cover_text"]),
                        supplemental_text=f.get("supplemental_text", d["supplemental_text"]))
        if k == "general_instructions" and "gi_doc" in f:
            choice = f.get("gi_doc", type=int)
            ok = choice and db.one("SELECT 1 FROM documents WHERE id = ? AND kind = 'general_instructions' AND "
                                   "((club_id = ? AND archived = 0) OR id = ?)", choice, e["club_id"], d["document_id"] or 0)
            vals["document_id"] = choice if ok else None
            if not ok:
                vals["include"] = 0
        db.update("event_documents", "event_id = ? AND kind = ?", [e["id"], k], **vals)
    if "master_car" in f:
        db.update("events", "id = ?", [e["id"]], master_car=max(f.get("master_car", type=int) or 0, 0))


@bp.route("/events/<int:eid>/print-list", methods=["POST"])
@auth.login_required
def print_list(eid):
    e = editable_event(eid)
    ensure_docs(e)
    if stages.setup_locked(e):
        if request.form.get("action") == "packet":
            return packet_response(get_event(eid))
        flash("The print list is locked once the event is active. You can still print and download it.")
        return redirect(url_for("events.event", eid=eid) + "#print")
    save_print_list(e)
    if request.form.get("action") == "packet":
        return packet_response(get_event(eid))
    flash("Print list saved.")
    return redirect(url_for("events.event", eid=eid) + "#print")


@bp.route("/events/<int:eid>/upload", methods=["POST"])
@auth.login_required
def upload(eid):
    e = editable_event(eid)
    if stages.setup_locked(e):
        flash("The print list is locked once the event is active.")
        return redirect(url_for("events.event", eid=eid) + "#print")
    target = request.form.get("target")
    if target not in ("cover", "general_instructions"):
        abort(400)
    if request.form.get("action") == "remove":     # cover page: back to the one written here
        db.update("event_documents", "event_id = ? AND kind = ?", [eid, target], document_id=None)
        flash("The attached PDF is removed; the cover page written here is used.")
        return redirect(url_for("events.event", eid=eid) + "#print")
    data, pages = clubs.read_pdf(request.files.get("file"))
    if data is None:
        flash(pages)
        return redirect(url_for("events.event", eid=eid) + "#print")
    name = request.files["file"].filename.rsplit(".", 1)[0] or DOC_LABELS[target]
    did = db.insert("documents", club_id=None, kind="cover" if target == "cover" else "general_instructions", name=name,
                    file=data, pages=pages, uploaded_by=g.user["id"], uploaded_at=db.now())
    db.update("event_documents", "event_id = ? AND kind = ?", [eid, target], document_id=did, include=1)
    flash(f"Attached \"{name}\" to this event.")
    return redirect(url_for("events.event", eid=eid) + "#print")


@bp.route("/events/<int:eid>/organizers", methods=["POST"])
@auth.login_required
def organizers(eid):
    e = editable_event(eid)
    f = request.form
    if f.get("remove"):
        db.run("DELETE FROM event_organizers WHERE event_id = ? AND user_id = ?", eid, f.get("remove", type=int))
        flash("Removed from the event.")
    else:
        user = db.one("SELECT * FROM users WHERE email = ?", f.get("email", "").strip())
        role = "helper" if f.get("role") == "helper" else "organizer"
        if user is None:
            flash("No account has that email address. Ask them to create one first.")
        else:
            db.run("INSERT OR REPLACE INTO event_organizers (event_id, user_id, role) VALUES (?, ?, ?)",
                   eid, user["id"], role)
            flash(f"{user['name']} is now {'a helper' if role == 'helper' else 'an organizer'} for this event.")
    return redirect(url_for("events.event", eid=eid))


@bp.route("/events/<int:eid>/delete", methods=["POST"])
@auth.login_required
def delete(eid):
    e = editable_event(eid)
    import waivers
    if waivers.has_signatures(eid):
        flash("This event has signed releases, so it can't be deleted: cancel it instead. The club keeps the releases.")
        return redirect(url_for("events.event", eid=eid))
    import payments
    if payments.has_payments(eid):
        flash("This event has payments, so it can't be deleted: cancel it instead.")
        return redirect(url_for("events.event", eid=eid))
    db.run("DELETE FROM documents WHERE club_id IS NULL AND id IN (SELECT document_id FROM event_documents "
           "WHERE event_id = ?) AND id NOT IN (SELECT document_id FROM event_documents WHERE event_id != ? "
           "AND document_id IS NOT NULL)", eid, eid)
    route_id = route_for_version(e["route_version_id"])["id"]
    db.run("DELETE FROM events WHERE id = ?", eid)
    eventroute.drop(route_id)
    flash(f"Deleted the event \"{e['title']}\".")
    return redirect(url_for("events.dashboard"))


# ---------------------------------------------------------------- printing

def sheet_fields(e, route, mode):
    """Form fields for one of the event's sheets. The print page writes these back into itself
    (for its PDF button), and sheets never show stops, so the [STOPS] section is left out for
    everyone, organizers included."""
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    return {"data": routeinfo.body(routeinfo.for_viewer(route["version_text"], False)), "kind": route["kind"], "mode": mode,
            "title": e["title"], "subtitle": e["subtitle"], "event_date": e["event_date"] or "",
            "start_time": e["start_time"], "car": str(e["master_car"]), "resolution": e["time_resolution"],
            "logo": event_logo(e, club), "extra_info": route["version_extra"],
            # a draft event's sheets carry a QR code to the stop editor (for whoever may edit the route)
            **({"editor_qr": str(route["id"])} if e["status"] == "draft" else {})}


def cover_model(e, d):
    """The cover page as a sheet model (title area plus text boxes), drawn by output.html and
    pdf_output.py like any other sheet."""
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    blocks = []
    body = drive.text_items(d["cover_text"].replace("\r\n", "\n").split("\n"))
    if body:
        blocks.append({"type": "text", "title": "", "paras": body})
    supp = drive.text_items(d["supplemental_text"].replace("\r\n", "\n").split("\n"))
    if supp:
        blocks.append({"type": "text", "title": "Supplemental instructions", "paras": supp})
    date_text = sheet.pretty_date(e["event_date"] or "")
    return {"kind": "cover", "mode": "participant", "label": club["name"], "title": e["title"],
            "subtitle": e["subtitle"], "date_text": date_text, "notes": [], "errors": [], "blocks": blocks,
            "footer_left": f"{e['title']} - Cover page", "footer_right": date_text, "logo": event_logo(e, club)}


def paper_model(e, route, kind):
    """One of the paper sheets (paper.py) for the event: its route version, title, date and logo.
    Names stay off the photo sheet."""
    club = db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])
    version = {"id": route["version_id"], "text": route["version_text"]}
    f = {"title": e["title"], "subtitle": e["subtitle"] or "", "event_date": e["event_date"] or "",
         "logo": event_logo(e, club) or ""}
    return paper.model(route, version, kind, f, routeinfo.body(route["version_text"]))


def doc_pdf(e, route, d):
    """PDF bytes of one print list item, or None if it has nothing to print."""
    import pdf_output
    k = d["kind"]
    if k in paper.ALL:
        return paper.build_pdf(paper_model(e, route, k))
    if k in ("cover", "general_instructions") and d["document_id"]:
        return db.one("SELECT file FROM documents WHERE id = ?", d["document_id"])["file"]
    if k == "general_instructions":
        return None
    if k == "info" and not (route["version_extra"] or "").strip():
        return None
    if k == "cover":
        return pdf_output.build_pdf(cover_model(e, d))
    return pdf_output.build_pdf(sheet.build_sheet(sheet_fields(e, route, k)))


def _doc_row(eid, kind):
    d = db.one("SELECT * FROM event_documents WHERE event_id = ? AND kind = ?", eid, kind)
    if d is None:
        abort(404)
    return d


@bp.route("/events/<int:eid>/doc/<kind>.pdf")
def doc_file(eid, kind):
    e, kinds, resp = doc_event(eid, kind)
    if resp:
        return resp
    d = _doc_row(eid, kind)
    try:
        data = doc_pdf(e, route_for_version(e["route_version_id"]), d)
    except ImportError:
        return Response("PDF output needs the reportlab package: pip install reportlab", status=501, mimetype="text/plain")
    if data is None:
        flash("This course has no additional information to print." if kind == "info"
              else "Choose or upload general instructions for this event first.")
        return redirect(url_for("share.shared_event", eid=eid) if kinds else url_for("events.event", eid=eid) + "#print")
    name = routeinfo.file_name(f"{e['title']} {DOC_LABELS[kind]}")
    return Response(data, mimetype="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})


@bp.route("/events/<int:eid>/doc/<kind>/print")
def doc_print(eid, kind):
    """The printable page (browser print) of a route sheet or the cover page written here."""
    from app import render_output
    e, _kinds, resp = doc_event(eid, kind)
    if resp:
        return resp
    d = _doc_row(eid, kind)
    route = route_for_version(e["route_version_id"])
    if kind in SHEET_KINDS:
        return render_output(sheet_fields(e, route, kind))
    if kind == "cover" and not d["document_id"]:
        return render_output({}, model=cover_model(e, d))
    if kind in paper.ALL:
        return render_template("paper_output.html", m=paper_model(e, route, kind), how=paper.HOW, points=paper.POINTS,
                               autoprint=False, fields={}, pdf_url=url_for("events.doc_file", eid=eid, kind=kind))
    return redirect(url_for("events.doc_file", eid=eid, kind=kind))


@bp.route("/events/<int:eid>/packet.pdf")
def packet(eid):
    """The saved print list as one PDF (helpers, and share links, can print it too)."""
    e, kinds, resp = doc_event(eid)
    return resp or packet_response(e, kinds)


def packet_response(e, kinds=None):
    """Every included print list item, in order, each repeated for its number of copies, as one PDF.
    With kinds (a share link), only those items, one copy each."""
    ensure_docs(e)
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        return Response("Printing several documents as one PDF needs the pypdf package: pip install pypdf. "
                        "Each document can still be downloaded on its own.", status=501, mimetype="text/plain")
    try:
        import pdf_output  # noqa: F401  (needed by doc_pdf)
    except ImportError:
        return Response("PDF output needs the reportlab package: pip install reportlab", status=501, mimetype="text/plain")
    route = route_for_version(e["route_version_id"])
    writer, missing = PdfWriter(), []
    for d in edocs(e["id"]):
        if not d["include"] or (kinds is not None and d["kind"] not in kinds):
            continue
        data = doc_pdf(e, route, d)
        if data is None:
            missing.append(DOC_LABELS[d["kind"]])
            continue
        pages = PdfReader(io.BytesIO(data)).pages
        for _ in range(1 if kinds is not None else d["copies"]):
            for p in pages:
                writer.add_page(p)
    if not writer.pages:
        flash("Nothing to print: tick at least one document" +
              (f" (and choose a file for: {', '.join(missing)})" if missing else "") + ".")
        if kinds is not None:
            return redirect(url_for("share.shared_event", eid=e["id"]))
        return redirect(url_for("events.event", eid=e["id"]) + "#print")
    buf = io.BytesIO()
    writer.write(buf)
    name = routeinfo.file_name(f"{e['title']} print packet")
    return Response(buf.getvalue(), mimetype="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})


# ---------------------------------------------------------------- Run this course (phase 4)

def _run_course_page(route, form, error=None, status=200):
    org_clubs = event_owner_choices(g.user)
    layer = eventroute.has_layer(route)
    kinds_ok = [k for k in plans.kinds_for(g.user) if route_kinds.get(k).enabled]
    return render_template(
        "run_course.html", route=route, f=form, error=error, has_layer=layer, org_clubs=org_clubs,
        paper_clubs=[v for v, _ in org_clubs if owner_paper_only(g.user, v)],
        kinds=[(k, route_kinds.label(k), live.is_live(k), k in plans.PHONE_OPTIONAL) for k in kinds_ok],
        live_only=plans.PREMIUM_KINDS, kind_sentence=route_kinds.in_sentence(route["kind"])), status


@bp.route("/routes/<int:rid>/run", methods=["GET", "POST"])
@auth.login_required
def run_course(rid):
    """Run this course: a new event on it, As published (with its own speeds, checkpoints or stops) or
    with Just the roads, as a type of the member's choosing (the event's own copy, empty layer)."""
    route = db.one("SELECT * FROM routes WHERE id = ?", rid)
    if route is None or not perms.can_view_route(route, g.user) or eventroute.is_copy(route):
        abort(404)
    if request.method == "GET":
        return _run_course_page(route, {"start": "published" if eventroute.has_layer(route) else "roads",
                                        "kind": route["kind"]})
    f = request.form
    if f.get("club_id") not in dict(event_owner_choices(g.user)):
        return _run_course_page(route, f, "Choose who the event is for.", 403)
    published = f.get("start") == "published" and eventroute.has_layer(route)
    kind = route["kind"] if published else f.get("kind")
    if not published and (kind not in plans.kinds_for(g.user) or not route_kinds.get(kind).enabled):
        return _run_course_page(route, f, "Choose the event's type.", 400)
    paper_flag, why = paper_choice(kind, owner_paper_only(g.user, f.get("club_id")), f.get("run_on"))
    if why:
        return _run_course_page(route, f, why, 403)
    eid = create_event(f, route, kind, paper_flag)
    if not published and (kind != route["kind"] or eventroute.has_layer(route)):
        eventroute.make_bare_copy(db.one("SELECT * FROM events WHERE id = ?", eid), g.user, kind)
        flash(f"Event created, with the roads of {route['name']} as a {route_kinds.in_sentence(kind)}. "
              "Lay out the event on them from its Course section, then fill in the details and the print list.")
    else:
        flash("Event created. Fill in the details and the print list.")
    return redirect(url_for("events.event", eid=eid))


# ---------------------------------------------------------------- Run this event again (phase 4)

def can_rerun(e, user=None):
    """May this person start a new event from this one? Its organizers (Copy, keeping everything), and once
    it has closed, anyone who can see it when its organizer allows it (allow_rerun)."""
    user = g.get("user") if user is None else user
    if user is None:
        return False
    if perms.can_edit_event(e, user):
        return True
    return bool(e["allow_rerun"]) and e["status"] == "closed" and audience.level(e, user) in ("details", "secrets")


def lineage(e):
    """{title, when, url} for "Based on Foothills Photo Rally, Oct 2025", or None. url only for someone who
    may open the earlier event."""
    if not e["based_on_event_id"]:
        return None
    old = db.one("SELECT * FROM events WHERE id = ?", e["based_on_event_id"])
    if old is None:
        return None
    when = ""
    if old["event_date"]:
        import datetime
        try:
            when = datetime.date.fromisoformat(old["event_date"]).strftime("%b %Y")
        except ValueError:
            when = ""
    seen = perms.can_view_event(old, g.user) or audience.level(old) is not None
    return {"title": old["title"], "when": when, "url": url_for("events.event", eid=old["id"]) if seen else None}


RERUN_SETTINGS_DROP = ("thrown_out",)          # a TSD event's thrown-out checkpoints were that running's


def _rerun_page(e, route, form, error=None, status=200):
    org_clubs = event_owner_choices(g.user)
    return render_template("rerun_event.html", e=e, route=route, f=form, error=error, org_clubs=org_clubs,
                           paper_clubs=[v for v, _ in org_clubs if owner_paper_only(g.user, v)],
                           kind_label=route_kinds.label(route["kind"]), live=live.is_live(route["kind"]),
                           choose=route["kind"] in plans.PHONE_OPTIONAL,
                           live_only=route["kind"] in plans.PREMIUM_KINDS,
                           club=db.one("SELECT * FROM clubs WHERE id = ?", e["club_id"])), status


@bp.route("/events/<int:eid>/rerun", methods=["GET", "POST"])
@auth.login_required
def rerun(eid):
    """Run this event again, for someone who isn't its organizer: a new event of their own with its course,
    layer, secrets and settings, and none of its running details (date, times, cover page, general
    instructions, logo, organizers), teams or results."""
    e = db.one("SELECT * FROM events WHERE id = ?", eid)
    if e is None or not can_rerun(e):
        abort(404)
    if perms.can_edit_event(e, g.user):
        return redirect(url_for("events.event", eid=eid))      # organizers copy it from the event page
    route = route_for_version(e["route_version_id"])
    if request.method == "GET":
        n_teams = db.one("SELECT COUNT(*) n FROM teams WHERE event_id = ?", eid)["n"]
        cars = (n_teams or 20) if live.event_is_live(e, route["kind"]) else e["car_count"]   # a live event's: its teams
        return _rerun_page(e, route, {"title": e["title"], "car_count": cars,
                                      "run_on": "paper" if live.is_paper(e) else "phones"})
    f = request.form
    if f.get("club_id") not in dict(event_owner_choices(g.user)):
        return _rerun_page(e, route, f, "Choose who the event is for.", 403)
    paper_flag, why = paper_choice(route["kind"], owner_paper_only(g.user, f.get("club_id")), f.get("run_on"))
    if why:
        return _rerun_page(e, route, f, why, 403)
    s = live.settings(e)
    if isinstance(s.get("tsd"), dict):
        s["tsd"] = {k: v for k, v in s["tsd"].items() if k not in RERUN_SETTINGS_DROP}
    new = create_event(f, route, route["kind"], paper_flag, version_id=e["route_version_id"],
                       values={"settings_json": json.dumps(s), "time_resolution": e["time_resolution"],
                               "based_on_event_id": eid})
    full = db.one("SELECT * FROM routes WHERE id = ?", route["id"])
    if eventroute.is_copy(full):
        src, src_v = full["copied_from_id"], full["source_version_id"]
    else:
        src, src_v = full["id"], e["route_version_id"]
    eventroute.make_copy(db.one("SELECT * FROM events WHERE id = ?", new), g.user, e["route_version_id"], src, src_v)
    old = {d["kind"]: d for d in db.all("SELECT * FROM event_documents WHERE event_id = ?", eid)}
    for d in db.all("SELECT * FROM event_documents WHERE event_id = ?", new):
        if d["kind"] in old and d["kind"] not in ("cover", "general_instructions"):
            db.run("UPDATE event_documents SET include = ? WHERE event_id = ? AND kind = ?",
                   old[d["kind"]]["include"], new, d["kind"])
    flash(f"Your own event from {e['title']}: its course, {route_kinds.in_sentence(route['kind'])} and settings, "
          "in a copy of your own. Set its date and details, then open it when you're ready.")
    return redirect(url_for("events.event", eid=new))
