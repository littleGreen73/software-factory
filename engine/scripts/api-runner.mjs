import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { fileURLToPath } from 'node:url';

const exec = promisify(execFile);
const MAX_TOOL_ROUNDS = 24;
const MAX_TOOL_OUTPUT = 30000;
const MAX_FILE_BYTES = 200000;
const SENSITIVE_PATH = /(^|[\\/])(?:\.git|\.env(?:\.[^\\/]*)?|\.npmrc|\.pypirc|\.git-credentials|providers\.json|credentials\.json|secrets?|\.ssh|\.aws|id_rsa|id_ed25519)(?:$|[\\/])|\.p(?:em|fx|12|key)$/i;

const definitions = {
  read_file: {
    description: 'Read a UTF-8 file inside the assigned workspace.',
    parameters: { type: 'object', properties: { path: { type: 'string' } }, required: ['path'], additionalProperties: false },
  },
  write_file: {
    description: 'Write a UTF-8 file inside the assigned workspace. Use only files required by the task.',
    parameters: { type: 'object', properties: { path: { type: 'string' }, content: { type: 'string' } }, required: ['path', 'content'], additionalProperties: false },
  },
  list_files: {
    description: 'List files inside the assigned workspace, optionally matching a glob-like substring.',
    parameters: { type: 'object', properties: { pattern: { type: 'string' } }, additionalProperties: false },
  },
  search_files: {
    description: 'Search for literal text in UTF-8 files inside the assigned workspace.',
    parameters: { type: 'object', properties: { query: { type: 'string' }, pattern: { type: 'string' } }, required: ['query'], additionalProperties: false },
  },
  run_tests: {
    description: 'Run the exact project test command configured by the user. No command or arguments are accepted from the model.',
    parameters: { type: 'object', properties: {}, additionalProperties: false },
  },
  git_status: {
    description: 'Show git status in the assigned workspace.',
    parameters: { type: 'object', properties: {}, additionalProperties: false },
  },
  git_diff: {
    description: 'Show the working-tree diff in the assigned workspace.',
    parameters: { type: 'object', properties: {}, additionalProperties: false },
  },
  git_add: {
    description: 'Stage explicitly named relative paths in the assigned workspace.',
    parameters: { type: 'object', properties: { paths: { type: 'array', items: { type: 'string' } } }, required: ['paths'], additionalProperties: false },
  },
  git_commit: {
    description: 'Create a local git commit in the assigned workspace. Publishing and branch operations are never available.',
    parameters: { type: 'object', properties: { message: { type: 'string' } }, required: ['message'], additionalProperties: false },
  },
};

const trimOutput = value => String(value ?? '').slice(0, MAX_TOOL_OUTPUT);
const isUnder = (root, candidate) => {
  const rel = path.relative(root, candidate);
  return rel === '' || (!path.isAbsolute(rel) && rel !== '..' && !rel.startsWith(`..${path.sep}`));
};
const safePath = (root, value) => {
  if (typeof value !== 'string' || !value || value.includes('\0')) throw new Error('Ruta vacía o no válida.');
  if (SENSITIVE_PATH.test(value)) throw new Error('La herramienta no puede acceder a rutas de credenciales o claves privadas.');
  const candidate = path.resolve(root, value);
  if (!isUnder(root, candidate)) throw new Error('La ruta debe permanecer dentro del workspace.');
  let existing = candidate;
  while (!fs.existsSync(existing) && existing !== path.dirname(existing)) existing = path.dirname(existing);
  if (!isUnder(root, fs.realpathSync(existing))) throw new Error('La ruta atraviesa un enlace fuera del workspace.');
  return candidate;
};
const allowedBy = (job, tool) => {
  const tools = String(job.Tools || '');
  if (tool === 'read_file') return /\bRead\b/.test(tools);
  if (tool === 'list_files') return /\bGlob\b/.test(tools);
  if (tool === 'search_files') return /\bGrep\b/.test(tools);
  if (tool === 'write_file') return /\b(Write|Edit|MultiEdit)\b/.test(tools);
  if (tool === 'run_tests') return !!job.TestCmd && tools.includes(`Bash(${job.TestCmd}:*)`);
  const cmd = {
    git_status: 'status', git_diff: 'diff', git_add: 'add', git_commit: 'commit',
  }[tool];
  return !!cmd && tools.includes(`Bash(git ${cmd}:*)`);
};

function availableTools(job) {
  return Object.keys(definitions).filter(name => allowedBy(job, name)).map(name => ({
    name, description: definitions[name].description, input_schema: definitions[name].parameters,
  }));
}

function emit(job, event) {
  if (!job.LiveFile) return;
  try {
    fs.appendFileSync(job.LiveFile, `${JSON.stringify({
      ts: new Date().toISOString().slice(0, 19), agent: String(job.Agent || ''), task: String(job.Task || ''), ...event,
    })}\n`, 'utf8');
  } catch { /* Live telemetry must not break an agent invocation. */ }
}

async function toolCall(job, name, input) {
  if (!allowedBy(job, name)) throw new Error(`Herramienta no permitida para este rol: ${name}`);
  const root = fs.realpathSync(path.resolve(job.Workdir));
  switch (name) {
    case 'read_file': {
      const file = safePath(root, input.path), stat = fs.statSync(file);
      if (!stat.isFile() || stat.size > MAX_FILE_BYTES) throw new Error('El fichero no existe, no es regular o supera 200 KB.');
      return trimOutput(fs.readFileSync(file, 'utf8'));
    }
    case 'write_file': {
      const file = safePath(root, input.path), content = String(input.content ?? '');
      if (Buffer.byteLength(content, 'utf8') > MAX_FILE_BYTES) throw new Error('El contenido supera 200 KB.');
      fs.mkdirSync(path.dirname(file), { recursive: true });
      fs.writeFileSync(file, content, 'utf8');
      return `Escrito: ${path.relative(root, file)}`;
    }
    case 'list_files': {
      const pattern = String(input.pattern || '').toLowerCase();
      const found = [];
      const walk = dir => {
        for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
          if (['.git', 'node_modules', '.factory'].includes(entry.name) || SENSITIVE_PATH.test(entry.name)) continue;
          const file = path.join(dir, entry.name);
          if (entry.isDirectory()) walk(file);
          else if (!pattern || path.relative(root, file).toLowerCase().includes(pattern)) found.push(path.relative(root, file));
          if (found.length >= 500) return;
        }
      };
      walk(root);
      return found.join('\n');
    }
    case 'search_files': {
      const query = String(input.query || '');
      if (!query || query.length > 500) throw new Error('La búsqueda debe tener entre 1 y 500 caracteres.');
      const pattern = String(input.pattern || '').toLowerCase();
      const found = [];
      const walk = dir => {
        for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
          if (['.git', 'node_modules', '.factory'].includes(entry.name) || SENSITIVE_PATH.test(entry.name)) continue;
          const file = path.join(dir, entry.name);
          if (entry.isDirectory()) walk(file);
          else if ((!pattern || file.toLowerCase().includes(pattern)) && fs.statSync(file).size <= MAX_FILE_BYTES) {
            const lines = fs.readFileSync(file, 'utf8').split(/\r?\n/);
            lines.forEach((line, i) => { if (line.includes(query) && found.length < 100) found.push(`${path.relative(root, file)}:${i + 1}:${line}`); });
          }
          if (found.length >= 100) return;
        }
      };
      walk(root);
      return found.join('\n');
    }
    case 'run_tests': {
      if (!job.TestCmd) throw new Error('No hay comando de tests configurado.');
      const shell = process.env.ComSpec || 'cmd.exe';
      const { stdout, stderr } = await exec(shell, ['/d', '/s', '/c', job.TestCmd], {
        cwd: root, encoding: 'utf8', windowsHide: true, timeout: Math.min(Number(job.TestTimeoutMs) || 300000, 600000), maxBuffer: 2 * 1024 * 1024,
      });
      return trimOutput(`${stdout}\n${stderr}`);
    }
    case 'git_status':
    case 'git_diff': {
      const args = name === 'git_status' ? ['status', '--short'] : [
        'diff', 'HEAD', '--', '.', ':(exclude)**/.env*', ':(exclude)**/.npmrc', ':(exclude)**/.pypirc',
        ':(exclude)**/secrets/**', ':(exclude)**/credentials.json', ':(exclude)**/providers.json',
        ':(exclude)**/*.pem', ':(exclude)**/*.pfx', ':(exclude)**/*.p12', ':(exclude)**/*.key',
      ];
      const { stdout, stderr } = await exec('git', args, { cwd: root, encoding: 'utf8', windowsHide: true, timeout: 30000, maxBuffer: 2 * 1024 * 1024 });
      return trimOutput(`${stdout}${stderr}`);
    }
    case 'git_add': {
      if (!Array.isArray(input.paths) || !input.paths.length || input.paths.length > 100) throw new Error('Indica entre 1 y 100 rutas relativas.');
      const paths = input.paths.map(p => {
        if (typeof p !== 'string' || !p || path.isAbsolute(p) || p.split(/[\\/]/).includes('..') || p.startsWith('-') || SENSITIVE_PATH.test(p)) throw new Error('git add solo admite rutas relativas explícitas y no sensibles.');
        return p;
      });
      const { stdout, stderr } = await exec('git', ['add', '--', ...paths], { cwd: root, encoding: 'utf8', windowsHide: true, timeout: 30000, maxBuffer: 65536 });
      return trimOutput(`${stdout}${stderr}` || 'Rutas añadidas al índice.');
    }
    case 'git_commit': {
      const message = String(input.message || '').trim();
      if (!message || message.length > 500 || /[\r\n]/.test(message)) throw new Error('El mensaje debe ser una sola línea de hasta 500 caracteres.');
      const { stdout, stderr } = await exec('git', ['commit', '-m', message], { cwd: root, encoding: 'utf8', windowsHide: true, timeout: 30000, maxBuffer: 65536 });
      return trimOutput(`${stdout}${stderr}`);
    }
    default: throw new Error(`Herramienta desconocida: ${name}`);
  }
}

const apiConfig = (job, keyName, baseName, fallback, endpointPath) => {
  const key = process.env[keyName];
  if (!key) throw new Error(`Falta la credencial requerida (${keyName}); no se ha enviado ninguna solicitud.`);
  const base = process.env[baseName] || fallback;
  const url = new URL(base);
  if (url.protocol !== 'https:' && !['localhost', '127.0.0.1', '::1'].includes(url.hostname)) throw new Error('La URL del proveedor debe usar HTTPS (HTTP solo se admite para pruebas locales).');
  if (!url.pathname.endsWith(endpointPath)) {
    const tail = url.pathname.endsWith('/v1') && endpointPath.startsWith('v1/') ? endpointPath.slice(3) : endpointPath;
    url.pathname = `${url.pathname.replace(/\/+$/, '')}/${tail.replace(/^\/+/, '')}`;
  }
  return { key, url: url.toString() };
};

function toolsForOpenAI(tools) {
  return tools.map(t => ({ type: 'function', function: { name: t.name, description: t.description, parameters: t.input_schema } }));
}
function toolsForAnthropic(tools) {
  return tools.map(t => ({ name: t.name, description: t.description, input_schema: t.input_schema }));
}
function toolsForGemini(tools) {
  return tools.length ? [{ functionDeclarations: tools.map(t => ({ name: t.name, description: t.description, parameters: t.input_schema })) }] : undefined;
}

async function request(job, url, headers, body, redact, usage) {
  usage.turns++;
  const response = await fetch(url, {
    method: 'POST', headers: { 'content-type': 'application/json', ...headers }, body: JSON.stringify(body),
    signal: AbortSignal.timeout(Math.min(Number(job.ApiTimeoutMs) || 120000, 300000)),
  });
  const text = await response.text();
  let data;
  try { data = JSON.parse(text); } catch { throw new Error(`API devolvió HTTP ${response.status} con una respuesta no JSON.`); }
  if (!response.ok) {
    const message = String(data?.error?.message || data?.message || response.statusText || 'Error del proveedor').replaceAll(redact, '[credencial]');
    throw new Error(`HTTP ${response.status}: ${message.slice(0, 500)}`);
  }
  return data;
}

async function runOpenAI(job, adapter, prompt, tools, usage) {
  const cfg = adapter === 'deepseek-api'
    ? apiConfig(job, 'DEEPSEEK_API_KEY', 'DEEPSEEK_BASE_URL', 'https://api.deepseek.com', 'chat/completions')
    : apiConfig(job, 'OPENAI_API_KEY', 'OPENAI_BASE_URL', 'https://api.openai.com/v1', 'chat/completions');
  const messages = [{ role: 'user', content: prompt }];
  const toolSpecs = toolsForOpenAI(tools);
  let final = '';
  for (let round = 0; round < MAX_TOOL_ROUNDS; round++) {
    const data = await request(job, cfg.url, { authorization: `Bearer ${cfg.key}` }, {
      model: job.Model, messages, ...(adapter === 'openai-api' ? { store: false } : {}), ...(toolSpecs.length ? { tools: toolSpecs, tool_choice: 'auto' } : {}),
    }, cfg.key, usage);
    usage.input += Number(data.usage?.prompt_tokens || 0);
    usage.output += Number(data.usage?.completion_tokens || 0);
    usage.cacheRead += Number(data.usage?.prompt_tokens_details?.cached_tokens || 0);
    const message = data.choices?.[0]?.message;
    if (!message) throw new Error('Respuesta OpenAI-compatible sin mensaje de salida.');
    messages.push(message);
    final = String(message.content || '');
    if (!message.tool_calls?.length) return final;
    for (const call of message.tool_calls) {
      const name = call.function?.name, input = JSON.parse(call.function?.arguments || '{}');
      emit(job, { kind: 'tool', name, target: JSON.stringify(input).slice(0, 120) });
      let result;
      try { result = await toolCall(job, name, input); } catch (error) { result = `ERROR: ${error.message}`; }
      messages.push({ role: 'tool', tool_call_id: call.id, content: trimOutput(result) });
    }
  }
  throw new Error(`El agente superó el máximo de ${MAX_TOOL_ROUNDS} rondas de herramientas.`);
}

async function runAnthropic(job, prompt, tools, usage) {
  const cfg = apiConfig(job, 'ANTHROPIC_API_KEY', 'ANTHROPIC_BASE_URL', 'https://api.anthropic.com', 'v1/messages');
  const messages = [{ role: 'user', content: prompt }];
  let final = '';
  for (let round = 0; round < MAX_TOOL_ROUNDS; round++) {
    const data = await request(job, cfg.url, { 'x-api-key': cfg.key, 'anthropic-version': '2023-06-01' }, {
      model: job.Model, max_tokens: 8192, messages, ...(tools.length ? { tools: toolsForAnthropic(tools) } : {}),
    }, cfg.key, usage);
    usage.input += Number(data.usage?.input_tokens || 0);
    usage.output += Number(data.usage?.output_tokens || 0);
    usage.cacheRead += Number(data.usage?.cache_read_input_tokens || 0);
    const content = data.content || [];
    final = content.filter(x => x.type === 'text').map(x => x.text).join('\n');
    const calls = content.filter(x => x.type === 'tool_use');
    if (!calls.length) return final;
    messages.push({ role: 'assistant', content });
    const results = [];
    for (const call of calls) {
      emit(job, { kind: 'tool', name: call.name, target: JSON.stringify(call.input).slice(0, 120) });
      let result;
      try { result = await toolCall(job, call.name, call.input); } catch (error) { result = `ERROR: ${error.message}`; }
      results.push({ type: 'tool_result', tool_use_id: call.id, content: trimOutput(result) });
    }
    messages.push({ role: 'user', content: results });
  }
  throw new Error(`El agente superó el máximo de ${MAX_TOOL_ROUNDS} rondas de herramientas.`);
}

async function runGemini(job, prompt, tools, usage) {
  const cfg = apiConfig(job, 'GEMINI_API_KEY', 'GEMINI_BASE_URL', 'https://generativelanguage.googleapis.com/v1beta', `models/${encodeURIComponent(job.Model)}:generateContent`);
  const url = new URL(cfg.url);
  const contents = [{ role: 'user', parts: [{ text: prompt }] }];
  let final = '';
  for (let round = 0; round < MAX_TOOL_ROUNDS; round++) {
    const data = await request(job, url.toString(), { 'x-goog-api-key': cfg.key }, {
      contents, ...(tools.length ? { tools: toolsForGemini(tools) } : {}),
    }, cfg.key, usage);
    usage.input += Number(data.usageMetadata?.promptTokenCount || 0);
    usage.output += Number(data.usageMetadata?.candidatesTokenCount || 0);
    usage.cacheRead += Number(data.usageMetadata?.cachedContentTokenCount || 0);
    const candidate = data.candidates?.[0];
    if (!candidate) throw new Error('Respuesta Gemini sin candidato.');
    const parts = candidate.content?.parts || [];
    final = parts.filter(x => typeof x.text === 'string').map(x => x.text).join('\n');
    const calls = parts.filter(x => x.functionCall);
    if (!calls.length) return final;
    contents.push(candidate.content);
    const responses = [];
    for (const part of calls) {
      const { name, args } = part.functionCall;
      emit(job, { kind: 'tool', name, target: JSON.stringify(args).slice(0, 120) });
      let result;
      try { result = await toolCall(job, name, args || {}); } catch (error) { result = `ERROR: ${error.message}`; }
      responses.push({ functionResponse: { name, response: { result: trimOutput(result) } } });
    }
    contents.push({ role: 'user', parts: responses });
  }
  throw new Error(`El agente superó el máximo de ${MAX_TOOL_ROUNDS} rondas de herramientas.`);
}

async function main(jobFile) {
  const job = JSON.parse(fs.readFileSync(jobFile, 'utf8').replace(/^\uFEFF/, ''));
  const prompt = fs.readFileSync(job.PromptFile, 'utf8');
  const adapter = String(job.Provider || '');
  const usage = { input: 0, output: 0, cacheRead: 0, turns: 0 };
  const started = Date.now();
  emit(job, { kind: 'start', provider: String(job.Label || adapter), model: String(job.Model || '') });
  let text = '', error = null;
  try {
    const tools = availableTools(job);
    if (adapter === 'openai-api' || adapter === 'deepseek-api') text = await runOpenAI(job, adapter, prompt, tools, usage);
    else if (adapter === 'anthropic-api') text = await runAnthropic(job, prompt, tools, usage);
    else if (adapter === 'gemini-api') text = await runGemini(job, prompt, tools, usage);
    else throw new Error(`Adaptador de API directa desconocido: ${adapter}`);
  } catch (err) {
    error = String(err?.message || err).replace(/[\r\n]+/g, ' ').slice(0, 600);
    text = `[API_ERROR: ${error}]`;
  }
  const durationMs = Date.now() - started;
  const output = {
    costUSD: 0, usdKnown: false, durationMs, apiMs: durationMs, turns: usage.turns, isError: !!error,
    models: { [String(job.Model || 'unknown')]: { input: usage.input, output: usage.output, cacheRead: usage.cacheRead, cacheWrite: 0, costUSD: 0 } },
  };
  fs.writeFileSync(job.OutFile, text, 'utf8');
  fs.writeFileSync(job.UsageFile, JSON.stringify(output), 'utf8');
  emit(job, { kind: 'end', ok: !error, costUSD: 0 });
  if (error) process.exitCode = 1;
}

if (process.argv[2]) main(process.argv[2]).catch(error => {
  process.stderr.write(`${String(error?.message || error).replace(/[\r\n]+/g, ' ').slice(0, 500)}${os.EOL}`);
  process.exitCode = 1;
});
