"""A Q&A rally's grading queue and results (scoring is in qa.py).

  /events/<eid>/grading         the grading queue, one question at a time (organizers)
  /events/<eid>/grading/<q>/panel   one question's grading form, for the live board's pop-up
  /events/<eid>/grading/rule    POST: right, wrong, or back to the automatic verdict
  /events/<eid>/results         results (photo.results hands a Q&A rally's to results() here)
  /events/<eid>/results.csv     the same, for a spreadsheet
  /team/results                 a team's view once the event is closed
  /proof/<name>                 a proof photo: only the team that sent it and the event's organizers

Grading is open from the first answer until the event is closed, so organizers can grade as answers
come in or all at once afterwards. Teams never see a verdict before the results are published.
"""
import csv
import io

from flask import (Blueprint, Response, abort, flash, g, jsonify, redirect, render_template, request,
                   send_from_directory, url_for)

import auth
import live
import perms
import qa
import routeinfo
import run
import stages

bp = Blueprint("qa", __name__)


@bp.route("/proof/<name>")
def proof(name):
    if not qa.PROOF_NAME.match(name):
        abort(404)
    team, _ = live.current_team()
    if not qa.can_view_proof(name, g.user, team):
        abort(404)
    resp = send_from_directory(qa.proof_dir(), name)
    resp.headers["Cache-Control"] = "private, max-age=86400"     # the name changes when the photo does
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


def qa_event(eid, edit=False):
    e, route = live.organizer_event(eid, edit=edit)
    if route["kind"] != "hunt":
        abort(404)
    return e, route


def scored(e):
    questions = qa.questions(run.event_stops(e))
    teams = live.teams_of(e["id"])
    return questions, teams, qa.compute(e, questions, teams)


def accepted_text(q, accepted):
    if q.qtype == "photo":
        return "photo, graded by hand"
    if q.qtype == "number" and q.within:
        return "; ".join(f"{a} (±{q.within:g})" for a in accepted)
    return "; ".join(accepted) or "graded by hand"


@bp.route("/events/<int:eid>/grading")
@auth.login_required
def grading(eid):
    e, route = qa_event(eid, edit=True)
    questions, teams, d = scored(e)
    if not questions:
        flash("This course has no questions yet.")
        return redirect(url_for("events.event", eid=eid))
    keys = [q.key.upper() for q in questions]
    want = (request.args.get("q") or "").upper()
    if want not in keys:                       # the first question with answers to grade, else the first
        want = next((s["key"] for s in d["questions"] if s["pending"]), keys[0])
    return render_template("qa_grading.html", **_grading_context(e, questions, teams, d, want))


def _grading_context(e, questions, teams, d, want):
    q = next(x for x in questions if x.key.upper() == want)
    return dict(e=e, d=d, q=q, stat=next(s for s in d["questions"] if s["key"] == want),
                groups=qa.groups(q, teams, d["cells"]), rules=qa.rulings(e["id"]), teams=teams,
                can_grade=stages.scoring_editable(e), stage=stages.status(e),
                kind_label=qa.KIND_LABELS[q.qtype], accepted=accepted_text, photos_gone=qa.photos_deleted(e))


@bp.route("/events/<int:eid>/grading/<q>/panel")
@auth.login_required
def panel(eid, q):
    """One question's grading form, for the pop-up on the live board."""
    e, route = qa_event(eid, edit=True)
    questions, teams, d = scored(e)
    if q.upper() not in {x.key.upper() for x in questions}:
        abort(404)
    return render_template("_qa_groups.html", popup=True, **_grading_context(e, questions, teams, d, q.upper()))


@bp.route("/events/<int:eid>/grading/rule", methods=["POST"])
@auth.login_required
def rule(eid):
    e, route = qa_event(eid, edit=True)
    if not stages.scoring_editable(e):
        abort(403)
    f = request.form
    questions = {q.key.upper(): q for q in qa.questions(run.event_stops(e))}
    qk = (f.get("q") or "").upper()
    verdict = f.get("verdict")
    if qk not in questions or verdict not in ("right", "wrong", "auto") or not f.get("key"):
        abort(400)
    qa.rule(eid, qk, f.get("key"), verdict, g.user["id"])
    if request.accept_mimetypes.best == "application/json":      # the live board's pop-up
        return jsonify(ok=True)
    return redirect(url_for("qa.grading", eid=eid, q=qk) + "#g-" + f.get("anchor", ""))


def results(e, route):
    """The results page for a Q&A rally (photo.results calls this for one)."""
    questions, teams, d = scored(e)
    return render_template("qa_results.html", e=e, d=d, questions=questions, stage=stages.status(e),
                           can_grade=perms.can_edit_event(e, g.user) and stages.scoring_editable(e),
                           can_see_photos=perms.can_edit_event(e, g.user) and not qa.photos_deleted(e),
                           accepted=accepted_text)


def results_csv(e, route):
    questions, teams, d = scored(e)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Rank", "Car", "Team", "Points", "Right", "To grade"] + [q.key.upper() for q in questions])
    for r in d["ranked"]:
        cells = d["cells"][r["team_id"]]
        w.writerow([r["rank"], r["team"]["car_no"] or "", r["team"]["name"], r["total"], r["right"], r["pending"]] +
                   [cells[q.key.upper()]["points"] if cells[q.key.upper()]["verdict"] != "pending" else "?" for q in questions])
    name = routeinfo.file_name(e["title"], "_results.csv")
    return Response("﻿" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def team_results(team, e):
    questions, teams, d = scored(e)
    me = next((r for r in d["ranked"] if r["team_id"] == team["id"]), None)
    return render_template("play/qa_results.html", team=team, e=e, d=d, me=me, questions=questions,
                           cells=d["cells"].get(team["id"], {}), accepted=accepted_text,
                           photos_gone=qa.photos_deleted(e))
