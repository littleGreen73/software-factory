// Alta de proyectos desde el panel: comprobación en seco («doctor») y creación con new-project.ps1.
// La comprobación no escribe nada (salvo, si se pide, ejecutar el comando de tests del repo); la creación solo ocurre si no hay ningún error.
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync, execFile } from 'node:child_process';

export const NAME_RX = /^[A-Za-z0-9][A-Za-z0-9_-]{0,40}$/;
const URL_RX = /^(https?:\/\/[^\s]+|ssh:\/\/[^\s]+|git:\/\/[^\s]+|git@[A-Za-z0-9._-]+:[^\s]+)$/;
const BRANCH_RX = /^[A-Za-z0-9._/-]{1,60}$/;

const run = (cmd, args, { cwd, timeout = 15000 } = {}) => {
  try { return { ok: true, out: execFileSync(cmd, args, { cwd, encoding: 'utf8', timeout, stdio: ['ignore', 'pipe', 'pipe'] }).trim() }; }
  catch (e) { return { ok: false, out: String(e.stderr || e.message || '').trim().split('\n').slice(-3).join(' ') }; }
};
const isDir = p => { try { return fs.statSync(p).isDirectory(); } catch { return false; } };
const isFile = p => { try { return fs.statSync(p).isFile(); } catch { return false; } };
const real = p => { try { return fs.realpathSync.native(p).toLowerCase(); } catch { return path.resolve(p).toLowerCase(); } };
const onPath = names => (process.env.PATH || '').split(path.delimiter).some(d => d && names.some(n => isFile(path.join(d, n))));

export function loadRequired(engineDir) {
  try { return JSON.parse(fs.readFileSync(path.join(engineDir, 'vault-required.json'), 'utf8').replace(/^﻿/, '')); }
  catch { return { dirs: [], files: [] }; }
}
// Qué le falta a una bóveda para que la factory trabaje con ella
export function vaultFaltante(vault, req) {
  return {
    dirs: req.dirs.filter(d => !isDir(path.join(vault, ...d.split('/')))),
    files: req.files.filter(f => !isFile(path.join(vault, ...f.split('/')))),
  };
}

// opts: { name, repo, repoMode: 'clonar'|'enlazar', vault, testCmd, baseBranch, runTests }
// ctx:  { registry: {nombre: carpeta}, projectsRoot, engineDir }
export function checkNew(opts, ctx) {
  const checks = [];
  const add = (nivel, id, titulo, detalle = '') => checks.push({ nivel, id, titulo, detalle });
  const plan = [];
  const name = String(opts.name || '').trim();
  const repo = String(opts.repo || '').trim();
  const vault = String(opts.vault || '').trim();
  const testCmd = String(opts.testCmd || 'npm test').trim();
  const base = String(opts.baseBranch || 'main').trim();
  const enlazar = opts.repoMode === 'enlazar';

  // Nombre y carpeta
  const dir = path.join(ctx.projectsRoot, name);
  if (!NAME_RX.test(name)) add('bad', 'nombre', 'Nombre no válido', 'Usa letras, números, guiones y guiones bajos (hasta 41 caracteres, sin espacios).');
  else if (Object.prototype.hasOwnProperty.call(ctx.registry, name)) add('bad', 'nombre', `Ya existe un proyecto «${name}»`, 'Elige otro nombre.');
  else if (fs.existsSync(dir)) add('bad', 'nombre', 'La carpeta del proyecto ya existe', dir);
  else { add('ok', 'nombre', `Nombre libre: «${name}»`, dir); plan.push(`Carpeta del proyecto: ${dir}`); }

  // Herramientas
  const g = run('git', ['--version']);
  add(g.ok ? 'ok' : 'bad', 'git', g.ok ? 'git instalado' : 'No se encuentra git', g.ok ? g.out : 'La factory necesita git en el PATH.');
  add(onPath(['claude.exe', 'claude.cmd', 'claude']) ? 'ok' : 'warn', 'claude', onPath(['claude.exe', 'claude.cmd', 'claude']) ? 'claude instalado' : 'No se encuentra «claude» en el PATH', 'Hace falta para ejecutar agentes reales (no para crear el proyecto).');

  // Repo
  let repoLocal = '';
  if (!repo) {
    if (enlazar) add('bad', 'repo', 'Enlazar necesita un repo local', 'Indica la carpeta del repo o cambia a «clonar».');
    else { add('ok', 'repo', 'Repo nuevo y vacío', 'Se crea en target/ con un commit inicial.'); plan.push('Repo vacío en target/'); }
  } else if (repo.startsWith('-')) {
    add('bad', 'repo', 'Repo no válido', 'No puede empezar por «-».');
  } else if (URL_RX.test(repo)) {
    if (enlazar) add('bad', 'repo', 'No se puede enlazar una URL', 'Enlazar solo vale para una carpeta local; para una URL se clona.');
    else {
      const r = run('git', ['ls-remote', '--heads', repo], { timeout: 20000 });
      if (!r.ok) add('bad', 'repo', 'No se puede leer el repo remoto', r.out || 'Comprueba la URL y tu acceso.');
      else {
        add('ok', 'repo', 'Repo remoto accesible', repo);
        const ramas = r.out.split('\n').map(l => l.split('refs/heads/')[1]).filter(Boolean);
        if (ramas.includes(base)) add('ok', 'rama', `La rama base «${base}» existe`); else add('bad', 'rama', `No existe la rama base «${base}»`, `Ramas: ${ramas.slice(0, 8).join(', ') || 'ninguna'}.`);
        plan.push(`Clonar ${repo} en target/`);
      }
    }
  } else if (path.isAbsolute(repo) && isDir(repo)) {
    repoLocal = repo;
    const top = run('git', ['-C', repo, 'rev-parse', '--show-toplevel']);
    if (!top.ok || real(top.out) !== real(repo)) add('bad', 'repo', 'La carpeta no es la raíz de un repo git', top.ok ? `La raíz del repo es ${top.out}.` : top.out);
    else {
      add('ok', 'repo', 'Repo local válido', repo);
      const b = run('git', ['-C', repo, 'rev-parse', '--verify', '--quiet', `refs/heads/${base}`]);
      if (b.ok) add('ok', 'rama', `La rama base «${base}» existe`); else add('bad', 'rama', `No existe la rama base «${base}»`, 'Créala o indica la que usa el repo (p. ej. master, develop).');
      const dirty = run('git', ['-C', repo, 'status', '--porcelain']);
      if (dirty.ok && dirty.out) add(enlazar ? 'warn' : 'ok', 'limpio', enlazar ? 'El repo tiene cambios sin commitear' : 'El repo original tiene cambios sin commitear', enlazar ? 'La factory crea ramas y worktrees en este repo: conviene dejarlo limpio.' : 'No afecta: se trabaja sobre un clon dedicado.');
      plan.push(enlazar ? `target/ apunta a ${repo} (la factory crea ramas factory/* en él)` : `Clon dedicado de ${repo} en target/ (tu carpeta no se toca)`);
      if (!fs.existsSync(path.join(repo, 'package.json')) && /^npm\b/.test(testCmd)) add('warn', 'tests', 'El comando de tests usa npm y el repo no tiene package.json', 'Cambia el comando de tests al de tu stack.');
    }
  } else add('bad', 'repo', 'Ruta o URL de repo no válida', 'Indica una URL (https, ssh) o una carpeta local con ruta absoluta que exista.');

  // Bóveda
  if (!vault) { add('ok', 'boveda', 'Bóveda nueva desde la plantilla', 'Se crea con su propio git.'); plan.push('Bóveda nueva desde la plantilla'); }
  else if (!path.isAbsolute(vault) || !isDir(vault)) add('bad', 'boveda', 'La bóveda no existe', 'Indica la carpeta de la bóveda con ruta absoluta.');
  else {
    const rv = real(vault);
    const duenos = Object.entries(ctx.registry).filter(([, h]) => real(path.join(h, 'vault')) === rv).map(([n]) => n);
    const compartida = !!opts.sharedVault;
    if (duenos.length && !compartida) add('bad', 'boveda', `Esa bóveda ya la usa el proyecto «${duenos[0]}»`, 'Si es a propósito (dos repos, una bóveda), marca «Bóveda compartida».');
    else if (compartida && !duenos.length) add('bad', 'boveda', 'No hay ningún otro proyecto con esa bóveda', 'Desmarca «Bóveda compartida»: solo se usa para compartir una bóveda que ya tiene dueño.');
    else {
      if (duenos.length) {
        add('warn', 'compartida', `Bóveda compartida con: ${duenos.join(', ')}`, `Cada tarea llevará «proyecto: <nombre>»; las que no lo digan no se ejecutan en ninguno. Si ${duenos[0]} tiene tareas pendientes sin «proyecto:», se le anotan. No lances las dos factories a la vez.`);
        plan.push(`Compartir la bóveda con ${duenos.join(', ')} (tareas separadas por «proyecto:»)`);
      }
      const mds = (() => { let n = 0; const walk = (d, depth) => { if (depth > 4 || n > 500) return; let es = []; try { es = fs.readdirSync(d, { withFileTypes: true }); } catch { return; } for (const e of es) { if (e.name.startsWith('.')) continue; if (e.isDirectory()) walk(path.join(d, e.name), depth + 1); else if (e.name.endsWith('.md')) n++; } }; walk(vault, 0); return n; })();
      add('ok', 'boveda', 'Bóveda existente: se adopta', `${vault} · ${mds >= 500 ? '500+' : mds} notas. No se modifica nada de lo que ya hay.`);
      const falta = vaultFaltante(vault, ctx.required);
      if (falta.dirs.length || falta.files.length) {
        add('warn', 'estructura', `Faltan ${falta.dirs.length + falta.files.length} elemento(s) que la factory necesita`, `Se crearán: ${[...falta.dirs.map(d => d + '/'), ...falta.files].join(', ')}.`);
        plan.push(`Crear en la bóveda lo que falta (${falta.dirs.length} carpetas, ${falta.files.length} ficheros), sin tocar lo existente`);
      } else add('ok', 'estructura', 'La bóveda ya tiene toda la estructura', 'No se crea nada en ella.');
      if (falta.files.includes('03_Arquitectura_y_Codigo/CONVENCIONES.md')) add('warn', 'convenciones', 'No hay CONVENCIONES.md', 'Es el contexto base de los agentes: se crea la plantilla y conviene rellenarla (o ponerla al día con las reglas de ese proyecto).');
      plan.push('<carpeta>/vault apunta a tu bóveda (unión de directorio); la bóveda sigue en su sitio');
    }
  }

  // Tests y base
  if (!BRANCH_RX.test(base)) add('bad', 'rama', 'Nombre de rama base no válido');
  if (!testCmd || /['\r\n]/.test(testCmd) || testCmd.length > 200) add('bad', 'tests', 'Comando de tests no válido', 'Sin comillas simples ni saltos de línea, máximo 200 caracteres.');
  else if (opts.runTests) {
    if (!repoLocal) add('warn', 'tests', 'No se ejecutan los tests ahora', 'Solo se pueden probar si indicas un repo local (con una URL no hay copia todavía).');
    else {
      const t = run('cmd', ['/d', '/s', '/c', testCmd], { cwd: repoLocal, timeout: 120000 });
      add(t.ok ? 'ok' : 'warn', 'tests', t.ok ? 'Los tests pasan en el repo tal como está' : 'Los tests FALLAN en el repo tal como está', t.ok ? `Línea base: ${testCmd}` : `Si ya están en rojo, la factory no podrá distinguir un fallo suyo de uno previo. ${t.out}`);
    }
  } else add('ok', 'tests', `Comando de tests: ${testCmd}`, 'No se ha ejecutado (marca «Probar los tests» para comprobar la línea base).');

  const nivel = checks.some(c => c.nivel === 'bad') ? 'bad' : checks.some(c => c.nivel === 'warn') ? 'warn' : 'ok';
  return { ok: nivel !== 'bad', nivel, checks, plan, dir };
}

// Crea el proyecto con new-project.ps1 (el mismo script que se usa a mano). Devuelve una promesa con su salida.
export function createProject(opts, ctx) {
  const r = checkNew({ ...opts, runTests: false }, ctx);
  if (!r.ok) { const e = new Error('La comprobación tiene errores'); e.status = 409; e.checks = r; throw e; }
  const args = ['-NoProfile', '-File', path.join(ctx.engineDir, 'scripts', 'new-project.ps1'), '-Name', String(opts.name).trim(), '-Dir', r.dir,
    '-TestCmd', String(opts.testCmd || 'npm test').trim(), '-BaseBranch', String(opts.baseBranch || 'main').trim()];
  if (opts.repo) args.push('-TargetRepo', String(opts.repo).trim());
  if (opts.repoMode === 'enlazar') args.push('-LinkRepo');
  if (opts.vault) args.push('-Vault', String(opts.vault).trim());
  if (opts.sharedVault) args.push('-SharedVault');
  return new Promise((resolve, reject) => {
    execFile('powershell', args, { encoding: 'utf8', timeout: 180000, env: { ...process.env, FACTORY_REGISTRY: ctx.registryFile } }, (err, stdout, stderr) => {
      if (err) { const e = new Error(`new-project.ps1 falló: ${String(stderr || err.message).trim().split('\n').slice(0, 3).join(' ')}`); e.status = 500; return reject(e); }
      resolve({ nombre: String(opts.name).trim(), dir: r.dir, salida: stdout.trim() });
    });
  });
}
