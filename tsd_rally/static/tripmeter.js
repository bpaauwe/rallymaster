// A GPS trip meter for Drive & Measure (static/measure.js), on its own so it can be tested (tests/js).
//
// Raw GPS positions wander by several meters even when the car is parked, and adding up the
// distance between them counts that wander as driving: a parked car "drove" a fifth of a mile, and
// a slow drive read nearly double. So the meter doesn't add up raw position changes:
//
// * With the phone's own speed (from the GPS chip's Doppler measurement, which doesn't wander with
//   the position), it adds speed x time. Below WALK m/s the car counts as standing still and
//   nothing is added, however the position jumps. This is the usual case on phones.
// * Without a speed (some phones and browsers give none), it keeps an anchor point and averages the
//   positions since, which evens out the wander. Once the average is clearly away from the anchor
//   (more than NOISE_MIN meters, or twice the reading's accuracy if that's more), it adds the
//   straight distance from the anchor to the latest reading, which becomes the new anchor. Wander
//   around a parked car stays inside that circle and adds nothing.
//
// Readings less accurate than MAX_ACC meters are ignored, and a move faster than MAX_SPEED is a
// bad reading. After a gap of more than GAP seconds (a tunnel, tree cover, the page asleep), the
// straight distance is added if the car moved at all; for a gap of up to LONG_GAP seconds with the
// car moving on both sides, speed x time instead, which follows the road's curves, but never less
// than the straight distance or more than ROAD_MAX times it (Dec 31: under trees the straight
// line measured a curving road short).
//
// A speed reading that would mean more than MAX_ACCEL of acceleration (a reflection, as by a truck
// or a cliff) is set aside, and the last good speed used; not more than TRUST_AFTER - 1 in a row,
// so a real change comes through.
//
// at(m, t): the meter at time t (ms, the readings' clock), carried on from the last reading at its
// speed: a reading can be a second old when Here is touched, 44 ft at 30 mph. Only while moving,
// and not from a reading older than CARRY seconds.
(function (root) {
  'use strict';
  const MAX_ACC = 25, WALK = 1.0, NOISE_MIN = 15, MAX_SPEED = 70, GAP = 10, SMOOTH = 5;
  const LONG_GAP = 120, ROAD_MAX = 1.5, MAX_ACCEL = 9.8, TRUST_AFTER = 3, CARRY = 2;

  function dist(a, b) {
    const r = Math.PI / 180, dLat = (b[0] - a[0]) * r, dLon = (b[1] - a[1]) * r;
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLon / 2) ** 2;
    return 2 * 6371000 * Math.asin(Math.sqrt(h));
  }

  function fresh() { return { meters: 0, prev: null, anchor: null, recent: [] }; }

  // Take one reading {lat, lon, acc, speed (m/s or null), t (ms)}; returns the meters added.
  // `m` is the meter's state (fresh()), updated in place; it's plain data, so it can be stored.
  function step(m, f) {
    if (!(f.acc <= MAX_ACC)) return 0;
    const pt = [f.lat, f.lon];
    let speed = typeof f.speed === 'number' && isFinite(f.speed) && f.speed >= 0 ? f.speed : null;
    const prev = m.prev;
    if (!prev) { m.prev = { pt, t: f.t, speed }; m.anchor = pt; m.anchorT = f.t; m.recent = [pt]; return 0; }
    const dt = (f.t - prev.t) / 1000;
    if (!(dt > 0)) return 0;
    if (speed !== null && prev.speed !== null && dt <= GAP && Math.abs(speed - prev.speed) / dt > MAX_ACCEL &&
        (m.odd || 0) + 1 < TRUST_AFTER) {
      m.odd = (m.odd || 0) + 1;                       // an impossible change of speed: keep the last good one
      speed = prev.speed;
    } else m.odd = 0;
    m.prev = { pt, t: f.t, speed };
    m.recent = (dt > GAP ? [] : (m.recent || []).slice(-(SMOOTH - 1))).concat([pt]);
    const avg = [m.recent.reduce((a, p) => a + p[0], 0) / m.recent.length, m.recent.reduce((a, p) => a + p[1], 0) / m.recent.length];
    let add = 0, span = dt;
    if (dt > GAP) {                                   // a gap: the straight distance, if it moved
      const d = dist(m.anchor || prev.pt, pt);
      add = d > Math.max(NOISE_MIN, 2 * f.acc) ? d : 0;
      if (add && dt <= LONG_GAP && speed !== null && prev.speed !== null && speed >= WALK && prev.speed >= WALK) {
        add = Math.min(Math.max(d, (speed + prev.speed) / 2 * dt), ROAD_MAX * d);   // along the road's curves
      }
      if (add) { m.anchor = pt; m.anchorT = f.t; }
    } else if (speed !== null && prev.speed !== null) {
      const moving = speed >= WALK || prev.speed >= WALK;
      add = moving ? (speed + prev.speed) / 2 * dt : 0;
      if (moving) { m.anchor = pt; m.anchorT = f.t; m.recent = [pt]; }
    } else {
      // moving once the average has left the anchor's circle; then count the straight distance
      // from the anchor to this reading, which doesn't lag behind as the average does
      if (dist(m.anchor || prev.pt, avg) > Math.max(NOISE_MIN, 2 * f.acc)) {
        add = dist(m.anchor || prev.pt, pt);
        span = (f.t - (m.anchorT || prev.t)) / 1000;    // the distance is from the anchor: over the time since it
        m.anchor = pt; m.anchorT = f.t; m.recent = [pt];
      }
    }
    if (add / Math.max(span, dt) > MAX_SPEED && dt <= GAP) add = 0;   // an impossible jump
    m.meters += add;
    return add;
  }

  // The meter at time t (ms), carried on from the last reading at the speed then (see the top)
  function at(m, t) {
    const p = m.prev;
    if (!p || p.speed === null || p.speed < WALK || !(t > p.t)) return m.meters;
    const age = (t - p.t) / 1000;
    return age > CARRY ? m.meters : m.meters + p.speed * age;
  }

  root.TripMeter = { step, fresh, dist, at, MAX_ACC, WALK };
})(typeof window !== 'undefined' ? window : globalThis);
