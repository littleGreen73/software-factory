// Editor único: todo .md de la bóveda se abre en la vista Documentos (pestañas, Editar/Dividido/Leer…), nunca en el diálogo antiguo.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const dir = fileURLToPath(new URL('../dashboard/', import.meta.url));
const src = f => fs.readFileSync(path.join(dir, f), 'utf8');

// DOM mínimo para importar los módulos del panel sin navegador
globalThis.document ??= { getElementById: () => null, querySelector: () => null, querySelectorAll: () => [], addEventListener: () => {}, documentElement: { dataset: {} } };
globalThis.localStorage ??= { getItem: () => null, setItem: () => {}, removeItem: () => {} };

const { bindEditor, openEditor, setAbridor, destinoMd } = await import('../dashboard/editor.js');

function fakeDoc() {
  const ls = [];
  return { addEventListener: (t, fn) => ls.push(fn), click(target) { const e = { target, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; } }; ls.forEach(fn => fn(e)); return e; } };
}
const el = (dataset, padre = null) => ({ dataset, closest: sel => (sel === '[data-md]' && 'md' in dataset ? el(dataset) : padre) });

test('no queda el editor antiguo: sin diálogo, textarea ni Guardar/Cerrar propios', () => {
  const e = src('editor.js');
  for (const x of ['dialog', 'textarea', 'showModal', 'me-ta', 'me-save', 'me-close', 'mded', '/api/md/guardar', '/api/md/crear', 'lineaRango']) assert.ok(!e.includes(x), `editor.js no debe contener «${x}»`);
  const css = fs.readdirSync(dir).filter(f => f.endsWith('.css')).map(src).join('\n');
  assert.doesNotMatch(css, /\.mded/);
});

test('cada data-md (con o sin línea) llega al mismo abridor con el proyecto actual', async () => {
  const llamadas = [], doc = fakeDoc();
  bindEditor(() => 'demo', async (...a) => { llamadas.push(a); }, doc);
  // Fichas/tarjetas: título clicable · REQ/FR/RF: con data-linea · Wiki: «Editar» · Dudas · backlinks: un hijo dentro del botón
  const ev = doc.click(el({ md: 'specs/SPEC-001.md' }));
  doc.click(el({ md: 'requisitos/REQ-F1-01.md', linea: '42' }));
  doc.click(el({ md: 'specs/SPEC-001.md', linea: '18' })); // FR
  doc.click(el({ md: 'requisitos/REQ-F1-02.md', linea: '9' })); // RF
  doc.click(el({ md: 'wiki/conceptos/x.md' }));
  doc.click(el({ md: 'revisar/duda-1.md' }));
  doc.click({ dataset: {}, closest: () => el({ md: 'wiki/a.md', linea: '7' }) });
  doc.click({ dataset: {}, closest: () => null });
  assert.ok(ev.defaultPrevented);
  assert.deepEqual(llamadas, [['demo', 'specs/SPEC-001.md', 0], ['demo', 'requisitos/REQ-F1-01.md', 42], ['demo', 'specs/SPEC-001.md', 18], ['demo', 'requisitos/REQ-F1-02.md', 9], ['demo', 'wiki/conceptos/x.md', 0], ['demo', 'revisar/duda-1.md', 0], ['demo', 'wiki/a.md', 7]]);
  assert.deepEqual(destinoMd(el({ md: 'x.md', linea: 'zz' })), { ruta: 'x.md', linea: 0 });
});

test('las notas nuevas del wiki y de Diseño usan el mismo punto de entrada', async () => {
  const llamadas = []; setAbridor(async (...a) => llamadas.push(a));
  await openEditor('demo', 'wiki/nueva.md', 1);
  assert.deepEqual(llamadas, [['demo', 'wiki/nueva.md', 1]]);
  assert.match(src('guide.js'), /openEditor\(wikiProject, r\.ruta, 1\)/);
  assert.match(src('design.js'), /openEditor\(ctx\(\)\.project, r\.ruta, 1\)/);
});

test('app.js conecta data-md con la vista Documentos (cierra ficha y panel, activa la pestaña y salta a línea)', () => {
  const a = src('app.js');
  assert.match(a, /bindEditor\(\(\) => sel, abrirEnDocumentos\)/);
  const f = a.slice(a.indexOf('async function abrirEnDocumentos'), a.indexOf('bindEditor(() => sel, abrirEnDocumentos)'));
  for (const x of ['closeFicha()', 'closePanel()', "irA('documentos')", 'abrirDocumento(ruta, linea, sel)']) assert.ok(f.includes(x), `falta ${x}`);
});

test('abrirDocumento abre una pestaña por documento, la reutiliza y cambia de proyecto si hace falta', async () => {
  const pedidas = [];
  globalThis.fetch = async url => { pedidas.push(String(url)); const ruta = new URL(String(url), 'http://x').searchParams.get('ruta'); return { ok: true, status: 200, json: async () => ({ ruta, markdown: '# t\nlinea', version: 'v1', ficheros: [], backlinks: [], nextOffset: null }) }; };
  const { abrirDocumento, hayCambiosSinGuardar } = await import('../dashboard/documentos.js');
  await abrirDocumento('specs/SPEC-001.md', 2, 'demo');
  await abrirDocumento('specs/SPEC-001.md', 1, 'demo');
  const docs = pedidas.filter(u => /\/api\/md\?/.test(u));
  assert.equal(docs.length, 1, 'la segunda vez reutiliza la pestaña');
  assert.match(docs[0], /project=demo&ruta=specs%2FSPEC-001\.md/);
  await abrirDocumento('specs/SPEC-001.md', 0, 'otro');
  assert.match(pedidas.filter(u => /\/api\/md\?/.test(u)).at(-1), /project=otro/);
  assert.equal(hayCambiosSinGuardar(), false);
});
