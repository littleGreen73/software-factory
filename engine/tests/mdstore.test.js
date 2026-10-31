// Pruebas del editor de Markdown: confinamiento a la bóveda, control de versión y creación sin sobrescribir.
// Uso: node --test engine/tests/mdstore.test.js
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { leer, guardar, crear, listar, backlinks, buscar, duplicar, renombrar, nuevo, MdError } from '../dashboard/mdstore.js';

const home = fs.mkdtempSync(path.join(os.tmpdir(), 'factory-md-'));
fs.mkdirSync(path.join(home, 'vault', 'wiki'), { recursive: true });
fs.mkdirSync(path.join(home, 'vault', '.obsidian'), { recursive: true });
fs.writeFileSync(path.join(home, 'vault', 'wiki', 'a.md'), '# A\n');
fs.writeFileSync(path.join(home, 'secreto.md'), 'fuera');
const codigo = f => { try { f(); return 0; } catch (e) { assert.ok(e instanceof MdError); return e.status; } };

test('solo abre .md dentro de la bóveda', () => {
  assert.equal(leer(home, 'wiki/a.md').markdown, '# A\n');
  assert.equal(codigo(() => leer(home, '../secreto.md')), 403);
  assert.equal(codigo(() => leer(home, path.join(home, 'secreto.md'))), 403);
  assert.equal(codigo(() => leer(home, 'wiki/a.txt')), 400);
  assert.equal(codigo(() => leer(home, '.obsidian/x.md')), 403);
  assert.equal(codigo(() => leer(home, 'wiki/no.md')), 404);
});

test('guardar: copia previa, y conflicto si el fichero cambió fuera', () => {
  const v = leer(home, 'wiki/a.md').version;
  const r = guardar(home, { ruta: 'wiki/a.md', markdown: '# B\n', version: v });
  assert.equal(fs.readFileSync(path.join(home, 'vault', 'wiki', 'a.md'), 'utf8'), '# B\n');
  assert.equal(fs.readdirSync(path.join(home, '.factory', 'md-backups')).length, 1);
  assert.equal(codigo(() => guardar(home, { ruta: 'wiki/a.md', markdown: '# C\n', version: v })), 409);
  assert.equal(guardar(home, { ruta: 'wiki/a.md', markdown: '# B\n', version: r.version }).sinCambios, true);
  assert.equal(codigo(() => guardar(home, { ruta: '../secreto.md', markdown: 'x', version: 'x' })), 403);
});

test('crear: solo en documentos-ia y sin sobrescribir', () => {
  const a = crear(home, { nombre: '../Informe Fase 1!', markdown: '# I' }), b = crear(home, { nombre: 'Informe Fase 1', markdown: '# J' });
  assert.equal(a.ruta, 'documentos-ia/informe-fase-1.md'); assert.equal(b.ruta, 'documentos-ia/informe-fase-1-2.md');
  assert.equal(codigo(() => crear(home, { nombre: 'x', markdown: '  ' })), 400);
  assert.ok(listar(home).includes('documentos-ia/informe-fase-1.md'));
  assert.ok(!listar(home).some(f => f.startsWith('.obsidian')));
});

test('nuevo, backlinks, buscar, duplicar y renombrar con wikilinks', () => {
  nuevo(home, { ruta: 'notas/uno.md', markdown: 'Ver [[dos]] y [[Dos|alias]]' });
  nuevo(home, { ruta: 'notas/dos.md', markdown: '# Dos\nplatano' });
  assert.equal(codigo(() => nuevo(home, { ruta: 'notas/dos.md', markdown: 'x' })), 409);
  assert.equal(codigo(() => nuevo(home, { ruta: '../fuera.md', markdown: 'x' })), 403);
  assert.deepEqual(backlinks(home, 'notas/dos.md'), ['notas/uno.md']);
  assert.deepEqual(buscar(home, 'platano').map(r => r.ruta), ['notas/dos.md']);
  assert.equal(codigo(() => duplicar(home, { ruta: '../secreto.md' })), 403);
  assert.equal(duplicar(home, { ruta: 'notas/dos.md' }).ruta, 'notas/dos-copia.md');
  const r = renombrar(home, { ruta: 'notas/dos.md', nuevaRuta: 'notas/tres.md' });
  assert.deepEqual(r.enlacesActualizados, ['notas/uno.md']);
  assert.equal(fs.readFileSync(path.join(home, 'vault', 'notas', 'uno.md'), 'utf8'), 'Ver [[tres]] y [[tres|alias]]');
  assert.equal(codigo(() => renombrar(home, { ruta: 'notas/tres.md', nuevaRuta: '../x.md' })), 403);
  assert.equal(codigo(() => renombrar(home, { ruta: 'notas/tres.md', nuevaRuta: 'notas/uno.md' })), 409);
});
