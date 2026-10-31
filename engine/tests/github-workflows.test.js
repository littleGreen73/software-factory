import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const workflow = name => fs.readFileSync(fileURLToPath(new URL(`../../.github/workflows/${name}`, import.meta.url)), 'utf8').replace(/\r\n/g, '\n');
const text = workflow('pr-issue.yml');
const script = text.split('          script: |\n')[1].split('\n').map(line => line.replace(/^ {12}/, '')).join('\n');
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
async function run(body, data = { state: 'open' }) {
  const failures = [], requests = [];
  await new AsyncFunction('context', 'core', 'github', script)(
    { repo: { owner: 'example', repo: 'factory' }, payload: { pull_request: { body } } },
    { setFailed: message => failures.push(message), info: () => {} },
    { rest: { issues: { get: async args => { requests.push(args); return { data }; } } } },
  );
  return { failures, requests };
}
test('PR linkage accepts real open tracking issues and never mutates GitHub', async () => {
  for (const body of ['Closes #42', 'Fixes #42', 'Resolves #42', 'Refs #42', 'Closes example/factory#42']) {
    const result = await run(body);
    assert.deepEqual(result.failures, []);
    assert.deepEqual(result.requests, [{ owner: 'example', repo: 'factory', issue_number: 42 }]);
  }
});
test('PR linkage rejects missing, hidden, foreign, closed or pull-request references', async () => {
  for (const body of ['', '<!-- Closes #42 -->', '```\nCloses #42\n```', '~~~\nCloses #42\n~~~', 'Closes other/repo#42', 'Closes #9999999999999999999']) {
    const result = await run(body);
    assert.equal(result.failures.length, 1, body);
    assert.equal(result.requests.length, 0, body);
  }
  assert.equal((await run('Closes #42', { state: 'closed' })).failures.length, 1);
  assert.equal((await run('Closes #42', { state: 'open', pull_request: {} })).failures.length, 1);
});
test('workflows keep read-only permissions, local fake regression and manual distribution', () => {
  for (const name of ['local-regression.yml', 'pr-issue.yml', 'portable-package.yml']) {
    const content = workflow(name);
    assert.match(content, /contents: read/);
    assert.doesNotMatch(content, /pull_request_target|secrets\.|permissions:\s*write-all/);
  }
  assert.match(workflow('local-regression.yml'), /branches: \[main\]/);
  const packaging = workflow('portable-package.yml');
  assert.match(packaging, /workflow_dispatch:/);
  assert.doesNotMatch(packaging, /push:|release:|gh release|--Publicar/);
  assert.match(packaging, /Expand-Archive/);
  assert.match(packaging, /offline-package\.mjs verify/);
});
