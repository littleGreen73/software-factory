import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { aplicarPlegables, bindPlegables } from '../dashboard/plegables.js';

function fixture() {
  const classes = new Set();
  const attrs = {};
  const head = {
    textContent: 'Actividad de los agentes · 2 ejecuciones',
    querySelector: () => null,
    matches: () => true,
    classList: { add: n => classes.add(n), contains: n => classes.has(n) },
    setAttribute: (k, v) => { attrs[k] = v; },
  };
  const cardClasses = new Set(['card']);
  const card = {
    firstElementChild: head,
    matches: () => false,
    classList: {
      add: n => cardClasses.add(n),
      contains: n => cardClasses.has(n),
      toggle: (n, on) => { if (on) cardClasses.add(n); else cardClasses.delete(n); },
    },
  };
  head.parentElement = card;
  head.closest = selector => selector === '.cl-h' ? head : null;
  const handlers = {};
  const root = { querySelectorAll: () => [card], addEventListener: (name, handler) => { handlers[name] = handler; } };
  bindPlegables(root, () => 'fixture:diseno');
  aplicarPlegables(root, 'fixture:diseno');
  return { root, head, card, attrs, handlers };
}

test('cards expand after collapsing and retain state across counter changes', () => {
  const f = fixture();
  f.handlers.click({ target: f.head });
  assert.equal(f.attrs['aria-expanded'], 'false');
  f.head.textContent = 'Actividad de los agentes · 3 ejecuciones';
  aplicarPlegables(f.root, 'fixture:diseno');
  assert.equal(f.card.classList.contains('closed'), true);
  f.handlers.click({ target: f.head });
  assert.equal(f.attrs['aria-expanded'], 'true');
  assert.equal(f.card.classList.contains('closed'), false);
});

test('keyboard auto-repeat cannot repeatedly collapse and expand a card', () => {
  const f = fixture();
  f.handlers.keydown({ key: 'Enter', target: f.head, repeat: false, preventDefault() {} });
  f.handlers.keydown({ key: 'Enter', target: f.head, repeat: true, preventDefault() {} });
  assert.equal(f.attrs['aria-expanded'], 'false');
  f.handlers.keydown({ key: ' ', target: f.head, repeat: false, preventDefault() {} });
  assert.equal(f.attrs['aria-expanded'], 'true');
});

test('main layout and expanded cards use natural height instead of viewport caps', () => {
  const css = fs.readFileSync(new URL('../dashboard/factory.css', import.meta.url), 'utf8');
  for (const selector of ['.wrap', '.app', '.fit', '.fill>.card']) {
    const rule = css.slice(css.indexOf(`${selector}{`)).split('}')[0];
    assert.doesNotMatch(rule, /(?:^|[;{])height:100(?:vh|%)/);
  }
  assert.match(css, /\.fit\{max-height:none;overflow:visible\}/);
  assert.match(css, /\.fill>\.card\{max-height:none;height:auto/);
});
