"""One-off import of routes from the old route database (exported to JSON by
tools/export_old_routes.py).

    flask --app app import-routes routes.json --owner bpaauwe@yahoo.com --dry-run
    flask --app app import-routes routes.json --owner bpaauwe@yahoo.com

Each old route becomes a group drive in the library, saved as version 1:

    title        -> route name
    owner        -> author
    description  -> [BEFORE] text
    route        -> [ROUTE] lines (mileage|instruction|note); "-" as the mileage makes a NOTE line;
                    "CP" or "RM" lines (checkpoint or rally-master-only) become comment lines,
                    kept in the text but not printed, and are listed so they can be checked
    footer       -> [AFTER] text, with map_url added as a "Map:" line
    info         -> the route's additional information (question answers etc.), its own sheet
    date         -> kept in the attribution note
    distance     -> distance (miles); duration -> driving time
    public       -> Public, otherwise Private
    rating, map  -> not imported (listed in the report)

Routes are matched on the old id, so running the import again skips routes already imported.
A route imported by the first version of this tool had `info` put in its description; running the
import again moves it to the additional information, unless the description has been edited.
"""
import json
import re

import click
from flask import current_app
from flask.cli import with_appcontext

import db
import drive
import routeinfo

SOURCE = "old-db"


def _lines(text):
    return (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _text_section(name, text, warnings):
    """[BEFORE] / [AFTER] lines. Lines the parser would read as comments or headers are noted."""
    out = []
    for line in _lines(text):
        s = line.strip()
        if s.startswith("#") or re.fullmatch(r"\[.*\]", s):
            warnings.append(f"{name} line '{s[:50]}' would not print (it looks like a comment or a section header)")
        out.append(line.rstrip())
    while out and not out[-1].strip():
        out.pop()
    while out and not out[0].strip():
        out.pop(0)
    return out


def _route_lines(text, warnings):
    out = []
    for n, raw in enumerate(_lines(text), 1):
        line = raw.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split("|")]
        parts += [""] * (3 - len(parts))
        mile, instr, note = parts[0], parts[1], " / ".join(p for p in parts[2:] if p)
        head = mile.upper()
        if head in ("CP", "RM"):
            label = "checkpoint" if head == "CP" else "rally master only"
            out.append(f"# {head} ({label}): {instr}" + (f" | {note}" if note else ""))
            warnings.append(f"route line {n} is a {label} line; kept as a comment, not printed: '{instr[:50]}'")
            continue
        if mile == "-":
            out.append(f"NOTE | {instr}" + (f" | {note}" if note else ""))
            continue
        if mile and not re.fullmatch(r"@?\d+(\.\d+)?", mile):
            warnings.append(f"route line {n} has an unreadable mileage '{mile}'; imported without it")
            mile = ""
        out.append(f"{mile} | {instr}" + (f" | {note}" if note else ""))
    return out


def parse_duration(s):
    """Seconds from '1:30', '1:30:00', '90', '90 min', '1.5 h', '1 hr 30 min'; None if unreadable."""
    s = (s or "").strip().lower()
    if not s:
        return None
    m = re.fullmatch(r"(\d+):(\d{1,2})(?::(\d{1,2}))?", s)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3) or 0)
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours))?\s*(?:(\d+)\s*(?:m|min|mins|minutes?))?", s)
    if m and (m.group(1) or m.group(2)):
        return int(float(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60)
    m = re.fullmatch(r"\d+(\.\d+)?", s)
    if m:                                      # a bare number: minutes
        return int(float(s) * 60)
    return None


def convert(rec):
    """(values for the routes table, route text, stats, warnings) for one exported record."""
    warnings = []
    name = (rec.get("title") or "").strip() or f"Imported route {rec.get('id')}"
    body = []
    before = _text_section("description", rec.get("description"), warnings)
    if before:
        body += ["[BEFORE]"] + before + [""]
    body += ["[ROUTE]"] + _route_lines(rec.get("route"), warnings) + [""]
    after = _text_section("footer", rec.get("footer"), warnings)
    if rec.get("map_url"):
        after += ([""] if after else []) + [f"Map: {rec['map_url'].strip()}"]
    if after:
        body += ["[AFTER]"] + after
    text = routeinfo.compose("drive", name, "\n".join(body))

    _, perrors = drive.parse_input(routeinfo.body(text))
    warnings += [f"check: {e}" for e in perrors]
    st = routeinfo.stats("drive", text)
    try:
        if rec.get("distance") not in (None, ""):
            st["distance_mi"] = round(float(rec["distance"]), 2)
    except (TypeError, ValueError):
        warnings.append(f"distance '{rec.get('distance')}' isn't a number; worked out from the mileages instead")
    secs = parse_duration(rec.get("duration"))
    if rec.get("duration") and secs is None:
        warnings.append(f"duration '{rec.get('duration')}' couldn't be read; left out")
    st["perfect_time_s"] = secs
    for field in ("rating", "has_map"):
        if rec.get(field):
            warnings.append(f"{field.replace('has_', '')} isn't imported")
    note = f"Imported from the old route database (route {rec.get('id')}"
    note += f", dated {rec['date']})." if rec.get("date") else ")."
    st["extra_info"] = "\n".join(_text_section("info", rec.get("info"), []))
    values = dict(kind="drive", name=name, description="",
                  author_name=(rec.get("owner") or "").strip(), attribution_note=note,
                  visibility="public" if str(rec.get("public") or "0").strip() not in ("0", "", "False", "false")
                  else "private")
    return values, text, st, warnings


@click.command("import-routes")
@click.argument("path", type=click.Path(exists=True, dir_okay=False))
@click.option("--owner", required=True, help="Email of the account that will own the imported routes.")
@click.option("--dry-run", is_flag=True, help="Report what would be imported without saving anything.")
@with_appcontext
def import_routes(path, owner, dry_run):
    """Import routes exported from the old route database (see importer.py)."""
    with open(path, encoding="utf-8") as fh:
        records = json.load(fh)
    user = db.one("SELECT * FROM users WHERE email = ?", owner)
    if user is None:
        raise click.ClickException(f"No account has the email {owner}. Create it (or sign up) first.")
    made = skipped = 0
    for rec in records:
        ref = f"{SOURCE}:{rec.get('id')}"
        values, text, st, warnings = convert(rec)
        old = db.one("SELECT r.id, r.description, v.id AS vid, v.extra_info FROM routes r "
                     "JOIN route_versions v ON v.id = r.current_version_id WHERE r.source_ref = ?", ref)
        if old:
            skipped += 1
            info = st["extra_info"]
            moved = (info and not old["extra_info"].strip()
                     and " ".join(old["description"].split()) == " ".join(info.split()))
            if moved and not dry_run:
                db.update("route_versions", "id = ?", [old["vid"]], extra_info=info)
                db.update("routes", "id = ?", [old["id"]], description="")
            click.echo(f"skip  {values['name']} (already imported" +
                       ((f"; info {'would move' if dry_run else 'moved'} from the description to the additional information")
                        if moved else "") + ")")
            continue
        miles = "—" if st["distance_mi"] is None else f"{st['distance_mi']:.1f} mi"
        click.echo(f"{'would add' if dry_run else 'add'}  {values['name']}  [{values['visibility']}, {miles}, "
                   f"{st['n_instructions']} instructions]")
        for w in warnings:
            click.echo(f"      - {w}")
        if dry_run:
            continue
        stamp = db.now()
        rid = db.insert("routes", owner_user_id=user["id"], source_ref=ref, created_at=stamp, updated_at=stamp, **values)
        vid = db.insert("route_versions", route_id=rid, number=1, text=text, note="Imported",
                        created_by=user["id"], created_at=stamp, **st)
        db.update("routes", "id = ?", [rid], current_version_id=vid)
        made += 1
    verb = "Would import" if dry_run else "Imported"
    click.echo(f"\n{verb} {len(records) - skipped if dry_run else made} route(s); {skipped} already imported.")
    if dry_run:
        click.echo("Nothing was saved (--dry-run).")
    current_app.logger.info("import-routes: %s %d, skipped %d", verb.lower(), made, skipped)
