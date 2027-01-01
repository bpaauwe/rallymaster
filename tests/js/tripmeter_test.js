// Tests for the Drive & Measure trip meter (tsd_rally/static/tripmeter.js). Run by tests/test_drive_positions.py.
'use strict';
const path = require('path');
require(path.join(__dirname, '..', '..', 'tsd_rally', 'static', 'tripmeter.js'));
const { step, fresh } = globalThis.TripMeter;
const assert = require('assert');

// A deterministic wobble: GPS positions wander a few meters around the truth
let seed = 7;
const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 - 0.5; };
const M_LAT = 1 / 111320, M_LON = 1 / (111320 * Math.cos(38.9 * Math.PI / 180));

function run(readings) { const m = fresh(); readings.forEach(f => step(m, f)); return m.meters; }

// A car parked for 5 minutes, positions wandering up to +-12 m, speed 0 to 0.4 m/s
function parked(withSpeed) {
  const out = [];
  for (let i = 0; i < 300; i++) {
    out.push({ lat: 38.9 + rnd() * 24 * M_LAT, lon: -121 + rnd() * 24 * M_LON, acc: 10, t: i * 1000,
               speed: withSpeed ? Math.abs(rnd()) * 0.8 : null });
  }
  return out;
}

// A drive north of `meters` at `mps`, a reading a second, positions wandering +-6 m sideways and along
function drive(meters, mps, withSpeed, t0 = 0, lat0 = 38.9) {
  const out = [], n = Math.round(meters / mps);
  for (let i = 0; i <= n; i++) {
    const along = i * mps;
    out.push({ lat: lat0 + (along + rnd() * 12) * M_LAT, lon: -121 + rnd() * 12 * M_LON, acc: 8, t: t0 + i * 1000,
               speed: withSpeed ? Math.max(0, mps + rnd() * 0.6) : null });
  }
  return out;
}

for (const withSpeed of [true, false]) {
  const label = withSpeed ? 'with speed' : 'without speed';
  const still = run(parked(withSpeed));
  assert(still < 5, `${label}: parked for 5 minutes counted ${still.toFixed(1)} m`);

  for (const mps of [4, 13, 27]) {               // 9, 29 and 60 mph
    const got = run(drive(805, mps, withSpeed));
    const err = Math.abs(got - 805) / 805;
    assert(err < (withSpeed ? 0.03 : 0.05), `${label} at ${mps} m/s: 805 m read ${got.toFixed(1)} m`);
  }

  // parked, then a slow half mile: the old meter read nearly double
  const p = parked(withSpeed), d = drive(805, 3, withSpeed, 300000);
  const both = run(p.concat(d));
  assert(Math.abs(both - 805) / 805 < 0.06, `${label}: parked then a slow 805 m read ${both.toFixed(1)} m`);
}

// Bad readings: poor accuracy is ignored; a jump is ignored
{
  const m = fresh();
  step(m, { lat: 38.9, lon: -121, acc: 8, t: 0, speed: 10 });
  step(m, { lat: 38.95, lon: -121, acc: 80, t: 1000, speed: 10 });
  assert(m.meters < 11, 'a poor reading counted: ' + m.meters);
  const n = fresh();
  step(n, { lat: 38.9, lon: -121, acc: 8, t: 0, speed: null });
  step(n, { lat: 38.91, lon: -121, acc: 8, t: 1000, speed: null });          // 1.1 km in a second
  assert(n.meters === 0, 'a jump counted: ' + n.meters);
}

// A gap (a tunnel): the straight distance across it
{
  const m = fresh();
  step(m, { lat: 38.9, lon: -121, acc: 8, t: 0, speed: 15 });
  step(m, { lat: 38.9 + 600 * M_LAT, lon: -121, acc: 8, t: 40000, speed: 15 });
  assert(Math.abs(m.meters - 600) < 2, 'across a gap: ' + m.meters);
}
{ // a fast road with no speed from the phone: 36 m/s (80 mph) is counted, not taken for a jump
  const m = fresh();
  for (let i = 0; i <= 60; i++) step(m, { lat: 38.9 + i * 36 * M_LAT, lon: -121, acc: 6, t: i * 1000, speed: null });
  assert(Math.abs(m.meters - 2160) < 80, 'fast without speed: ' + m.meters);
}
console.log('tripmeter ok');

// ---- Dec 31 (GPS.ultra's "Sources of error"): dropouts, false speeds, and the moment of a touch
const { at } = globalThis.TripMeter;

// A drive around a curve (a quarter circle of radius 400 m, 628 m) at 15 m/s, with the readings missing
// for 30 s in the middle (tree cover): speed x time follows the curve; the straight line cuts across it
{
  const R = 400, v = 15, m = fresh(), lat0 = 38.9, lon0 = -121;
  const pos = s => { const a = s / R; return [lat0 + R * Math.sin(a) * M_LAT, lon0 + R * (1 - Math.cos(a)) * M_LON]; };
  const total = Math.PI / 2 * R, n = Math.floor(total / v);
  for (let i = 0; i <= n; i++) {
    if (i > 10 && i < 40) continue;                  // 30 s without a reading
    const [la, lo] = pos(i * v);
    step(m, { lat: la, lon: lo, acc: 5, speed: v, t: i * 1000 });
  }
  const want = n * v;
  assert(Math.abs(m.meters - want) / want < 0.01, `a gap on a curve: ${m.meters.toFixed(1)} m for ${want} m`);
}

// A gap of several minutes (the page asleep at lunch) still counts only the straight distance
{
  const m = fresh();
  step(m, { lat: 38.9, lon: -121, acc: 5, speed: 15, t: 0 });
  step(m, { lat: 38.9 + 1000 * M_LAT, lon: -121, acc: 5, speed: 15, t: 600000 });
  assert(Math.abs(m.meters - 1000) < 5, `a long gap: ${m.meters.toFixed(1)} m for the straight 1000 m`);
}

// One false speed reading (a reflection: 60 m/s in a 15 m/s drive) is set aside
{
  const readings = drive(3000, 15, true);
  readings[100].speed = 60;
  const got = run(readings);
  assert(Math.abs(got - 3000) / 3000 < 0.02, `a false speed: ${got.toFixed(1)} m for 3000 m`);
  // a real change of speed comes through: braking from 25 to 5 m/s in a second, then staying there
  const m = fresh();
  for (let i = 0; i < 10; i++) step(m, { lat: 38.9 + i * 25 * M_LAT, lon: -121, acc: 5, speed: 25, t: i * 1000 });
  for (let i = 10; i < 20; i++) step(m, { lat: 38.9 + (225 + (i - 9) * 5) * M_LAT, lon: -121, acc: 5, speed: 5, t: i * 1000 });
  assert(Math.abs(m.prev.speed - 5) < 0.01, 'a real change of speed is taken after a couple of readings');
}

// at(): the meter at the moment of a touch, carried on from the last reading at its speed
{
  const m = fresh();
  step(m, { lat: 38.9, lon: -121, acc: 5, speed: 13.4, t: 0 });
  step(m, { lat: 38.9 + 13.4 * M_LAT, lon: -121, acc: 5, speed: 13.4, t: 1000 });
  const base = m.meters;
  assert(Math.abs(at(m, 1800) - (base + 13.4 * 0.8)) < 1e-9, 'carried on 0.8 s at 13.4 m/s');
  assert(at(m, 4000) === base, 'not from a reading older than 2 s');
  assert(at(m, 900) === base, 'not before the reading');
  [8, 3, 0].forEach((v, k) => step(m, { lat: 38.9 + (20 + k * 4) * M_LAT, lon: -121, acc: 5, speed: v, t: 2000 + k * 1000 }));
  assert(at(m, 4500) === m.meters, 'not while stopped');
}
console.log('tripmeter: dropouts, false speeds and touches ok');
