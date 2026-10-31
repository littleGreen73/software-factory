import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { performance } from 'node:perf_hooks';
import { DocumentIndex } from '../dashboard/document-index.js';
import { createIndexService } from '../dashboard/index-service.js';
import * as md from '../dashboard/mdstore.js';
import { traceability, objetos, technicalAudit } from '../dashboard/status-lib.js';

function fixture(t) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-index-'));
  fs.mkdirSync(path.join(home, 'vault'), { recursive: true });
  return home;
}
const put = (home, ruta, text) => {
  const f = path.join(home, 'vault', ruta);
  fs.mkdirSync(path.dirname(f), { recursive: true });
  fs.writeFileSync(f, text);
};

test('more than 600 documents and deep folders: paginated, searchable, rebuildable', t => {
  const home = fixture(t);
  for (let i = 0; i < 720; i++) put(home, `nota-${String(i).padStart(4, '0')}.md`, `# Nota ${i}\nFactura [[destino]]`);
  put(home, 'a/b/c/d/e/f/g/h/destino.md', '# Destino\n');
  let index = new DocumentIndex(home);
  t.after(() => { index.close(); fs.rmSync(home, { recursive: true, force: true }); });
  const start = performance.now(), info = index.sync(), syncMs = performance.now() - start;
  assert.equal(info.total, 721);
  const all = [];
  for (let offset = 0; offset !== null;) {
    const r = index.list(offset, 113); all.push(...r.ficheros); offset = r.nextOffset;
  }
  assert.equal(all.length, 721); assert.equal(new Set(all).size, 721);
  assert.ok(all.includes('a/b/c/d/e/f/g/h/destino.md'));
  assert.equal(index.search('Factura', 700, 50).resultados.length, 20);
  assert.equal(index.search('Factura').total, 720);
  assert.equal(index.backlinks('a/b/c/d/e/f/g/h/destino.md', 700, 50).ficheros.length, 20);
  const queryStart = performance.now();
  for (let i = 0; i < 20; i++) index.search('Factura', 0, 50);
  const indexMs = performance.now() - queryStart;
  const scanStart = performance.now();
  for (let i = 0; i < 20; i++) md.buscar(home, 'Factura');
  t.diagnostic(JSON.stringify({ documents: 721, syncMs, indexed20QueriesMs: indexMs, scan20QueriesMs: performance.now() - scanStart }));
  const before = index.search('Factura').total;
  index.close();
  fs.unlinkSync(path.join(home, '.factory', 'documents.sqlite'));
  index = new DocumentIndex(home); index.sync();
  assert.equal(index.search('Factura').total, before);
});

test('external edits, moves, deletion, ambiguous wiki names, Unicode and literal FTS input', t => {
  const home = fixture(t), index = new DocumentIndex(home);
  t.after(() => { index.close(); fs.rmSync(home, { recursive: true, force: true }); });
  put(home, 'ÁRBOL.md', '# ÁRBOL\nInformación útil [[tema]] [[docs/tema]]');
  put(home, 'docs/tema.md', '# uno'); put(home, 'otro/tema.md', '# dos');
  index.sync();
  assert.equal(index.search('información').total, 1);
  assert.equal(index.search('árbol').total, 1);
  assert.equal(index.search('OR " : *').total, 0);
  assert.equal(index.resolveWiki('tema').ruta, null);
  assert.equal(index.resolveWiki('docs/tema').ruta, 'docs/tema.md');
  assert.deepEqual(index.backlinks('docs/tema.md').ficheros, ['ÁRBOL.md']);
  assert.deepEqual(index.backlinks('otro/tema.md').ficheros, []);
  put(home, 'ÁRBOL.md', '# Cambiado sin enlaces');
  fs.renameSync(path.join(home, 'vault', 'docs', 'tema.md'), path.join(home, 'vault', 'movido.md'));
  fs.unlinkSync(path.join(home, 'vault', 'otro', 'tema.md'));
  index.sync();
  assert.equal(index.search('información').total, 0);
  assert.equal(index.list().total, 2);
  assert.deepEqual(index.backlinks('movido.md').ficheros, []);
  assert.throws(() => index.backlinks('../fuera.md'), e => e.status === 403);
  assert.throws(() => index.list(-1), e => e.status === 400);
  assert.throws(() => index.search('nota', 0, 999), e => e.status === 400);
});

test('large files are visible, reported and not loaded into searchable text', t => {
  const home = fixture(t), index = new DocumentIndex(home);
  t.after(() => { index.close(); fs.rmSync(home, { recursive: true, force: true }); });
  put(home, 'enorme.md', 'a'.repeat(md.MAX_MD + 1));
  assert.equal(index.sync().excluded, 1);
  assert.deepEqual(index.list().ficheros, ['enorme.md']);
  assert.equal(index.search('aaa').total, 0);
});

test('worker service isolates projects and releases all connections', async t => {
  const home = fixture(t), other = fixture(t), service = createIndexService();
  put(home, 'uno.md', '# Uno'); put(other, 'dos.md', '# Dos');
  try {
    const [a, b] = await Promise.all([service.call(home, 'list'), service.call(other, 'list')]);
    assert.deepEqual(a.ficheros, ['uno.md']); assert.deepEqual(b.ficheros, ['dos.md']);
    const refreshed = await service.call(home, 'sync');
    assert.equal(refreshed.refreshAfterMs, Math.min(60000, Math.max(2000, refreshed.durationMs * 9)));
    assert.equal((await service.call(home, 'list')).refreshAfterMs, refreshed.refreshAfterMs);
    await assert.rejects(service.call(home, 'list', 0, -1), e => e.status === 400);
  } finally { await service.close(); fs.rmSync(home, { recursive: true, force: true }); fs.rmSync(other, { recursive: true, force: true }); }
});

test('structured task/spec records preserve legacy rules without re-reading Markdown and migrate schema 1', t => {
  const home = fixture(t);
  put(home, '02_Requisitos_y_Consultoria/REQ-01.md', '### RF-01 · Acceso\n');
  put(home, '02_Requisitos_y_Consultoria/specs/SPEC-001-login.md', '# SPEC-001 · Login\n**Estado**: Aprobada\n**Fase**: F1 · Acceso\n**Requisito**: RF-01\n- **FR-001**: Login');
  put(home, '03_Arquitectura_y_Codigo/TEC-01.md', '### F1 · Acceso\n| T-001 | Login | back | 2 | — | SPEC-001/FR-001 | Windows | OK |\n');
  put(home, '03_Arquitectura_y_Codigo/tasks/pending/T-001.md', 'id: T-001\ntitulo: Login\nproyecto: propio\nspec: SPEC-001\norigen: TEC-01 · F1\nprioridad: urgente\n');
  put(home, '03_Arquitectura_y_Codigo/tasks/waiting/T-002.md', 'id: T-002\norigen: TEC-01 · F0\nen_espera_motivo: Revisar\n');
  put(home, '03_Arquitectura_y_Codigo/tasks/done/T-004.md', 'id: T-004\nproyecto: propio\n');
  fs.utimesSync(path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks', 'done', 'T-004.md'), 1720000000.1239, 1720000000.1239);
  let index = new DocumentIndex(home);
  t.after(() => { index.close(); fs.rmSync(home, { recursive: true, force: true }); });
  index.sync();
  const expectedTrace = traceability(home), expectedObjects = objetos(home, expectedTrace, null, null), expectedAudit = technicalAudit(home);
  const originalRead = fs.readFileSync;
  try {
    fs.readFileSync = () => { throw new Error('Structured queries must not read source files'); };
    const result = index.projectModel(null, null, null);
    assert.deepEqual(result.traza, expectedTrace);
    assert.deepEqual(result.objetos, expectedObjects);
    assert.deepEqual(result.auditoria, expectedAudit);
    const design = index.designData();
    assert.equal(design.specs[0].aprobada, true);
    assert.equal(design.specs[0].fr, 1);
    assert.equal(design.reqs[0].rf, 1);
    assert.equal(design.tec[0].id, 'T-001');
    assert.equal(index.designData({ shared: true, project: 'otro' }).tec.length, 0);
  } finally { fs.readFileSync = originalRead; }
  assert.equal(index.db.prepare("SELECT project FROM document_records WHERE id='T-001'").get().project, 'propio');
  assert.equal(index.db.prepare("SELECT count(*) AS n FROM document_records").get().n, 4);
  index.db.exec('DROP TABLE document_records; PRAGMA user_version=1');
  index.close();
  index = new DocumentIndex(home);
  assert.equal(index.db.prepare('PRAGMA user_version').get().user_version, 2);
  index.sync();
  assert.deepEqual(index.projectModel(null, null, null).objetos, expectedObjects);
  fs.renameSync(path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks', 'pending', 'T-001.md'), path.join(home, 'vault', '03_Arquitectura_y_Codigo', 'tasks', 'pending', 'T-003.md'));
  index.sync();
  assert.equal(index.db.prepare("SELECT count(*) AS n FROM document_records WHERE id='T-001'").get().n, 0);
  assert.equal(index.db.prepare("SELECT count(*) AS n FROM document_records WHERE id='T-003'").get().n, 1);
  const shared = index.projectModel(null, null, null, { shared: true, project: 'otro' });
  assert.equal(shared.objetos.tareas.some(t => t.id === 'T-003'), false);
  assert.equal(shared.objetos.specs.some(s => s.id === 'SPEC-001'), true, 'knowledge remains shared');
  assert.deepEqual(shared.auditoria.cola, { pendientes: 0, hechas: 0, bloqueadas: 0 });
});

test('oversized structured documents cannot silently become an empty task model', t => {
  const home = fixture(t), index = new DocumentIndex(home);
  t.after(() => { index.close(); fs.rmSync(home, { recursive: true, force: true }); });
  put(home, '03_Arquitectura_y_Codigo/tasks/pending/T-001.md', 'x'.repeat(md.MAX_MD + 1));
  index.sync();
  assert.throws(() => index.projectModel(null, null, null), e => e.status === 503 && /T-001/.test(e.message));
  assert.throws(() => index.queue(), e => e.status === 503 && /T-001/.test(e.message));
});

test('indexed development queue preserves ownership rules and excludes foreign waiting tasks', t => {
  const home = fixture(t), index = new DocumentIndex(home);
  t.after(() => { index.close(); fs.rmSync(home, { recursive: true, force: true }); });
  const root = '03_Arquitectura_y_Codigo/tasks/';
  put(home, root + 'pending/T-001.md', 'proyecto: propio\nen_espera: true\n');
  put(home, root + 'pending/T-002.md', 'proyecto: ajeno\nen_espera: true\n');
  put(home, root + 'pending/T-003.md', 'sin propietario\n');
  put(home, root + 'done/T-004.md', 'sin propietario\n');
  put(home, root + 'blocked/T-005.md', 'proyecto: ajeno\n');
  put(home, root + 'pending/_PLANTILLA.md', '# No es tarea\n');
  index.sync();
  const read = fs.readFileSync;
  try {
    fs.readFileSync = () => { throw new Error('Queue must use the index'); };
    assert.deepEqual(index.queue({ shared: true, project: 'propio' }), {
      pendientes: ['T-001.md'], hechas: ['T-004.md'], bloqueadas: [], compartida: true,
      sinProyecto: ['T-003.md'], enEspera: ['T-001.md'],
    });
    assert.deepEqual(index.queue().pendientes, ['T-001.md', 'T-002.md', 'T-003.md']);
  } finally { fs.readFileSync = read; }
});
