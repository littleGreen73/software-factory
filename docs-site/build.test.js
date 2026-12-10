import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { build, GUIDES, wrapGuide, titleOf } from './build.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

test('every published guide exists and is linked only to published pages', () => {
  for (const guide of GUIDES) {
    const text = fs.readFileSync(path.join(ROOT, guide), 'utf8');
    for (const [, target] of text.matchAll(/\]\(([^)#:\s]+)(?:#[^)]*)?\)/g)) {
      assert.ok(GUIDES.includes(target) || target === 'LICENSE', `${guide} enlaza ${target}, que no se publica`);
    }
  }
});

test('guides keep a clean text: no control characters from broken escapes', () => {
  for (const guide of GUIDES) {
    const text = fs.readFileSync(path.join(ROOT, guide), 'utf8').replace(/\r\n/g, '\n');
    assert.doesNotMatch(text, /[\x00-\x08\x0b\x0c\r\x0e-\x1f]/, guide);
  }
});

test('wrapGuide adds front matter, protects Liquid and points LICENSE to the text copy', () => {
  const out = wrapGuide('﻿# Título "raro"\r\nUsa {{ x }} y {% if %}. Ver [MIT](LICENSE).\r\n', 'X.md');
  assert.match(out, /^---\ntitle: "Título \\"raro\\""\nsource_path: "X.md"\n---\n\{% raw %\}\n# Título/);
  assert.match(out, /\{% endraw %\}\n$/);
  assert.match(out, /\]\(LICENSE\.txt\)/);
  assert.doesNotMatch(out, /\r/);
  assert.throws(() => wrapGuide('# a\n{% endraw %}', 'Y.md'));
  assert.equal(titleOf('sin título', 'fallback'), 'fallback');
});

test('build publishes guides, licence and the static prototype, and nothing from the engine', () => {
  const out = build(fs.mkdtempSync(path.join(os.tmpdir(), 'docs-site-')));
  try {
    for (const guide of GUIDES) assert.match(fs.readFileSync(path.join(out, guide), 'utf8'), /^---\ntitle: /);
    for (const file of ['index.md', '_config.yml', '_layouts/default.html', 'assets/site.css', 'LICENSE.txt', 'prototipo/index.html', 'prototipo/factory.css', 'prototipo/ui.js']) {
      assert.ok(fs.existsSync(path.join(out, file)), file);
    }
    assert.ok(!fs.existsSync(path.join(out, 'build.mjs')));
    assert.ok(!fs.existsSync(path.join(out, 'engine')));
    const proto = fs.readFileSync(path.join(out, 'prototipo/index.html'), 'utf8');
    assert.doesNotMatch(proto, /["'](\/factory\.css|\/ui\.js|\/stages\.js|\/assembly\.js)["']/);
    const all = fs.readdirSync(out, { recursive: true }).map(String);
    assert.ok(!all.some(f => /projects\.json|providers\.json|\.sqlite|vault/i.test(f)), all.join(', '));
  } finally {
    fs.rmSync(out, { recursive: true, force: true });
  }
  assert.throws(() => build(ROOT));
});

test('pages workflow only deploys from main and keeps write permissions in the deploy job', () => {
  const wf = fs.readFileSync(path.join(ROOT, '.github/workflows/pages.yml'), 'utf8').replace(/\r\n/g, '\n');
  const [head, jobs] = wf.split('\njobs:\n');
  assert.match(head, /permissions:\n  contents: read\n/);
  assert.doesNotMatch(wf, /pull_request_target|secrets\.|write-all/);
  const [build, deploy] = jobs.split('\n  deploy:\n');
  assert.doesNotMatch(build, /pages: write|id-token: write/);
  assert.match(deploy, /if: github\.event_name != 'pull_request' && github\.ref == 'refs\/heads\/main'/);
  assert.match(deploy, /pages: write\n      id-token: write/);
  assert.match(build, /node --test docs-site\/build\.test\.js/);
});
