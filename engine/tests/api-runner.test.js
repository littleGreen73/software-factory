import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { fileURLToPath } from 'node:url';

const exec = promisify(execFile);
const runner = fileURLToPath(new URL('../scripts/api-runner.mjs', import.meta.url));
const roots = [];
const temp = () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-api-'));
  roots.push(root);
  return root;
};
after(() => { for (const root of roots) fs.rmSync(root, { recursive: true, force: true }); });

async function fixture(handler) {
  const server = http.createServer(handler);
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  return {
    base: `http://127.0.0.1:${server.address().port}`,
    close: () => new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve())),
  };
}

async function run(adapter, base, options = {}) {
  const root = temp(), workdir = path.join(root, 'repo');
  fs.mkdirSync(workdir, { recursive: true });
  fs.writeFileSync(path.join(workdir, 'sample.md'), 'fixture file content', 'utf8');
  const prompt = path.join(root, 'prompt.md'), out = path.join(root, 'out.txt'), usage = path.join(root, 'usage.json');
  fs.writeFileSync(prompt, 'Fixture prompt; no real user data.', 'utf8');
  const jobFile = path.join(root, 'job.json');
  fs.writeFileSync(jobFile, JSON.stringify({
    PromptFile: prompt, OutFile: out, UsageFile: usage, LiveFile: path.join(root, 'live.jsonl'),
    Agent: 'builder', Task: 'T-001', Workdir: workdir, Provider: adapter, Label: adapter, Model: 'fixture-model',
    Tools: options.tools || 'Read',
  }), 'utf8');
  const env = {
    ...process.env,
    ...(adapter === 'openai-api' ? { OPENAI_API_KEY: 'dummy-api-value', OPENAI_BASE_URL: `${base}/v1` } : {}),
    ...(adapter === 'anthropic-api' ? { ANTHROPIC_API_KEY: 'dummy-api-value', ANTHROPIC_BASE_URL: `${base}/v1` } : {}),
    ...(adapter === 'gemini-api' ? { GEMINI_API_KEY: 'dummy-api-value', GEMINI_BASE_URL: `${base}/v1beta` } : {}),
    ...(adapter === 'deepseek-api' ? { DEEPSEEK_API_KEY: 'dummy-api-value', DEEPSEEK_BASE_URL: base } : {}),
  };
  let exitError = null;
  try { await exec(process.execPath, [runner, jobFile], { env, windowsHide: true, timeout: 120000, maxBuffer: 1024 * 1024 }); }
  catch (error) { exitError = error; }
  return {
    root, workdir, out: fs.readFileSync(out, 'utf8'), usage: JSON.parse(fs.readFileSync(usage, 'utf8')),
    live: fs.readFileSync(path.join(root, 'live.jsonl'), 'utf8'), exitError,
  };
}

test('direct API adapters use local HTTP fixtures and report tokens without claiming known USD cost', async t => {
  const fixtures = [];
  t.after(async () => { await Promise.all(fixtures.map(f => f.close())); });
  const cases = [
    ['openai-api', '/v1/chat/completions', req => {
      assert.equal(req.headers.authorization, 'Bearer dummy-api-value');
      assert.equal(req.body.model, 'fixture-model');
      assert.equal(req.body.store, false);
      return { choices: [{ message: { role: 'assistant', content: 'RESULTADO: LISTO' } }], usage: { prompt_tokens: 11, completion_tokens: 7 } };
    }],
    ['deepseek-api', '/chat/completions', req => {
      assert.equal(req.headers.authorization, 'Bearer dummy-api-value');
      assert.equal('store' in req.body, false);
      return { choices: [{ message: { role: 'assistant', content: 'VEREDICTO: OK' } }], usage: { prompt_tokens: 5, completion_tokens: 3 } };
    }],
    ['anthropic-api', '/v1/messages', req => {
      assert.equal(req.headers['x-api-key'], 'dummy-api-value');
      assert.equal(req.headers['anthropic-version'], '2023-06-01');
      return { content: [{ type: 'text', text: 'RESULTADO: LISTO' }], usage: { input_tokens: 9, output_tokens: 4 } };
    }],
    ['gemini-api', '/v1beta/models/fixture-model:generateContent', req => {
      assert.equal(req.headers['x-goog-api-key'], 'dummy-api-value');
      assert.equal(new URL(req.url, 'http://localhost').searchParams.has('key'), false);
      return { candidates: [{ content: { parts: [{ text: 'RESULTADO: LISTO' }] } }], usageMetadata: { promptTokenCount: 6, candidatesTokenCount: 2 } };
    }],
  ];
  for (const [adapter, endpoint, respond] of cases) {
    const f = await fixture(async (req, res) => {
      const body = await new Promise(resolve => {
        const chunks = [];
        req.on('data', chunk => chunks.push(chunk));
        req.on('end', () => resolve(JSON.parse(Buffer.concat(chunks).toString('utf8'))));
      });
      assert.equal(req.url.split('?')[0], endpoint);
      const result = respond({ headers: req.headers, body, url: req.url });
      res.writeHead(200, { 'content-type': 'application/json' });
      res.end(JSON.stringify(result));
    });
    fixtures.push(f);
    const result = await run(adapter, f.base);
    assert.match(result.out, /RESULTADO: LISTO|VEREDICTO: OK/);
    assert.equal(result.usage.usdKnown, false);
    assert.equal(result.usage.costUSD, 0);
    assert.equal(result.usage.turns, 1);
    assert.equal(result.usage.models['fixture-model'].input > 0, true);
    assert.doesNotMatch(result.out + result.live, /dummy-api-value/);
  }
});

test('OpenAI-compatible tool loop executes only allowlisted workspace tools', async () => {
  const requests = [];
  const f = await fixture(async (req, res) => {
    const body = await new Promise(resolve => {
      const chunks = [];
      req.on('data', chunk => chunks.push(chunk));
      req.on('end', () => resolve(JSON.parse(Buffer.concat(chunks).toString('utf8'))));
    });
    requests.push(body);
    const response = requests.length === 1
      ? { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'tool-1', type: 'function', function: { name: 'read_file', arguments: JSON.stringify({ path: 'sample.md' }) } }] } }], usage: { prompt_tokens: 10, completion_tokens: 4 } }
      : { choices: [{ message: { role: 'assistant', content: 'RESULTADO: LISTO' } }], usage: { prompt_tokens: 13, completion_tokens: 5 } };
    res.writeHead(200, { 'content-type': 'application/json' });
    res.end(JSON.stringify(response));
  });
  try {
    const result = await run('openai-api', f.base, {
      tools: 'Read,Write,Glob,Grep,Bash(git add:*),Bash(git commit:*),Bash(git status:*),Bash(git diff:*),Bash(npm test:*)',
    });
    assert.match(result.out, /RESULTADO: LISTO/);
    assert.equal(result.usage.turns, 2);
    assert.match(requests[0].messages[0].content, /Fixture prompt/);
    assert.equal(requests[0].tools.some(tool => tool.function.name === 'run_tests'), false);
    assert.match(JSON.stringify(requests[1].messages), /fixture file content/);
  } finally { await f.close(); }
});

test('workspace tools cannot inspect or stage Git metadata', async () => {
  const requests = [];
  const f = await fixture(async (req, res) => {
    const body = await new Promise(resolve => {
      const chunks = [];
      req.on('data', chunk => chunks.push(chunk));
      req.on('end', () => resolve(JSON.parse(Buffer.concat(chunks).toString('utf8'))));
    });
    requests.push(body);
    const response = requests.length === 1
      ? { choices: [{ message: { role: 'assistant', content: null, tool_calls: [
        { id: 'read-metadata', type: 'function', function: { name: 'read_file', arguments: JSON.stringify({ path: '.git/config' }) } },
        { id: 'stage-metadata', type: 'function', function: { name: 'git_add', arguments: JSON.stringify({ paths: ['.git/config'] }) } },
      ] } }], usage: { prompt_tokens: 10, completion_tokens: 4 } }
      : { choices: [{ message: { role: 'assistant', content: 'RESULTADO: LISTO' } }], usage: { prompt_tokens: 13, completion_tokens: 5 } };
    res.writeHead(200, { 'content-type': 'application/json' });
    res.end(JSON.stringify(response));
  });
  try {
    await run('openai-api', f.base, { tools: 'Read,Bash(git add:*)' });
    const results = requests[1].messages.filter(message => message.role === 'tool').map(message => message.content);
    assert.equal(results.length, 2);
    assert.match(results[0], /rutas de credenciales o claves privadas/);
    assert.match(results[1], /rutas relativas explícitas y no sensibles/);
  } finally { await f.close(); }
});

test('API errors are surfaced, credentials stay out of output, and 429 is counted as unknown use', async () => {
  const f = await fixture(async (_req, res) => {
    res.writeHead(429, { 'content-type': 'application/json' });
    res.end(JSON.stringify({ error: { message: 'rate limit; dummy-api-value must not leak' } }));
  });
  try {
    const result = await run('openai-api', f.base);
    assert.match(result.out, /HTTP 429/);
    assert.match(result.out, /rate limit/);
    assert.doesNotMatch(result.out, /dummy-api-value/);
    assert.equal(result.usage.isError, true);
    assert.equal(result.usage.turns, 1);
  } finally { await f.close(); }
});

test('factory routes a selected API provider through the runner and reserves one budget call', async () => {
  const projectRoot = temp(), seen = [];
  const fixtureServer = await fixture(async (req, res) => {
    const body = await new Promise(resolve => {
      const chunks = [];
      req.on('data', chunk => chunks.push(chunk));
      req.on('end', () => resolve(JSON.parse(Buffer.concat(chunks).toString('utf8'))));
    });
    seen.push({ path: req.url, body });
    res.writeHead(200, { 'content-type': 'application/json' });
    res.end(JSON.stringify({ choices: [{ message: { role: 'assistant', content: 'VEREDICTO: OK\nRIESGO: bajo' } }], usage: { prompt_tokens: 17, completion_tokens: 5 } }));
  });
  try {
    const project = path.join(projectRoot, 'project'), target = path.join(project, 'target'), worktree = path.join(project, 'work', 'T-9');
    const directories = [
      'vault/02_Requisitos_y_Consultoria/specs', 'vault/03_Arquitectura_y_Codigo/tasks/pending',
      'vault/03_Arquitectura_y_Codigo/tasks/done', 'vault/03_Arquitectura_y_Codigo', 'vault/revisar',
      '.factory', 'work', 'target',
    ];
    for (const directory of directories) fs.mkdirSync(path.join(project, directory), { recursive: true });
    fs.copyFileSync(fileURLToPath(new URL('../../template/factory.psd1', import.meta.url)), path.join(project, 'factory.psd1'));
    fs.writeFileSync(path.join(project, 'vault/02_Requisitos_y_Consultoria/specs/S.md'), '# spec\n');
    fs.writeFileSync(path.join(project, 'vault/02_Requisitos_y_Consultoria/PRINCIPIOS.md'), '# principios\n');
    fs.writeFileSync(path.join(project, 'vault/03_Arquitectura_y_Codigo/BITACORA.md'), '# bitacora\n');
    fs.writeFileSync(path.join(project, 'vault/log.md'), '# log\n');
    const task = path.join(project, 'vault/03_Arquitectura_y_Codigo/tasks/pending/T-9-x.md');
    fs.writeFileSync(task, 'tarea\n');
    const git = async (...args) => exec('git', ['-c', 'core.fsmonitor=false', '-C', target, ...args], { encoding: 'utf8', windowsHide: true, timeout: 30000 });
    await git('init', '-q', '-b', 'main');
    await git('config', 'user.name', 'Fixture');
    await git('config', 'user.email', 'fixture@example.invalid');
    fs.writeFileSync(path.join(target, 'a.txt'), 'base\n');
    await git('add', '-A');
    await git('commit', '-q', '-m', 'base');
    await git('checkout', '-q', '-b', 'factory/T-9');
    fs.mkdirSync(path.join(target, 'src'), { recursive: true });
    fs.writeFileSync(path.join(target, 'src/ok.js'), 'export const a = 1;\n');
    await git('add', '-A');
    await git('commit', '-q', '-m', 'cambio');
    await git('checkout', '-q', 'main');
    await git('worktree', 'add', '-q', worktree, 'factory/T-9');
    fs.writeFileSync(path.join(project, '.factory/state.json'), JSON.stringify({
      task, id: 'T-9', declaredRisk: 'bajo', round: 1, spec: '02_Requisitos_y_Consultoria/specs/S.md', worktree,
    }));
    const configFile = path.join(project, 'factory.psd1'), original = fs.readFileSync(configFile, 'utf8'), end = original.lastIndexOf('}');
    fs.writeFileSync(configFile, `${original.slice(0, end)}    Providers = @{ reviewer = 'localapi' }\n${original.slice(end)}`, 'utf8');
    const providersFile = path.join(projectRoot, 'providers.json');
    fs.writeFileSync(providersFile, JSON.stringify({ localapi: { adaptador: 'openai-api', modelo: 'fixture-model', env: { OPENAI_API_KEY: 'dummy-api-value', OPENAI_BASE_URL: `${fixtureServer.base}/v1` } } }), 'utf8');
    const factory = fileURLToPath(new URL('../scripts/factory.ps1', import.meta.url));
    const env = { ...process.env, FACTORY_PROVIDERS: providersFile, GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'core.fsmonitor', GIT_CONFIG_VALUE_0: 'false' };
    const result = await exec('powershell', ['-NoProfile', '-NonInteractive', '-File', factory, '-Project', project, '-Stage', 'review'], { encoding: 'utf8', windowsHide: true, timeout: 180000, maxBuffer: 2 * 1024 * 1024, env });
    const stage = JSON.parse(result.stdout.trim().split(/\r?\n/).at(-1));
    const budget = JSON.parse(fs.readFileSync(path.join(project, '.factory', 'budget.json'), 'utf8'));
    const usage = fs.readFileSync(path.join(project, '.factory', 'usage.jsonl'), 'utf8').trim().split(/\r?\n/).map(line => JSON.parse(line));
    assert.equal(stage.ok, true);
    assert.equal(seen.length, 1);
    assert.equal(seen[0].path, '/v1/chat/completions');
    assert.equal(budget.total.calls, 1);
    assert.equal(budget.total.unknown, 1);
    assert.equal(usage.length, 1);
    assert.equal(usage[0].provider, 'localapi');
    assert.equal(usage[0].usdKnown, false);
    assert.equal(usage[0].input, 17);
    assert.doesNotMatch(JSON.stringify(usage), /dummy-api-value/);
  } finally { await fixtureServer.close(); }
});
