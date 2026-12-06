// A GPS trip meter for Measure mode (static/measure.js), on its own so it can be tested (tests/js).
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
// bad reading. After a gap of more than GAP seconds (a tunnel, the page asleep), the straight
// distance is added if the car moved at all.
(function (root) {
  'use strict';
  const MAX_ACC = 25, WALK = 1.0, NOISE_MIN = 15, MAX_SPEED = 70, GAP = 10, SMOOTH = 5;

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
    const speed = typeof f.speed === 'number' && isFinite(f.speed) && f.speed >= 0 ? f.speed : null;
    const prev = m.prev;
    m.prev = { pt, t: f.t, speed };
    if (!prev) { m.anchor = pt; m.anchorT = f.t; m.recent = [pt]; return 0; }
    const dt = (f.t - prev.t) / 1000;
    if (!(dt > 0)) { m.prev = prev; return 0; }
    m.recent = (dt > GAP ? [] : (m.recent || []).slice(-(SMOOTH - 1))).concat([pt]);
    const avg = [m.recent.reduce((a, p) => a + p[0], 0) / m.recent.length, m.recent.reduce((a, p) => a + p[1], 0) / m.recent.length];
    let add = 0, span = dt;
    if (dt > GAP) {                                   // a gap: the straight distance, if it moved
      const d = dist(m.anchor || prev.pt, pt);
      add = d > Math.max(NOISE_MIN, 2 * f.acc) ? d : 0;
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

  root.TripMeter = { step, fresh, dist, MAX_ACC, WALK };
})(typeof window !== 'undefined' ? window : globalThis);
