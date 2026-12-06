// Tests for the Measure mode trip meter (tsd_rally/static/tripmeter.js). Run by tests/test_drive_positions.py.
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
