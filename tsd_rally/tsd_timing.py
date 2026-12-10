"""Due times for a TSD rally timed by Car Rallys (1.3.0; docs/design/live-events.md, Phase 9).

The route's perfect times come from tsd.compute(). Each car is then due at each checkpoint at a time of its
own:

  out point, TOD       the time of day plus the car number in minutes (Richta's CZT)
  out point, NEXTMIN   the out time given to the car when it arrived (first whole minute at least the
                       event's minimum wait after arriving, and not already given to another car); until it
                       arrives, its section has no due times
  timing control,      the car's own time at the last timing control or time check it passed in the section
  from the last          (or its out time, if none yet) plus the leg's perfect time; a missed one is taken as
  checkpoint             passed on time, so one miss doesn't spoil the next
  timing control,      the car's out time plus the perfect time from the out point to here
  from the out
  time check           as from the last checkpoint (shown to the team, never scored)
  off course           never due: passing one is a penalty

Times are clock seconds (seconds since midnight), like tsd.compute()'s.
"""
import tsd


def timed_route(body, czt=0.0):
    """(segments, errors) for a TSD route body, computed with car 0: the perfect times every car shares.
    `czt`: the event's car zero time (clock seconds), which CZT out points count from.

    A NEXTMIN in the pause field of an ordinary line (a flying start next minute partway through a section)
    is an out point for live timing, as an OUTPOINT line with NEXTMIN is: the section is split there, and
    that line starts the next one (is_out, out_kind 'nextmin'), with the times after it counted from it."""
    import dataclasses
    segments, errors = tsd.parse_input(body)
    tsd.number_rows(segments)
    tsd.compute(segments, errors, czt)
    out = []
    for seg in segments:
        if seg.kind != "rally":
            out.append(seg)
            continue
        cur = dataclasses.replace(seg, rows=[])
        out.append(cur)
        for r in seg.rows:
            if r.next_min and not r.is_out and cur.rows:
                cur = dataclasses.replace(seg, rows=[], label="")
                out.append(cur)
                r.is_out, r.out_kind = True, "nextmin"
            cur.rows.append(r)
    for seg in out:                                     # the split-off sections: times from their out point
        first = seg.rows[0] if seg.rows else None
        if first is None or not (first.next_min and first.is_out and first.depart):
            continue
        zero, last = first.depart, 0.0
        for r in seg.rows:
            r.arrive, r.depart = (0.0, 0.0) if r is first else (r.arrive - zero, r.depart - zero)
            if r.is_cp and r.cp_sec is not None:
                r.cp_sec = r.arrive if r.cp_kind == "out" else r.arrive - last
                last = r.arrive
    return out, errors


def section_base(seg, car, outs, prev_end, shift=0.0):
    """When car `car` starts timed section `seg`: its out time, or None for a NEXTMIN out point it hasn't
    reached (outs: {out point line: out time given}). prev_end: when its previous timed section ended.
    shift: a pre-run team's test run moves its TOD, CZT and fixed out times by this (seconds)."""
    first = seg.rows[0]
    if not first.is_out:
        return prev_end
    k = first.out_kind
    if k in ("tod", "czt"):                             # (a CZT out point's out_time: car zero time + offset)
        return first.out_time + car * 60 + shift
    if k == "nextmin":
        return outs.get(first.line_no)
    if k == "rel":
        return None if prev_end is None else prev_end + first.out_rel
    return first.out_time + shift                       # a fixed clock time (older form)


def first_out(segments):
    """The out point a test run starts at: the first timed section's, if it's TOD, CZT or a fixed clock time
    (a row), else None."""
    for seg in segments:
        if seg.kind == "rally" and seg.rows:
            first = seg.rows[0]
            return first if first.is_out and first.out_kind in ("tod", "czt", "fixed") else None
    return None


def due_times(segments, car, outs=None, passed=None, start=0.0, shift=0.0):
    """{line: due clock seconds or None} for car `car` at every checkpoint (off-course ones are None),
    given its NEXTMIN out times `outs` {out point line: clock} and the times it passed checkpoints
    `passed` {line: clock}. `segments` from timed_route(). shift: a pre-run team's test run (seconds)."""
    outs, passed = outs or {}, passed or {}
    due, prev_end = {}, start
    for seg in segments:
        if seg.kind != "rally" or not seg.rows:
            continue
        base = section_base(seg, car, outs, prev_end, shift)
        last = base                                     # the car's own time at the last checkpoint
        for r in seg.rows:
            if not r.is_cp:
                continue
            if base is None or r.cp_kind == "off" or r.cp_sec is None:
                due[r.line_no] = None
                continue
            if r.cp_kind == "out":
                d = base + r.arrive
            else:                                       # from the last checkpoint, or a time check
                d = last + r.cp_sec
            due[r.line_no] = d
            last = passed.get(r.line_no, d)             # missed: as if on time
        if base is not None and seg.rows:
            prev_end = base + seg.rows[-1].depart
        else:
            prev_end = None
    return due


LEAD = 10        # a NEXTMIN out time is at least this many seconds after the phone saw the car arrive


def nextmin_out(arrived, min_wait=30, taken=(), not_before=None):
    """A NEXTMIN out time: the first whole minute at least `min_wait` seconds after `arrived` (clock
    seconds) that isn't in `taken`, and at least LEAD seconds after `not_before` (when the phone saw the
    arrival: a car that waited a few seconds to be seen mustn't get a minute that's already gone)."""
    earliest = arrived + min_wait
    if not_before is not None:
        earliest = max(earliest, not_before + LEAD)
    t = int(-(-earliest // 60) * 60)                    # round up to a whole minute
    taken = set(taken)
    while t in taken:
        t += 60
    return t
