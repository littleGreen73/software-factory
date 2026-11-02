// Pruebas de los enlaces entre vistas (nav.js) y de los wikilinks del renderer.
import test from 'node:test';
import assert from 'node:assert/strict';
import { destino, goAttrs, idDeTarea, tipoDeFicha } from '../dashboard/nav.js';
import { mdToHtml } from '../dashboard/md.js';
import { frontmatter, resolverWiki, esquema } from '../dashboard/documentos.js';

test('destino valida vista, filtro, id y fase', () => {
  assert.deepEqual(destino({ go: 'tareas', filtro: 'En cola', id: 'T-12', fase: 'f1' }), { go: 'tareas', filtro: 'En cola', id: 'T-12', fase: 'F1' });
  assert.equal(destino({ go: 'hack' }), null);
  assert.deepEqual(destino({ go: 'tareas', filtro: 'x', id: '"><img>' }), { go: 'tareas', filtro: 'todas', id: '', fase: '' });
});
test('goAttrs escapa y idDeTarea extrae', () => {
  assert.ok(!goAttrs({ go: 'tareas', filtro: '"><b>' }).includes('<b>'));
  assert.equal(idDeTarea('factory/T-111'), 'T-111');
  assert.equal(idDeTarea('nada'), '');
});
test('el tipo de ficha se deriva del identificador y rechaza ids inválidos', () => {
  assert.equal(tipoDeFicha('SPEC-003'), 'spec');
  assert.equal(tipoDeFicha('T-003'), 'task');
  assert.equal(tipoDeFicha('SPEC-x'), '');
});
test('wikilinks, frontmatter y esquema', () => {
  assert.ok(mdToHtml('ver [[Nota|alias]]').includes('data-wl="Nota">alias</a>'));
  assert.ok(!mdToHtml('[[<img src=x>]]').includes('<img'));
  const { fm, body } = frontmatter('---\ntipo: spec\n---\n# T\n');
  assert.deepEqual(fm, [['tipo', 'spec']]); assert.equal(body, '# T\n');
  assert.equal(resolverWiki(['a/Uno.md', 'b/dos.md'], 'uno'), 'a/Uno.md');
  assert.equal(esquema('# A\ntexto\n## B')[1].nivel, 2);
});
