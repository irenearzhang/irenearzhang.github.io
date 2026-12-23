// Optional browser-clock regression tests. No packages: node --test tests/light.test.cjs
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');
const source = readFileSync(join(__dirname, '..', 'light.js'), 'utf8');

function page(when, { stored, blocked, date } = {}) {
  let now = new Date(when), pending;
  const listeners = {};
  const addEventListener = (type, fn) => { listeners[type] = fn; };
  const button = { hidden: true, addEventListener };
  const word = date && { dataset: { date } };
  const root = { dataset: {} };
  const document = {
    documentElement: root, addEventListener,
    getElementById: id => ({ light: button, word })[id],
  };
  const sessionStorage = {
    getItem() { if (blocked) throw Error('blocked'); return stored; },
    setItem(key, value) { if (blocked) throw Error('blocked'); stored = value; },
  };
  vm.runInNewContext(source, {
    Date: class extends Date { constructor(...args) { super(...(args.length ? args : [now])); } },
    setTimeout: (fn, delay) => { pending = { fn, delay }; },
    clearTimeout: () => { pending = null; },
    document, window: { addEventListener }, sessionStorage,
  });
  const firstPaint = root.dataset.light;
  listeners.DOMContentLoaded();
  return {
    firstPaint, button, word, listeners, document,
    light: () => root.dataset.light,
    delay: () => pending?.delay,
    restore(value) { stored = value; listeners.pageshow({ persisted: true }); },
    advance() { now = new Date(now.getTime() + pending.delay); pending.fn(); },
  };
}

test('clock changes at 07:00 and 18:00 without a per-minute interval', () => {
  const p = page('2026-02-10T06:59:59');
  assert.equal(p.firstPaint, 'evening');
  assert.equal(p.button.hidden, false);
  assert.equal(p.delay(), 1000);
  p.advance();
  assert.equal(p.light(), 'morning');
  assert.equal(p.button.textContent, 'Nighttime mode');
  assert.equal(p.delay(), 11 * 3600000);
  p.advance();
  assert.equal(p.light(), 'evening');
  assert.equal(p.delay(), 13 * 3600000);
});

test('manual overrides survive navigation and back/forward cache restores', () => {
  const p = page('2026-02-10T12:00', { stored: 'evening' });
  assert.equal(p.firstPaint, 'evening');
  assert.equal(p.delay(), undefined);
  p.listeners.click();
  assert.equal(p.light(), 'morning');
  p.restore('evening');
  assert.equal(p.light(), 'evening');
  p.restore('invalid');
  assert.equal(p.light(), 'morning');
});

test('storage restrictions and a backgrounded tab do not break the switch', () => {
  const p = page('2026-02-10T12:00', { blocked: true });
  p.document.hidden = true;
  p.listeners.visibilitychange();
  assert.equal(p.delay(), undefined);
  p.document.hidden = false;
  p.listeners.visibilitychange();
  assert.equal(p.delay(), 6 * 3600000);
  p.listeners.click();
  assert.equal(p.light(), 'evening');
  assert.equal(p.button.textContent, 'Daytime mode');
});

test('word age follows local midnights even across a daylight saving change', () => {
  const p = page('2026-03-08T23:59:59', { date: '2026-03-07', stored: 'evening' });
  assert.match(p.word.textContent, /^Today,/);
  assert.equal(p.delay(), 1000);
  p.advance();
  assert.match(p.word.textContent, /^This week,/);
  p.advance();
  assert.match(p.word.textContent, /^Recently,/);
  assert.equal(p.delay(), undefined);
});
