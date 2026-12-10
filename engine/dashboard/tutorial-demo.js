// Proyecto «demo» del tutorial interactivo. No existe en la aplicación: el tutorial lo genera limpio al empezar
// (bóveda + repo de código con Git solo local) y lo borra al terminar. La simulación del motor escribe el mismo
// estado y los mismos logs que run.ps1, sin llamar a ninguna IA ni gastar cuota.
import fs from 'node:fs';
import path from 'node:path';
import { execFile } from 'node:child_process';

export const DEMO = 'demo';
export const MOTOR = ['tomar', 'build', 'review', 'build2', 'review2', 'gate', 'cierre'];
export class DemoError extends Error { constructor(status, msg) { super(msg); this.status = status; } }

const MARCA = ['.factory', 'tutorial-demo.json'];
const TASKS = ['vault', '03_Arquitectura_y_Codigo', 'tasks'];
const SPEC1 = '02_Requisitos_y_Consultoria/specs/SPEC-001-anadir-productos.md';
const SPEC2 = '02_Requisitos_y_Consultoria/specs/SPEC-002-quitar-productos.md';

// Procesos asíncronos: Git y los tests del demo no deben bloquear el servidor mientras corren
const run = (file, args, opts) => new Promise((resolve, reject) => {
  execFile(file, args, { encoding: 'utf8', windowsHide: true, maxBuffer: 8 * 1024 * 1024, ...opts }, (err, stdout, stderr) => {
    if (err) { err.stdout = stdout; err.stderr = stderr; reject(err); } else resolve(String(stdout));
  });
});
const git = async (cwd, ...args) => (await run('git', ['-c', 'user.name=factory', '-c', 'user.email=factory@local', '-c', 'commit.gpgsign=false', '-c', 'core.autocrlf=false', ...args], { cwd, timeout: 30000 })).trim();
// Una sola operación del demo a la vez (doble clic, reintentos o varias ventanas): las demás reciben 409
let ocupado = '';
async function exclusivo(que, fn) {
  if (ocupado) throw new DemoError(409, `El demo está ocupado (${ocupado}); espera a que termine`);
  ocupado = que;
  try { return await fn(); } finally { ocupado = ''; }
}
export const ocupacion = () => ocupado;
const write = (file, text) => { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text, 'utf8'); };
const readJson = file => { try { return JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '')); } catch { return null; } };
const same = (a, b) => path.resolve(a).toLowerCase() === path.resolve(b).toLowerCase();
const stamp = d => `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}-${String(d.getHours()).padStart(2, '0')}${String(d.getMinutes()).padStart(2, '0')}${String(d.getSeconds()).padStart(2, '0')}`;
const hoy = () => new Date().toISOString().slice(0, 10);

export const demoDir = projectsRoot => path.join(projectsRoot, DEMO);
export const esDemo = dir => { try { return fs.statSync(path.join(dir, ...MARCA)).isFile(); } catch { return false; } };

function leerRegistro(registryFile) { return readJson(registryFile) || {}; }
function guardarRegistro(registryFile, reg) { fs.mkdirSync(path.dirname(registryFile), { recursive: true }); fs.writeFileSync(registryFile, JSON.stringify(reg, null, 4) + '\n', 'utf8'); }
// Solo se quita la entrada «demo» si apunta a la carpeta del tutorial (o si se pide expresamente para cualquier ruta)
export function desregistrar(registryFile, dir, cualquiera = false) {
  const reg = leerRegistro(registryFile);
  if (!Object.hasOwn(reg, DEMO) || (!cualquiera && !same(reg[DEMO], dir))) return false;
  delete reg[DEMO]; guardarRegistro(registryFile, reg); return true;
}
// Nunca se borra nada que contenga uniones o enlaces: podrían apuntar a una bóveda o un repo reales
function sinEnlaces(dir) {
  const pend = [dir];
  while (pend.length) {
    const d = pend.pop();
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (fs.lstatSync(p).isSymbolicLink()) return false;
      if (e.isDirectory()) pend.push(p);
    }
  }
  return true;
}

const FIXTURE = {
  '00_STATUS_CLIENTE.md': `# 📊 Panel de Control y Estado: Lista de compras (demo del tutorial)

**Tipo:** proyecto propio · **Última actualización:** ${hoy()}
**Propuesta:** [[PROP-01-Lista-de-compras]] · **Requisitos:** [[REQ-F1-01-Lista-de-compras-Requisitos]] · **Principios:** [[PRINCIPIOS]] · **Bitácora:** [[BITACORA]]
**Repo de código:** solo local (target/ del demo)

## Objetivos
* **OBJ-1:** Una lista de compras sencilla para practicar el flujo de la factory.

## Fases
| Fase | Responsable | Estado | Progreso | Horas | Fecha |
| :--- | :--- | :---: | :--- | :--- | :--- |
| F1 · Lista básica | Tú | ⏳ | ░░░░░░░░░░ (0%) | 0h / 4h | Sin fecha |
| F2 · Compartir | Tú | ⏳ | ░░░░░░░░░░ (0%) | 0h / 3h | Sin fecha |

## Próximos pasos
- [ ] Revisar la propuesta y aprobar las specs de F1.

## Riesgos y dudas
- Ver \`revisar/\`.
`,
  '01_Comercial_y_Propuestas/PROP-01-Lista-de-compras.md': `# PROP-01 · Lista de compras

**Cliente:** demo del tutorial · **Fecha:** ${hoy()}

## Qué se propone
Una pequeña librería para gestionar una lista de compras.

## Alcance
- **F1 · Lista básica:** añadir productos con cantidad y quitarlos.
- **F2 · Compartir:** exportar la lista como texto para enviarla.

## Fuera de alcance
Usuarios, sincronización y precios.
`,
  '02_Requisitos_y_Consultoria/inputs_cliente/2026-01-01_notas-reunion.md': `# Notas de la reunión con el cliente

- Quiere una lista de compras sencilla: añadir y quitar productos con cantidad.
- Se comentó (sin decidir) si se podrían restar productos con cantidades negativas.
`,
  'wiki/contexto/lista-de-compras.md': `# Contexto: lista de compras

Los productos repetidos se suman: añadir «leche» dos veces deja una sola línea con la cantidad total.
Ver [[PROP-01-Lista-de-compras]].
`,
  'wiki/temas/cantidades.md': `# Cantidades

Una cantidad es un número entero. Ver la duda abierta en revisar/ sobre las cantidades negativas.
`,
  'revisar/duda-cantidades-negativas.md': `---
origen: wiki/temas/cantidades.md
---
# ¿Se admiten cantidades negativas?

La reunión dice «restar productos con cantidades negativas», pero la propuesta habla solo de quitar. Decisión propuesta: rechazar las cantidades negativas y usar «quitar».
`,
  '02_Requisitos_y_Consultoria/REQ-F1-01-Lista-de-compras-Requisitos.md': `# REQ-F1-01 · Requisitos de la lista básica

**Fase**: F1
**Propuesta**: [[PROP-01-Lista-de-compras]]

## Requisitos funcionales
- **RF-01**: Añadir un producto con su cantidad. Un nombre vacío o una cantidad no positiva se rechazan.
- **RF-02**: Quitar un producto de la lista por su nombre.
`,
  [SPEC1]: `# SPEC-001 · Añadir productos

**Creada**: ${hoy()} · **Revisada**: ${hoy()}
**Estado**: Aprobada (${hoy()})
**Fase**: F1 · Lista básica
**Depende de**: nada
**Requisito**: RF-01
**Origen**: Demo del tutorial

## Requisitos

### Requisitos funcionales

- **FR-001**: Añadir producto: \`anadirProducto(lista, nombre, cantidad)\` DEBE devolver una lista nueva con el producto.
- **FR-002**: Sumar repetidos: si el producto ya existe, DEBE sumar la cantidad.
- **FR-003**: Validar: un nombre vacío o una cantidad no entera o menor que 1 DEBE lanzar un error.

## Criterios de éxito

- **SC-001**: Tests en verde para los tres requisitos.
`,
  [SPEC2]: `# SPEC-002 · Quitar productos

**Creada**: ${hoy()}
**Estado**: Borrador
**Fase**: F1 · Lista básica
**Depende de**: SPEC-001
**Requisito**: RF-02
**Origen**: Demo del tutorial

## Requisitos

### Requisitos funcionales

- **FR-001**: Quitar producto: \`quitarProducto(lista, nombre)\` DEBE devolver una lista nueva sin ese producto.
- **FR-002**: Producto inexistente: quitar un producto que no está DEBE dejar la lista igual.

## Criterios de éxito

- **SC-001**: Tests en verde para los dos requisitos.
`,
  '03_Arquitectura_y_Codigo/TEC-01-Lista-de-compras.md': `# TEC-01 · Arquitectura y backlog de la lista de compras

Módulo puro en \`src/lista.js\`, sin dependencias. Tests con \`node --test\`.

## Backlog

### F1 · Lista básica

| ID | Tarea | Etiquetas | Horas | Depende de | Spec / RF | Entorno | Hecho cuando |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| T-001 | Añadir productos a la lista | feature | 2 | — | SPEC-001 / RF-01 | auto | Tests de añadir en verde |
| T-002 | Quitar productos de la lista | feature | 2 | T-001 | SPEC-002 / RF-02 | auto | Tests de quitar en verde |

### F2 · Compartir

| ID | Tarea | Etiquetas | Horas | Depende de | Spec / RF | Entorno | Hecho cuando |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| T-003 | Exportar la lista como texto | feature | 3 | T-002 | — | auto | Tests de exportar en verde |
`,
};

const LISTA0 = `// Lista de compras: un array de { nombre, cantidad }. Las funciones no modifican la lista recibida.
export const crearLista = () => [];
`;
const TEST0 = `import test from 'node:test';
import assert from 'node:assert/strict';
import { crearLista } from '../src/lista.js';

test('una lista nueva está vacía', () => { assert.deepEqual(crearLista(), []); });
`;
const LISTA1 = `${LISTA0}
export function anadirProducto(lista, nombre, cantidad) {
  if (!String(nombre || '').trim()) throw new Error('El nombre no puede estar vacío');
  const i = lista.findIndex(p => p.nombre === nombre);
  if (i < 0) return [...lista, { nombre, cantidad }];
  return lista.map((p, j) => j === i ? { ...p, cantidad: p.cantidad + cantidad } : p);
}
`;
const LISTA2 = LISTA1.replace("throw new Error('El nombre no puede estar vacío');", "throw new Error('El nombre no puede estar vacío');\n  if (!Number.isInteger(cantidad) || cantidad < 1) throw new Error('La cantidad debe ser un entero positivo');");
const TEST1 = `${TEST0.replace("import { crearLista }", "import { crearLista, anadirProducto }")}
test('añade un producto', () => { assert.deepEqual(anadirProducto([], 'leche', 2), [{ nombre: 'leche', cantidad: 2 }]); });
test('suma los repetidos', () => { assert.equal(anadirProducto(anadirProducto([], 'pan', 1), 'pan', 2)[0].cantidad, 3); });
test('rechaza un nombre vacío', () => { assert.throws(() => anadirProducto([], ' ', 1)); });
`;
const TEST2 = `${TEST1}test('rechaza cantidades no positivas', () => { assert.throws(() => anadirProducto([], 'pan', -1)); assert.throws(() => anadirProducto([], 'pan', 0)); });
`;

function chatSembrado(home) {
  const ts = new Date().toISOString();
  const nuevo = FIXTURE['wiki/temas/cantidades.md'].replace('Una cantidad es un número entero.', 'Una cantidad es un número entero mayor que cero; las negativas se rechazan (usa «quitar»).');
  const lineas = [
    { rol: 'usuario', texto: '¿Qué dice la bóveda sobre las cantidades? Propón cómo dejarlo claro en la wiki.', ts },
    { rol: 'asistente', texto: `La propuesta solo habla de quitar productos y la duda de revisar/ propone rechazar las negativas. Te propongo dejarlo escrito en la nota de cantidades:\n<<<CAMBIO wiki/temas/cantidades.md>>>\n${nuevo}<<<FIN>>>`, ts },
  ];
  write(path.join(home, '.factory', 'chat', 'tutorialdemo.jsonl'), lineas.map(l => JSON.stringify(l)).join('\n') + '\n');
}

// Crea (o regenera) el demo. Si hay una carpeta «demo» que no creó el tutorial, no se borra: se aparta como respaldo.
export const crear = ctx => exclusivo('generando', () => crearDemo(ctx));
async function crearDemo({ root, projectsRoot, registryFile, forget = async () => {} }) {
  const dir = demoDir(projectsRoot);
  let respaldo = '';
  if (fs.existsSync(dir)) {
    if (esDemo(dir)) await borrarCarpeta(dir, forget);
    else {
      respaldo = path.join(projectsRoot, `demo.respaldo-${stamp(new Date())}`);
      await forget(dir);
      fs.renameSync(dir, respaldo);
    }
  }
  desregistrar(registryFile, dir, true);
  try {
    const vault = path.join(dir, 'vault'), target = path.join(dir, 'target');
    fs.mkdirSync(path.join(dir, '.factory', 'logs'), { recursive: true });
    fs.cpSync(path.join(root, 'template', 'vault'), vault, { recursive: true });
    for (const [rel, text] of Object.entries(FIXTURE)) write(path.join(vault, ...rel.split('/')), text);
    const cfg = fs.readFileSync(path.join(root, 'template', 'factory.psd1'), 'utf8').replace("ProjectName     = ''", `ProjectName     = '${DEMO}'`);
    write(path.join(dir, 'factory.psd1'), cfg);
    await git(vault, 'init', '-q', '-b', 'main'); await git(vault, 'add', '-A'); await git(vault, 'commit', '-qm', 'Bóveda del demo del tutorial');
    write(path.join(target, 'package.json'), JSON.stringify({ name: 'lista-de-compras-demo', private: true, type: 'module', scripts: { test: 'node --test' } }, null, 2) + '\n');
    write(path.join(target, 'src', 'lista.js'), LISTA0);
    write(path.join(target, 'test', 'lista.test.js'), TEST0);
    await git(target, 'init', '-q', '-b', 'main'); await git(target, 'add', '-A'); await git(target, 'commit', '-qm', 'Repo inicial del demo');
    chatSembrado(dir);
    write(path.join(dir, ...MARCA), JSON.stringify({ version: 1, creado: new Date().toISOString(), motor: 0 }, null, 2));
  } catch (e) {
    try { fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 }); } catch { /* carpeta recién creada; se informa del error original */ }
    throw new DemoError(500, `No se pudo generar el demo: ${String(e.stderr || e.message).trim().split('\n')[0]}`);
  }
  const reg = leerRegistro(registryFile); reg[DEMO] = dir; guardarRegistro(registryFile, reg);
  return { proyecto: DEMO, dir, respaldo };
}

async function borrarCarpeta(dir, forget) {
  if (!esDemo(dir)) throw new DemoError(409, 'La carpeta «demo» no la creó el tutorial: no se borra');
  if (!sinEnlaces(dir)) throw new DemoError(409, 'El demo contiene uniones o enlaces: bórralo a mano con «rmdir /s /q» tras revisarlo');
  await forget(dir);
  fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
}

export const borrar = ctx => exclusivo('borrando', () => borrarDemo(ctx));
async function borrarDemo({ projectsRoot, registryFile, forget = async () => {} }) {
  const dir = demoDir(projectsRoot);
  const existia = fs.existsSync(dir);
  if (existia) await borrarCarpeta(dir, forget);
  desregistrar(registryFile, dir);
  return { borrado: existia };
}

// ---------- Simulación del motor (sin IA) ----------
function log(home, agent, text) {
  const dir = path.join(home, '.factory', 'logs');
  fs.mkdirSync(dir, { recursive: true });
  let t = Date.now(), f;
  do { f = path.join(dir, `${stamp(new Date(t))}-${agent}.log`); t += 1000; } while (fs.existsSync(f));
  const cabecera = `[modelo: simulado · prompt: ${agent} · demo del tutorial, sin IA]\n`;
  fs.writeFileSync(f, cabecera + text.trim() + '\n', 'utf8');
}
const estadoFile = home => path.join(home, '.factory', 'state.json');
const leerEstado = home => readJson(estadoFile(home));
const escribirEstado = (home, s) => write(estadoFile(home), JSON.stringify(s, null, 2));
const tarea = (home, k, id) => {
  const d = path.join(home, ...TASKS, k);
  try { const f = fs.readdirSync(d).find(x => x.startsWith(`${id}-`) && x.endsWith('.md')); return f ? path.join(d, f) : ''; } catch { return ''; }
};
const specAprobada = (home, rel) => { try { return /^\*\*Estado\*\*:\s*(Aprobada|Implementada)/m.test(fs.readFileSync(path.join(home, 'vault', ...rel.split('/')), 'utf8')); } catch { return false; } };

const PASOS = {
  tomar(home) {
    const t = tarea(home, 'pending', 'T-001');
    if (!t) throw new DemoError(409, 'T-001 no está en la cola: envíala antes desde Diseño → Enviar a Desarrollo');
    escribirEstado(home, { task: t, id: 'T-001', declaredRisk: 'bajo', round: 0, nextStage: 'build', status: 'en curso', spec: SPEC1, specSource: 'diseño' });
    return 'El motor toma T-001. Su spec (SPEC-001) ya está aprobada en Diseño, así que se salta el spec_writer.';
  },
  async build(home, s) {
    const target = path.join(home, 'target');
    await git(target, 'checkout', '-q', '-b', 'factory/T-001');
    write(path.join(target, 'src', 'lista.js'), LISTA1); write(path.join(target, 'test', 'lista.test.js'), TEST1);
    await git(target, 'add', '-A'); await git(target, 'commit', '-qm', 'T-001: añadir productos a la lista');
    log(home, 'builder', `## T-001 · Añadir productos\nAñado \`anadirProducto(lista, nombre, cantidad)\` en src/lista.js y tres tests.\n\nFICHEROS: src/lista.js, test/lista.test.js\nRESULTADO: LISTO`);
    escribirEstado(home, { ...s, nextStage: 'review' });
    return 'El builder escribe el código y los tests en la rama factory/T-001.';
  },
  review(home, s) {
    log(home, 'reviewer', `## Revisión de T-001 (SPEC-001)\n**Diff revisado**: src/lista.js y test/lista.test.js.\n- FR-001 y FR-002: cumplen.\n- **FR-003**: no se validan las cantidades: \`anadirProducto([], 'pan', -1)\` se acepta.\n\n**Fallos**: falta rechazar cantidades no enteras o menores que 1, con su test.\n\nVEREDICTO: FALLOS\nRIESGO: bajo`);
    escribirEstado(home, { ...s, nextStage: 'build', round: 1 });
    return 'El reviewer encuentra un fallo (FR-003) y la tarea vuelve al builder: vuelta 1.';
  },
  async build2(home, s) {
    const target = path.join(home, 'target');
    write(path.join(target, 'src', 'lista.js'), LISTA2); write(path.join(target, 'test', 'lista.test.js'), TEST2);
    await git(target, 'add', '-A'); await git(target, 'commit', '-qm', 'T-001: validar las cantidades');
    log(home, 'builder', `## T-001 · Corrección (vuelta 1)\nValido que la cantidad sea un entero positivo y añado su test.\n\nFICHEROS: src/lista.js, test/lista.test.js\nRESULTADO: LISTO`);
    escribirEstado(home, { ...s, nextStage: 'review' });
    return 'El builder corrige el fallo con su test.';
  },
  review2(home, s) {
    log(home, 'reviewer', `## Revisión de T-001 (SPEC-001), vuelta 1\n- FR-001, FR-002 y FR-003: cumplen; SC-001 cubierto por los tests.\n\n**Fallos**: ninguno.\n\nVEREDICTO: OK\nRIESGO: bajo`);
    escribirEstado(home, { ...s, nextStage: 'gate' });
    return 'El reviewer da el visto bueno: riesgo bajo.';
  },
  async gate(home, s) {
    let out = '', ok = true;
    const env = { ...process.env }; delete env.NODE_TEST_CONTEXT; delete env.NODE_OPTIONS;
    try { out = await run(process.execPath, ['--test', '--test-reporter=spec'], { cwd: path.join(home, 'target'), env, timeout: 60000 }); }
    catch (e) { ok = false; out = String(e.stdout || '') + String(e.stderr || ''); }
    write(path.join(home, '.factory', 'logs', 'T-001-tests.log'), `$ npm test\n${out}`);
    if (!ok) throw new DemoError(500, 'Los tests del demo fallan; regenera el demo');
    escribirEstado(home, { ...s, nextStage: 'finish' });
    return 'Los tests pasan de verdad (node --test en el repo del demo).';
  },
  async cierre(home) {
    const target = path.join(home, 'target');
    await git(target, 'checkout', '-q', 'main');
    await git(target, 'merge', '-q', '--no-ff', 'factory/T-001', '-m', 'Fusión local de T-001 (riesgo bajo)');
    await git(target, 'branch', '-q', '-d', 'factory/T-001');
    const t = tarea(home, 'pending', 'T-001');
    if (t) {
      const done = path.join(home, ...TASKS, 'done', path.basename(t));
      fs.mkdirSync(path.dirname(done), { recursive: true });
      fs.writeFileSync(done, fs.readFileSync(t, 'utf8').replace(/^estado:.*$/m, 'estado: hecha'), 'utf8'); fs.rmSync(t);
    }
    const bit = path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'BITACORA.md');
    try { fs.appendFileSync(bit, `\n- ${hoy()} · T-001 cerrada en el demo del tutorial: review OK, tests en verde, fusión local (riesgo bajo).\n`, 'utf8'); } catch { /* opcional */ }
    fs.rmSync(estadoFile(home), { force: true });
    return 'Riesgo bajo: la rama se fusiona en main localmente y T-001 pasa a hechas.';
  },
};

export const simular = (home, etapa) => exclusivo('simulando el motor', () => simularEtapa(home, etapa));
async function simularEtapa(home, etapa) {
  if (!esDemo(home)) throw new DemoError(403, 'La simulación solo funciona en el demo del tutorial');
  const marcaFile = path.join(home, ...MARCA), marca = readJson(marcaFile) || { version: 1, motor: 0 };
  const s = leerEstado(home);
  if (etapa === 'pausa') {
    if (s) throw new DemoError(409, 'El motor está trabajando: termina antes la simulación de T-001');
    const t = tarea(home, 'pending', 'T-002');
    if (!t) throw new DemoError(409, 'T-002 no está en la cola: envíala antes desde Diseño → Enviar a Desarrollo');
    escribirEstado(home, { task: t, id: 'T-002', declaredRisk: 'bajo', round: 0, nextStage: 'build', status: 'pausada', pauseReason: 'cuota', pauseDetail: 'límite de uso del proveedor alcanzado (simulado)', spec: SPEC2, specSource: specAprobada(home, SPEC2) ? 'diseño' : '' });
    return { etapa, mensaje: 'El motor se ha pausado en T-002 por cuota (simulado).' };
  }
  if (etapa === 'reanudar') {
    if (s?.status !== 'pausada') throw new DemoError(409, 'No hay ninguna pausa que reanudar');
    escribirEstado(home, { ...s, status: 'en curso', resumed: true, pauseReason: undefined, pauseDetail: undefined });
    return { etapa, mensaje: 'T-002 reanudada: sigue en la fase «build» donde se pausó. En un proyecto real comprobarías la cuota y relanzarías run.ps1.' };
  }
  if (etapa === 'todo') {
    const m0 = readJson(marcaFile)?.motor ?? 0;
    if (m0 >= MOTOR.length) throw new DemoError(409, 'T-001 ya está cerrada');
    let r;
    for (let k = m0; k < MOTOR.length; k++) r = await simularEtapa(home, 'siguiente');
    return { ...r, etapa: 'todo', mensaje: 'Simuladas todas las etapas hasta el cierre de T-001.' };
  }
  if (etapa !== 'siguiente') throw new DemoError(400, 'Etapa desconocida');
  const i = Number.isInteger(marca.motor) ? marca.motor : 0;
  if (i >= MOTOR.length) throw new DemoError(409, 'T-001 ya está cerrada');
  if (i > 0 && s?.id !== 'T-001') throw new DemoError(409, 'El estado del motor del demo no coincide; regenera el demo');
  let mensaje;
  try { mensaje = await PASOS[MOTOR[i]](home, s); }
  catch (e) { if (e instanceof DemoError) throw e; throw new DemoError(500, `La etapa «${MOTOR[i]}» falló: ${String(e.stderr || e.message).trim().split('\n')[0]}. Regenera el demo`); }
  write(marcaFile, JSON.stringify({ ...marca, motor: i + 1 }, null, 2));
  return { etapa: MOTOR[i], mensaje, fin: i + 1 >= MOTOR.length };
}
