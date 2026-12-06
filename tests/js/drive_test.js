// Tests for drive mode's words (tsd_rally/static/drive.js): what's read aloud, and distances.
'use strict';
const path = require('path');
const assert = require('assert');
// A minimal page for the script to start in
const els = {};
const el = id => els[id] || (els[id] = { id, hidden: false, textContent: '', dataset: {}, checked: true, classList: { toggle() {}, add() {}, remove() {} },
  addEventListener() {}, replaceChildren() {}, children: [], childElementCount: 0 });
els.dm = Object.assign(el('dm'), { dataset: { route: JSON.stringify({ rows: [], before: [], after: [], track: [] }), units: 'imperial', token: 'x', sw: '/drive/sw.js', title: 'T' } });
globalThis.window = globalThis;
globalThis.document = { getElementById: el, addEventListener() {}, documentElement: { lang: 'en' }, hidden: false };
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
Object.defineProperty(globalThis, 'navigator', { value: { language: 'en-US' }, configurable: true });
require(path.join(__dirname, '..', '..', 'tsd_rally', 'static', 'tripmeter.js'));
require(path.join(__dirname, '..', '..', 'tsd_rally', 'static', 'drive.js'));
const { speakable, distWords } = globalThis.DriveMode;

assert.strictEqual(speakable('RIGHT at the T onto County Rd 5'), 'right at the T onto County Road 5');
assert.strictEqual(speakable('LEFT at signal onto Bell Rd'), 'left at signal onto Bell Road');
assert.strictEqual(speakable('EXIT at Foresthill Rd. LEFT at end of ramp'), 'exit at Foresthill Road LEFT at end of ramp'.replace('LEFT', 'left'));
assert.strictEqual(speakable('Right onto Hwy 49 N'), 'Right onto Highway 49 North');
assert.strictEqual(speakable('Merge onto I-80 E toward Reno'), 'Merge onto Interstate 80 East toward Reno');
assert.strictEqual(speakable('Left on Oak Dr at the CR 12 sign'), 'Left on Oak Drive at the CR 12 sign'.replace('CR 12', 'County Road 12'));
assert.strictEqual(speakable('Gas & snacks @ the store'), 'Gas and snacks at the store');
assert.strictEqual(distWords(402), 'a quarter mile');
assert.strictEqual(distWords(805), 'half a mile');
assert.strictEqual(distWords(1609.344 * 0.3), '0.3 miles');
assert.strictEqual(distWords(120), '400 feet');
assert.strictEqual(distWords(1609.344 * 2.04), '2 miles');
console.log('drive words ok');
