// Dashboard local de la factory. Sin dependencias: node dashboard/server.js → http://localhost:5680
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..', '..');
const registryFile = path.join(root, 'engine', 'projects.json');
const registry = () => { try { return JSON.parse(readText(registryFile, 1e5)); } catch { return {}; } };
const PORT = 5680;

const readText = (p, max = 4000) => {
  try {
    const t = fs.readFileSync(p, 'utf8').replace(/^﻿/, '');
    return t.length > max ? '…' + t.slice(-max) : t;
  } catch { return ''; }
};
const listMd = d => { try { return fs.readdirSync(d).filter(f => f.endsWith('.md') && !f.startsWith('_')); } catch { return []; } };
const git = (cwd, ...a) => { try { return execFileSync('git', ['-C', cwd, ...a], { encoding: 'utf8' }).trim(); } catch { return ''; } };

function status(name) {
  const home = registry()[name];
  if (!home) return { error: 'Proyecto no registrado' };
  const logs = path.join(home, '.factory', 'logs');
  const vault = path.join(home, 'vault');
  const tasks = path.join(vault, '03_Arquitectura_y_Codigo', 'tasks');
  let state = null;
  try { state = JSON.parse(readText(path.join(home, '.factory', 'state.json'), 1e5)); } catch {}
  const files = fs.existsSync(logs)
    ? fs.readdirSync(logs).filter(f => /^\d{8}-\d{6}-.+\.log$/.test(f)).sort()
    : [];
  const steps = files.map(f => {
    const m = f.match(/^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})-(.+)\.log$/);
    const out = readText(path.join(logs, f));
    return {
      file: f, agent: m[7], hora: `${m[4]}:${m[5]}:${m[6]}`, salida: out,
      resultado: out.match(/^(SPEC|RESULTADO|VEREDICTO|RIESGO):.*$/gm) || [],
    };
  });
  const target = path.join(home, 'target');
  return {
    state, steps,
    tests: fs.existsSync(logs) ? fs.readdirSync(logs).filter(f => f.endsWith('-tests.log')) : [],
    bloqueos: (() => { try { return fs.readdirSync(path.join(vault, 'revisar')).filter(f => f.endsWith('-bloqueada.md')); } catch { return []; } })(),
    pendientes: listMd(path.join(tasks, 'pending')),
    hechas: listMd(path.join(tasks, 'done')),
    bloqueadas: listMd(path.join(tasks, 'blocked')),
    ramas: git(target, 'branch', '--list', 'factory/*').split('\n').filter(Boolean),
    commits: git(target, 'log', '--all', '--oneline', '-n', '8').split('\n').filter(Boolean),
    bitacora: readText(path.join(vault, '03_Arquitectura_y_Codigo', 'BITACORA.md'), 1500),
    log: readText(path.join(vault, 'log.md'), 800),
  };
}

http.createServer((req, res) => {
  const u = new URL(req.url, 'http://localhost');
  if (u.pathname === '/api/projects') {
    res.writeHead(200, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' });
    return res.end(JSON.stringify(Object.keys(registry())));
  }
  if (u.pathname === '/api/status') {
    res.writeHead(200, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' });
    return res.end(JSON.stringify(status(u.searchParams.get('project'))));
  }
  res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
  res.end(fs.readFileSync(path.join(here, 'index.html')));
}).listen(PORT, '127.0.0.1', () => console.log(`Dashboard en http://localhost:${PORT}`));
