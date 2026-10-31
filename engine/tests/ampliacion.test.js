// Ampliación del panel: títulos de documentos, FR/RF enlazables, rutas por unión, dudas del wiki, selector y modo foco.
// Uso: node --test --test-timeout=120000 engine/tests/ampliacion.test.js
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { docTitle, dudaInfo, frDetalle, rfDefsDeTexto, rfDefiniciones } from '../dashboard/status-lib.js';
import { resolver, resolverDuda, leer, MdError } from '../dashboard/mdstore.js';
import { designHTML, stageLabel, STAGE_OPEN } from '../dashboard/design.js';
import { fmChips, dudaHTML, wikiBodyHTML, WIKI_TABS } from '../dashboard/guide.js';
import { esDuda } from '../dashboard/documentos.js';
import { lineaRango } from '../dashboard/editor.js';
import { mdLink, mdRel } from '../dashboard/ui.js';

const codigo = f => { try { f(); return 0; } catch (e) { assert.ok(e instanceof MdError, e.message); return e.status; } };

test('docTitle: frontmatter titulo, luego H1, luego nombre', () => {
  assert.equal(docTitle('---\ntitulo: "Mi doc"\n---\n# Otro\n', 'x.md'), 'Mi doc');
  assert.equal(docTitle('\uFEFF# Arquitectura base\ntexto', 'TEC-01.md'), 'Arquitectura base');
  assert.equal(docTitle('sin cabecera', 'TEC-01.md'), 'TEC-01');
});

test('dudaInfo: título, descripción (primera línea de texto) y origen', () => {
  const d = dudaInfo('---\norigen: "[[reunion-01]]"\n---\n# ¿IVA incluido?\n\nNo está claro si el precio lleva IVA.\n', 'iva.md');
  assert.equal(d.titulo, '¿IVA incluido?');
  assert.match(d.descripcion, /^No está claro/);
  assert.match(d.origen, /reunion-01/);
});

test('frDetalle y rfDefsDeTexto: id, título corto y línea 1-based; sin título queda vacío', () => {
  const frs = frDetalle('# SPEC\n\n- **FR-001**: Login — La app DEBE dejar entrar\n- **FR-002**:\n- **FR-001**: repetido');
  assert.deepEqual(frs.map(f => [f.id, f.linea]), [['FR-001', 3], ['FR-002', 4]]);
  assert.equal(frs[0].titulo, 'Login');
  assert.equal(frs[1].titulo, '');
  const rfs = rfDefsDeTexto('# REQ\n- **RF-01**: Facturar — emitir facturas\n| RF-02 | Informe |\ntexto RF-03 suelto');
  assert.deepEqual(rfs.map(r => [r.id, r.linea]), [['RF-01', 2], ['RF-02', 3]]);
  assert.match(rfs[0].titulo, /Facturar/);
});

test('rfDefiniciones: busca en los REQ (no en la plantilla) y guarda md relativo', () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-rf-'));
  const dir = path.join(home, 'vault', '02_Requisitos_y_Consultoria');
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, 'REQ-F1-01-x.md'), '# REQ\n\n- **RF-07**: Exportar — CSV\n');
  fs.writeFileSync(path.join(dir, 'REQ-F1-01_PLANTILLA_REQUISITOS.md'), '- **RF-99**: plantilla\n');
  const defs = rfDefiniciones(home);
  assert.equal(defs.get('RF-07').md, '02_Requisitos_y_Consultoria/REQ-F1-01-x.md');
  assert.equal(defs.get('RF-07').linea, 3);
  assert.equal(defs.has('RF-99'), false);
  fs.rmSync(home, { recursive: true, force: true });
});

test('resolver: una ruta absoluta de la bóveda real (vault es unión) se traduce y no da «fuera de la bóveda»', t => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-jn-'));
  const real = path.join(tmp, 'boveda-real'), home = path.join(tmp, 'proyecto');
  fs.mkdirSync(path.join(real, 'wiki'), { recursive: true });
  fs.mkdirSync(home);
  fs.writeFileSync(path.join(real, 'wiki', 'a.md'), '# A\n');
  try { fs.symlinkSync(real, path.join(home, 'vault'), 'junction'); } catch (e) { t.skip(`sin uniones: ${e.code}`); return; }
  try {
    const r = resolver(home, path.join(fs.realpathSync.native(real), 'wiki', 'a.md'));
    assert.equal(r.rel, 'wiki/a.md');
    assert.equal(leer(home, path.join(real, 'wiki', 'a.md')).markdown, '# A\n');
    fs.writeFileSync(path.join(tmp, 'fuera.md'), 'x');
    assert.equal(codigo(() => resolver(home, path.join(tmp, 'fuera.md'))), 403);
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
});

test('resolverDuda: exige confirmación, solo revisar/*.md no bloqueadas, marca resuelta y la mueve', () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-duda-'));
  const rev = path.join(home, 'vault', 'revisar');
  fs.mkdirSync(path.join(home, 'vault', 'wiki'), { recursive: true });
  fs.mkdirSync(rev, { recursive: true });
  fs.writeFileSync(path.join(rev, 'iva.md'), '---\nestado: abierta\norigen: x\n---\n# IVA\n');
  fs.writeFileSync(path.join(rev, 'T-1-bloqueada.md'), '# B\n');
  fs.writeFileSync(path.join(home, 'vault', 'wiki', 'n.md'), '# N\n');
  assert.equal(codigo(() => resolverDuda(home, { ruta: 'revisar/iva.md' })), 400);
  assert.equal(codigo(() => resolverDuda(home, { ruta: 'revisar/T-1-bloqueada.md', confirmar: true })), 403);
  assert.equal(codigo(() => resolverDuda(home, { ruta: 'wiki/n.md', confirmar: true })), 403);
  assert.equal(codigo(() => resolverDuda(home, { ruta: '../x.md', confirmar: true })), 403);
  const r = resolverDuda(home, { ruta: 'revisar/iva.md', confirmar: true });
  assert.equal(r.ruta, 'revisar/resueltas/iva.md');
  assert.equal(fs.existsSync(path.join(rev, 'iva.md')), false);
  const txt = fs.readFileSync(path.join(rev, 'resueltas', 'iva.md'), 'utf8');
  assert.match(txt, /^estado: resuelta$/m);
  assert.doesNotMatch(txt, /abierta/);
  assert.match(txt, /^resuelta: \d{4}-\d{2}-\d{2}$/m);
  assert.match(txt, /origen: x/);
  fs.rmSync(home, { recursive: true, force: true });
});

const stages = (estados) => Object.fromEntries(['propuesta', 'wiki', 'requisitos', 'specs', 'arquitectura', 'backlog'].map((k, i) => [k, { estado: estados[i], resumen: k }]));
const diseno = extra => ({ fase: 'F1', fases: [{ codigo: 'F1', nombre: 'MVP' }], stages: stages(['ok', 'wip', 'empty', 'empty', 'empty', 'empty']), siguiente: 'requisitos',
  docs: { propuestas: [{ nombre: 'p.md', ruta: 'C:/x/vault/01_Comercial/p.md', rel: '01_Comercial/p.md', titulo: 'Propuesta X' }], inputs: [], reqs: [], specs: [], tec: [],
    wiki: { glosario: 0, temas: 2 }, dudas: 0 }, cola: { pendientes: 0, hechas: 0, bloqueadas: 0 }, handoff: [], ...extra });

test('Diseño: sin botones «Abrir», título clicable con ruta relativa, selector con estilo y etapas Siguiente/Bloqueada', () => {
  const d = diseno({ avisos: [{ tipo: 'fr', texto: 'SPEC-001 FR-002 sin título', ruta: '02_Requisitos_y_Consultoria/specs/SPEC-001.md' }] });
  const html = designHTML(d);
  assert.doesNotMatch(html, />\s*Abrir( en el editor)?\s*</);
  assert.match(html, /data-md="01_Comercial\/p\.md"[^>]*>Propuesta X</);
  assert.match(html, /class="psel fsel"/);
  assert.match(html, /data-stage="requisitos"/);
  assert.match(html, /is-next/);
  assert.match(html, /data-stage-go/);
  assert.match(html, /sin título/);
  assert.deepEqual(stageLabel(d, 'requisitos'), ['Siguiente', 'next']);
  assert.equal(stageLabel(d, 'specs')[1], 'blocked');
  assert.match(stageLabel(d, 'specs')[0], /^Bloqueada por /);
  assert.notEqual(stageLabel(d, 'propuesta')[0], 'Siguiente');
  assert.equal(STAGE_OPEN.requisitos, 'new:req');
  assert.equal(STAGE_OPEN.wiki, 'wiki');
});

test('Wiki: chips a 0 atenuados con «+», chip de dudas abre la pestaña Dudas', () => {
  const html = designHTML(diseno());
  assert.match(html, /chip dim[^"]*"[^>]*>[^<]*glosario|glosario[^<]*<\/[^>]+>\s*<button[^>]*data-act="wiki-new"[^>]*data-carpeta="wiki\/glosario"/i);
  assert.match(html, /data-act="wiki-new"[^>]*data-carpeta="wiki\/glosario"/);
  assert.doesNotMatch(html, /data-carpeta="wiki\/temas"/);
  assert.match(html, /data-wiki="dudas"/);
  assert.equal(WIKI_TABS.dudas, 'Dudas');
});

test('visor wiki: frontmatter en chips (fuentes clicables), dudas con resolver y carpeta vacía con «crear»', () => {
  const chips = fmChips([['tipo', 'tema'], ['fuentes', '[[reunion-01]], [[acta]]'], ['etiquetas', 'a, b']]);
  assert.match(chips, /data-wl="reunion-01"/);
  assert.match(chips, /data-wl="acta"/);
  assert.match(chips, /#a/);
  assert.match(chips, /tema/);
  assert.equal(fmChips([]), '');
  const d = dudaHTML({ rel: 'revisar/iva.md', titulo: 'IVA', descripcion: 'Precio <b>', origen: '' });
  assert.match(d, /data-wresolver="revisar\/iva\.md"/);
  assert.match(d, /Precio &lt;b&gt;/);
  assert.match(d, /sin origen/);
  assert.match(wikiBodyHTML({ paginas: [] }, 'dudas'), /No hay dudas/);
  assert.match(wikiBodyHTML({ paginas: [], carpeta: 'wiki/glosario' }, 'glosario'), /data-wnew="wiki\/glosario"/);
});

test('Documentos y editor: esDuda, salto a línea y enlace con data-linea', () => {
  assert.equal(esDuda('revisar/iva.md'), true);
  assert.equal(esDuda('revisar/T-1-bloqueada.md'), false);
  assert.equal(esDuda('revisar/resueltas/iva.md'), false);
  assert.equal(esDuda('wiki/a.md'), false);
  assert.deepEqual(lineaRango('a\nbb\nccc', 2), [2, 4, 2]);
  assert.deepEqual(lineaRango('a\nbb', 99), [2, 4, 2]);
  assert.deepEqual(lineaRango('a', 0), [0, 1, 1]);
  assert.equal(mdRel({ rel: 'wiki/a.md', ruta: 'C:/x/vault/wiki/a.md' }), 'wiki/a.md');
  const a = mdLink('FR-001 · Login', { rel: 'specs/S.md' }, 12);
  assert.match(a, /data-md="specs\/S\.md"/);
  assert.match(a, /data-linea="12"/);
  assert.match(a, /FR-001 · Login/);
});

test('plantillas y prompt de revisión piden título corto en FR y RF', () => {
  const t = p => fs.readFileSync(new URL('../../' + p, import.meta.url), 'utf8');
  const spec = t('template/vault/02_Requisitos_y_Consultoria/SPEC-01_PLANTILLA_ESPECIFICACIONES.md');
  assert.match(spec, /^- \*\*FR-001\*\*: \[Título corto\] — /m);
  assert.equal(frDetalle(spec).find(f => f.id === 'FR-001').titulo, '[Título corto]');
  assert.match(t('template/vault/02_Requisitos_y_Consultoria/REQ-F1-01_PLANTILLA_REQUISITOS.md'), /\*\*RF-NN\*\*: \[Título corto\]/);
  assert.match(t('template/vault/prompts/spec_revision.md'), /título corto/);
});
