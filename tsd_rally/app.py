"""CarRallys: the Flask app.

Pages:
  /                 the route library (search)            library.py
  /routes/...       route pages, the route editor          library.py
  /dashboard, /events/...   your routes and events         events.py
  /clubs/...        clubs, members, general instructions   clubs.py
  /login, /signup   accounts                               auth.py
  /editor           the editor without an account (the original page)
  /generate, /pdf, /export   sheets from posted route text (no account needed)
  /join, /signup/...  phones joining a live event's team (no account)   live.py
  /team/...         the team's run page: route, stops, marks, offline use    run.py

Settings come from environment variables:
  SECRET_KEY            signs sessions and email links (else one is made and kept in instance/)
  RALLY_DATABASE        path of the SQLite database (default instance/rally.sqlite3)
  RALLY_MAIL_SERVER, RALLY_MAIL_PORT (587), RALLY_MAIL_USERNAME, RALLY_MAIL_PASSWORD,
  RALLY_MAIL_FROM, RALLY_MAIL_TLS (1)   SMTP for confirmation, password reset and share emails
  RALLY_MAIL_SHARE_REPLY_TO (0)  1: share emails get Reply-To the sharer (some relays call it spam)
  RALLY_ADMIN_EMAIL     the master account (always a site admin; only it makes site admins)
  RALLY_ADMIN_PASSWORD  its password, used only to create it if it doesn't exist yet
  RALLY_ADMIN_NAME      its display name when it is created (default "Site admin")
  RALLY_PUBLIC_URL      the https address printed in QR codes, e.g. https://example.com/rally
  RALLY_TIMEZONE        the clubs' time zone, for registration dates (default America/Los_Angeles)
                        (blank: the address each request came in on)
  RALLY_TRUST_PROXY (0) 1 only if exactly one proxy in front of the app sets X-Forwarded-For
                        (the sign-in throttle counts failures per address)
  RALLY_PHOTOS          folder for photo rally photos (default instance/photos)
  RALLY_PROOF           folder for Q&A proof photos (default instance/proof); deleted after events
  RALLY_ROUTE_PHOTOS    folder for routes' photos (default instance/route-photos)
  RALLY_ROAD_MAP        the road map for Mileages from the map (default instance/maps/norcal.sqlite;
                        build it with `flask --app app road-map`, see mapmiles/build.py)
  STRIPE_SECRET_KEY, STRIPE_PUBLISHABLE_KEY, STRIPE_WEBHOOK_SECRET, STRIPE_THIN_WEBHOOK_SECRET
                        online payment for event registration (sandbox keys only for now; payments.py)
  RALLY_FEE_PERCENT (12) CarRallys' fee on money taken online
  RALLY_PREVIEW_TYPES   live route types to offer before they're finished, for a test site,
                        e.g. "photo" (comma separated; see kinds.py)
"""
import os
import re
import secrets
from datetime import date, timedelta

from flask import (Flask, flash, Response, abort, g, jsonify, redirect, render_template, request, send_from_directory,
                   url_for)
from markupsafe import Markup, escape

import activity
import auth
import db
import export
import kinds
import sheet
import tsd
from examples import CHECKPOINT, EXAMPLES

HERE = os.path.dirname(os.path.abspath(__file__))
# Use ./templates if present, otherwise look next to app.py (flat download)
TPL = os.path.join(HERE, "templates")


def _secret_key(instance):
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    os.makedirs(instance, exist_ok=True)
    keyfile = os.path.join(instance, "secret_key")
    if not os.path.exists(keyfile):
        with open(keyfile, "w") as fh:
            fh.write(secrets.token_hex(32))
        os.chmod(keyfile, 0o600)
    with open(keyfile) as fh:
        return fh.read().strip()


def routeinfo_labels():
    import routeinfo
    return routeinfo.KIND_LABELS


def _back_to_event(rid):
    """For templates: the event to go back to from this route's pages, or None (returnto.py)."""
    import returnto
    return returnto.event_for(rid)


def _stop_editor_of(kind):
    """For templates: a route type's stop editor ({endpoint, noun, title}) or None."""
    import stop_editor
    return stop_editor.editor_of(kind)


def create_app(config=None):
    app = Flask(__name__, template_folder=TPL if os.path.isdir(TPL) else HERE,
                instance_path=os.path.join(HERE, "instance"))
    env = os.environ.get
    app.config.update(
        MAX_FORM_MEMORY_SIZE=2_000_000,         # the logo travels as a form field (newer Werkzeug: 500 KB)
        MAX_CONTENT_LENGTH=12 * 1024 * 1024,    # uploaded PDFs (general instructions, cover pages)
        DATABASE=env("RALLY_DATABASE") or os.path.join(app.instance_path, "rally.sqlite3"),
        MAIL_SERVER=env("RALLY_MAIL_SERVER", ""), MAIL_PORT=int(env("RALLY_MAIL_PORT", "587")),
        MAIL_USERNAME=env("RALLY_MAIL_USERNAME", ""), MAIL_PASSWORD=env("RALLY_MAIL_PASSWORD", ""),
        MAIL_FROM=env("RALLY_MAIL_FROM", "CarRallys <noreply@localhost>"),
        MAIL_TLS=env("RALLY_MAIL_TLS", "1") == "1",
        MAIL_SHARE_REPLY_TO=env("RALLY_MAIL_SHARE_REPLY_TO", "0") == "1",
        ADMIN_EMAIL=env("RALLY_ADMIN_EMAIL", ""), ADMIN_PASSWORD=env("RALLY_ADMIN_PASSWORD", ""),
        ADMIN_NAME=env("RALLY_ADMIN_NAME", ""),
        PUBLIC_URL=env("RALLY_PUBLIC_URL", ""), TIMEZONE=env("RALLY_TIMEZONE", "America/Los_Angeles"), TRUST_PROXY=env("RALLY_TRUST_PROXY", "0") == "1",
        PREVIEW_TYPES=env("RALLY_PREVIEW_TYPES", ""), PHOTO_DIR=env("RALLY_PHOTOS", ""), PROOF_DIR=env("RALLY_PROOF", ""),
        ROUTE_PHOTO_DIR=env("RALLY_ROUTE_PHOTOS", ""), ROAD_MAP=env("RALLY_ROAD_MAP", ""),
        STRIPE_SECRET_KEY=env("STRIPE_SECRET_KEY", ""), STRIPE_PUBLISHABLE_KEY=env("STRIPE_PUBLISHABLE_KEY", ""),
        STRIPE_WEBHOOK_SECRET=env("STRIPE_WEBHOOK_SECRET", ""), STRIPE_THIN_WEBHOOK_SECRET=env("STRIPE_THIN_WEBHOOK_SECRET", ""),
        FEE_PERCENT=env("RALLY_FEE_PERCENT", "12"),
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if config:
        app.config.update(config)
    app.secret_key = app.config.get("SECRET_KEY") or _secret_key(app.instance_path)
    preview = app.config["PREVIEW_TYPES"]
    kinds.set_preview([p.strip() for p in preview.split(",")] if isinstance(preview, str) else preview)
    import routeinfo
    routeinfo.KIND_LABELS.clear()                 # the same dict everywhere: refresh it in place
    routeinfo.KIND_LABELS.update(kinds.enabled_labels())
    if app.config["TRUST_PROXY"]:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    db.init(app)
    auth.bootstrap_master(app)

    app.jinja_env.filters["rich"] = rich
    app.jinja_env.filters["formatted"] = formatted
    app.jinja_env.filters["plain_text"] = plain_text
    import measuring
    import stop_editor as _se
    app.jinja_env.globals.update(near_picker=_se.near_picker)
    import styleurl
    app.jinja_env.globals.update(css_url=styleurl.css_url)
    app.jinja_env.globals.update(measure_kinds=measuring.KINDS, measure_collects={
        "drive": ", and where each one is", "tsd": ", and where the checkpoints and out points are",
        "photo": ", and where the photo spots are", "poker": ", and where the card stops are",
        "hunt": ", and where the questions are", "markers": ", and where the markers are, with the direction of travel"})
    app.jinja_env.globals.update(route_types=lambda: dict(sorted(routeinfo_labels().items(), key=lambda kv: kv[0] != "drive")),
                                 csrf_token=auth.csrf_token, today=lambda: date.today().isoformat(),
                                 is_master=auth.is_master, stop_editor=_stop_editor_of,
                                 back_to_event=_back_to_event)
    app.before_request(auth.load_user)
    import returnto
    app.before_request(returnto.before_request)     # Back to the event, from its route's pages
    app.before_request(auth.check_csrf)

    import admin
    import bulk
    import share
    import clubs
    import events
    import library
    import live
    import board
    import qa_views
    import qa
    import photo
    import poker
    import markers
    import trail
    import area
    import drive_positions
    import drive_mode
    app.before_request(qa.purge_now_and_then)                 # proof photos past their keep time
    import run
    import stop_editor
    import routephoto
    app.register_blueprint(routephoto.bp)
    app.jinja_env.globals.update(route_photo=routephoto.url)
    import regions as _regions
    app.jinja_env.globals.update(region_tree=_regions.picker_data, club_region=_regions.club_text)
    import paper as _paper
    app.jinja_env.globals.update(paper_info=lambda: _paper.ABOUT)
    app.register_blueprint(auth.bp)
    app.register_blueprint(library.bp)
    app.register_blueprint(events.bp)
    app.register_blueprint(live.bp)
    app.register_blueprint(run.bp)
    app.register_blueprint(photo.bp)
    app.register_blueprint(poker.bp)
    app.register_blueprint(markers.bp)
    app.register_blueprint(trail.bp)
    app.register_blueprint(area.bp)
    app.register_blueprint(drive_positions.bp)
    app.register_blueprint(drive_mode.bp)
    app.register_blueprint(board.bp)
    app.register_blueprint(qa_views.bp)
    app.register_blueprint(stop_editor.bp)
    app.register_blueprint(clubs.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(bulk.bp)
    app.register_blueprint(share.bp)
    import tsd_checkpoints
    app.register_blueprint(tsd_checkpoints.bp)
    import tsd_live
    import tsd_results
    app.register_blueprint(tsd_live.bp)
    import tsd_report
    app.register_blueprint(tsd_report.bp)
    import avatar
    app.register_blueprint(avatar.bp)
    app.config.setdefault("AVATAR_DIR", os.environ.get("RALLY_AVATARS") or None)
    app.jinja_env.globals.update(avatar_url=avatar.url, avatar_initials=avatar.initials)
    app.register_blueprint(tsd_results.bp)
    import checkout
    import plans as _plans
    import seats as _seats
    app.register_blueprint(checkout.bp)
    import registration
    app.register_blueprint(registration.bp)
    import waivers
    app.register_blueprint(waivers.bp)
    import regmail
    app.register_blueprint(regmail.bp)
    import checkin
    app.register_blueprint(checkin.bp)
    import payments
    app.register_blueprint(payments.bp)
    import agreements
    app.register_blueprint(agreements.bp)
    import subscriptions
    app.register_blueprint(subscriptions.bp)
    import mapmiles.views
    app.register_blueprint(mapmiles.views.bp)
    def _premium_words():
        return subscriptions.premium_words()

    def _level_words(level):
        return subscriptions.level_words(level)

    def _club_from_words():
        return subscriptions.club_from_words()

    def _plans_on():
        return subscriptions.on()

    app.jinja_env.globals.update(premium_price=_plans.PREMIUM_PRICE, premium_words=_premium_words, level_words=_level_words,
                                 club_from_words=_club_from_words, plans_on=_plans_on,
                                 offered_levels=lambda: _seats.levels(offered=True), checkout_url=checkout.url,
                                 signup_clubs=lambda: db.all("SELECT * FROM clubs WHERE " + _plans.PUBLIC_CLUBS_SQL +
                                                             " ORDER BY name COLLATE NOCASE"))
    app.jinja_env.globals.update(team_classes=tsd_live.team_classes, czt_hint=tsd_live.czt_hint)
    register_sheet_routes(app)
    import importer
    app.cli.add_command(importer.import_routes)
    import course
    app.cli.add_command(course.check_courses)
    from mapmiles import build as road_map_build
    app.cli.add_command(road_map_build.road_map)
    return app


def rich(text):
    """Escape text, then turn ***word*** into bold italic, **word** into bold and *word* into
    italic. Safe against HTML in the input."""
    return Markup(sheet.apply_markup(str(escape(text)), r"<strong><em>\1</em></strong>",
                                     r"<strong>\1</strong>", r"<em>\1</em>"))


def formatted(text):
    """Text with the sheets' markup as HTML: paragraphs, '- ' bullets, **bold**, *italic*."""
    block = sheet.text_blocks(text)
    if not block:
        return Markup("")
    html = []
    for it in block["paras"]:
        if it["kind"] == "ul":
            html.append("<ul>" + "".join("<li>" + "<br>".join(rich(l) for l in li) + "</li>" for li in it["bullets"]) + "</ul>")
        else:
            html.append("<p>" + "<br>".join(rich(l) for l in it["lines"]) + "</p>")
    return Markup("".join(html))


def plain_text(text, limit=240):
    """Text without markup, on one line, cut to about `limit` characters (for summaries)."""
    s = " ".join((text or "").replace("*", "").split())
    s = s.replace(" - ", " · ")
    return s if len(s) <= limit else s[:limit].rsplit(" ", 1)[0] + "…"


def css_text(s):
    """Text for a CSS content:"..." string (drops characters that would end the string)."""
    return Markup(re.sub(r'["\\<>\r\n]', "", s or ""))


FORM_KEYS = ("data", "mode", "title", "subtitle", "event_date", "start_time", "car", "resolution", "show_leg",
             "hide_headings", "logo", "kind", "hide_miles", "extra_info", "editor_qr")


def render_output(f, preview=False, model=None):
    """Build a printable sheet from form-like data (a dict works). preview=True hides the
    Print button so the sheet can be embedded in the tutorial. A ready-made model (such as an
    event's cover page) can be passed instead; it then has no PDF button."""
    fields = {k: f.get(k) for k in FORM_KEYS if f.get(k) is not None}
    if model is None:
        model = sheet.build_sheet(f)
    else:
        fields = None
    model["footer_left"] = css_text(model["footer_left"])
    model["footer_right"] = css_text(model["footer_right"])
    return render_template("output.html", preview=preview, fields=fields,
                           autoprint=not preview and fields is not None and bool(f.get("autoprint")), **model)


def pdf_response(model, name=None, inline=False):
    """The sheet model as a PDF download, or a short message if reportlab isn't installed."""
    try:
        import pdf_output            # imported here so a missing reportlab only affects PDFs
    except ImportError:
        return Response("PDF output needs the reportlab package: pip install reportlab", status=501,
                        mimetype="text/plain")
    name = name or re.sub(r"\s+", "_", re.sub(r"[^\w\- ]+", "", f"{model['title']} {model['label']}")).strip("_") or "sheet"
    disp = "inline" if inline else "attachment"
    return Response(pdf_output.build_pdf(model), mimetype="application/pdf",
                    headers={"Content-Disposition": f'{disp}; filename="{name}.pdf"'})


def editor_context(name="", kind=None):
    """What templates/index.html needs for the editor without an account (/editor)."""
    layout = kinds.layout(kind) if kind else "tsd"
    name = name if name in EXAMPLES else {"photo": "photo", "hunt": "qa", "poker": "poker", "markers": "markers", "trail": "trail"}.get(kind) or ("drive" if layout == "drive" else "sample")
    ex = EXAMPLES[name]
    ex_kind = ex.get("kind", "tsd")
    # a live type (photo rally...) starts from the group drive example, as it uses that layout
    kind = kind if kind in kinds.KINDS and kinds.layout(kind) == kinds.layout(ex_kind) else ex_kind
    # The starting route for each event type, used when the event type is switched
    samples = {k: {"text": EXAMPLES[n]["text"], "title": EXAMPLES[n]["title"], "subtitle": EXAMPLES[n]["subtitle"]}
               for k, n in (("tsd", "sample"), ("drive", "drive"), ("photo", "photo"), ("hunt", "qa"), ("poker", "poker"),
                            ("markers", "markers"), ("trail", "trail"))
               if k in kinds.KINDS}
    samples[kind] = {"text": ex["text"], "title": ex["title"], "subtitle": ex["subtitle"]}
    import routeinfo
    from flask import g
    # the types this person's plan creates (plans.kinds_for); a route of another type keeps its own type,
    # as the template adds it
    import plans
    allowed = plans.kinds_for(g.get("user"))
    type_options = [{"key": k, "label": l, "layout": kinds.layout(k)} for k, l in routeinfo.KIND_LABELS.items()
                    if k in allowed]
    return dict(sample=ex["text"], today=date.today().isoformat(), form=ex, kind=kind, samples=samples,
                type_options=type_options, layout=kinds.layout(kind), kind_label=kinds.label(kind))


def register_sheet_routes(app):
    @app.route("/editor")
    def editor():
        """The old scratch editor's address, kept for links (the tutorials' buttons, bookmarks). It no
        longer edits without saving (docs/design/courses-and-events.md, phase 2, step 6):
        /editor?example=NAME gives the member their own private copy of the example, in My routes, and
        opens it in the editor (the same copy each time); anything else goes to Create. Visitors are
        asked to join first, and come back here."""
        if g.get("user") is None:
            return redirect(url_for("auth.login", tab="signup", next=request.full_path.rstrip("?")))
        example = request.args.get("example", "")
        if example not in EXAMPLES:
            return redirect(url_for("create"))
        import library
        rid = library.copy_example(example, g.user)
        if rid is None:
            import plans
            flash(plans.NEED_PREMIUM)
            return redirect(url_for("create"))
        return redirect(url_for("library.edit_route", rid=rid))

    def tutorial_previews():
        def preview(name, mode):
            e = EXAMPLES[name]
            return render_output({"data": e["text"], "mode": mode, "title": e["title"], "subtitle": e["subtitle"],
                                  "start_time": e["start_time"], "car": "1", "kind": e.get("kind", "tsd")}, preview=True)

        segs, errs = tsd.parse_input(CHECKPOINT)
        tsd.compute(segs, errs, tsd.parse_clock("09:30:00"), 1)
        cp = next(r for s in segs for r in s.rows if r.is_cp)
        facts = {"cp_time": tsd.fmt_ms(cp.cp_sec), "cp_time_dec": tsd.fmt_ms(cp.cp_sec, True)}
        previews = {
            "simple_participant": preview("simple", "participant"), "simple_master": preview("simple", "master"),
            "extras_participant": preview("extras", "participant"),
            "checkpoint_master": preview("checkpoint", "master"), "checkpoint_participant": preview("checkpoint", "participant"),
            "sample_master": preview("sample", "master"), "sample_participant": preview("sample", "participant"),
            "measure_sheet": preview("measure", "measure"),
            "drive_sheet": preview("drive", "participant"), "drive_measure": preview("drive", "measure"),
        }
        return previews, facts

    # The tutorials (How it Works): Getting started, then a guide per activity (route type), then
    # managing routes and events. Everyone sees every guide; the plan badges say who can do what.
    START_GUIDE = (("start", "Getting started"),)
    ACTIVITY_GUIDES = (("drive", "Group drive"), ("tsd", "TSD rally"), ("photo", "Photo rally"), ("qa", "Q&A rally"),
                       ("poker", "Poker run"), ("trail", "Clue trail"), ("markers", "Course markers"),
                       ("tsdlive", "TSD, timed live"))
    MANAGE_GUIDES = (("find", "Find a course"), ("routes", "Your courses"), ("measure", "Measure on a phone"),
                     ("events", "Events"), ("registration", "Registration"))
    TUTORIALS = tuple(k for k, _ in START_GUIDE + ACTIVITY_GUIDES + MANAGE_GUIDES)

    def tutorial_menus(guide=None):
        return {"guides": START_GUIDE + ACTIVITY_GUIDES + MANAGE_GUIDES}

    @app.route("/tutorial")
    def tutorial():
        """How it Works: the tutorials (templates/tutorial/)."""
        return render_template("tutorial/index.html", guide=None, previews={}, **tutorial_menus())

    @app.route("/tutorial/<guide>")
    def tutorial_guide(guide):
        if guide not in TUTORIALS:
            abort(404)
        previews, facts = tutorial_previews() if guide in ("tsd", "drive") else ({}, {})
        return render_template(f"tutorial/{guide}.html", guide=guide, ex={k: v["text"] for k, v in EXAMPLES.items()},
                               previews=previews, facts=facts, **tutorial_menus(guide))

    @app.route("/create")
    def create():
        """What would you like to create? A card per route type, each starting a new route of that type.
        Visitors are invited to join first (the menu's and home page's Create links go straight there)."""
        from flask import g, redirect, url_for
        if not g.get("user"):
            return redirect(url_for("auth.login", tab="signup", next="/create"))
        import routeinfo
        import plans
        return render_template("create.html", kind_keys=list(routeinfo.KIND_LABELS), my_kinds=plans.kinds_for(g.user))

    @app.route("/about")
    def about():
        """About CarRallys. PLACEHOLDER text until the page is written; the Club account levels and their
        (placeholder) prices come from the database (seats.py)."""
        import seats
        return render_template("about.html", club_levels=seats.levels(offered=True))

    @app.route("/favicon.ico")
    def favicon():
        """Browsers ask for /favicon.ico at the site root even when no <link> points there."""
        return send_from_directory(app.static_folder, "favicon.ico", mimetype="image/x-icon")

    @app.route("/site.webmanifest")
    def webmanifest():
        icon = lambda size: {"src": url_for("static", filename=f"android-chrome-{size}x{size}.png"),
                             "sizes": f"{size}x{size}", "type": "image/png"}
        return jsonify({"name": "CarRallys", "short_name": "CarRallys",
                        "icons": [icon(192), icon(512)], "theme_color": "#0e3a5f",
                        "background_color": "#ffffff", "display": "browser"})

    @app.route("/pdf", methods=["POST"])
    def pdf():
        """The printable sheet as a PDF file (same layout as the print output)."""
        import paper
        if request.form.get("mode") in paper.ALL and request.form.get("route_id", "").isdigit():
            return redirect(url_for("library.paper_pdf", rid=int(request.form["route_id"]), mode=request.form["mode"]), code=307)
        if request.form.get("mode") == "map":     # a map is saved as a PDF from the print dialog
            return Response("A map is saved as a PDF from the print dialog: print it and choose Save as PDF.",
                            status=400, mimetype="text/plain")
        activity.record_print(request.form.get("route_id"))
        return pdf_response(sheet.build_sheet(request.form))

    @app.route("/export", methods=["POST"])
    def export_csv():
        """Spreadsheet backup: inputs plus formulas for every calculated value."""
        f = request.form
        if kinds.is_drive_layout(f.get("kind")):
            return Response("The spreadsheet with formulas is for TSD rallies only: a group drive has no times "
                            "to calculate. Use Save as text file or CSV instead.", status=400, mimetype="text/plain")
        csv_text, name = spreadsheet(f)
        return Response(csv_text, mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}_spreadsheet.csv"'})

    @app.route("/generate", methods=["POST"])
    def generate():
        if request.form.get("mode") == "map" and request.form.get("route_id", "").isdigit():
            # the map (library.print_map), for a form sent without its script; 307 keeps the POST
            return redirect(url_for("library.print_map", rid=int(request.form["route_id"])), code=307)
        import paper
        if request.form.get("mode") in paper.ALL and request.form.get("route_id", "").isdigit():
            return redirect(url_for("library.paper_sheet", rid=int(request.form["route_id"]), mode=request.form["mode"]), code=307)
        activity.record_print(request.form.get("route_id"))
        return render_output(request.form)



def spreadsheet(f):
    """(CSV text, base file name) of the spreadsheet with formulas for form-like data."""
    errors = []
    text, meta, start, car = sheet.read_settings(f, errors)
    segments, perrors = tsd.parse_input(text)
    csv_text = export.build_csv(
        segments, perrors, meta.get("title", f.get("title", "Rally")),
        meta.get("subtitle", f.get("subtitle", "")).strip(),
        meta.get("date", f.get("event_date", "")), start, car)
    name = re.sub(r"\s+", "_", re.sub(r"[^\w\- ]+", "", meta.get("title", f.get("title", "rally")))).strip("_") or "rally"
    return csv_text, name


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
