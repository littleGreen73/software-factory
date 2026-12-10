// Vista Documentos: editor de Markdown de la bóveda dentro del panel (árbol, pestañas, previa, wikilinks, backlinks).
// El estado vive en este módulo para que el refresco periódico del panel no pise lo que se está editando.
import { $, E, getJson, postJson, toast } from './ui.js';
import { mdToHtml } from './md.js';

const S = { project: '', files: [], tabs: [], active: -1, q: '', res: null, carpeta: '', modo: 'split', back: [], cerradas: new Set(), next: null, total: 0, searchNext: null, searchTotal: 0, backNext: null, backError: '', indexInfo: '' };
let openRequest = 0, listRequest = 0;

const stem = f => f.replace(/\.md$/i, '').split('/').pop().toLowerCase();
const cur = () => S.tabs[S.active];
const sucio = t => t && t.text !== t.orig;
const api = (p, q) => getJson(`/api/md${p}?project=${encodeURIComponent(S.project)}${q || ''}`);
const post = (p, b) => postJson(`/api/md/${p}`, { project: S.project, ...b });

export function frontmatter(txt) {
  const m = txt.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/);
  if (!m) return { fm: [], body: txt };
  const fm = m[1].split('\n').map(l => l.match(/^([\w-]+):\s*(.*)$/)).filter(Boolean).map(x => [x[1], x[2]]);
  return { fm, body: txt.slice(m[0].length) };
}
export const resolverWiki = (files, nombre) => {
  const n = nombre.trim().toLowerCase().replace(/\.md$/i, '');
  return files.find(f => f.replace(/\.md$/i, '').toLowerCase() === n) || files.find(f => stem(f) === n.split('/').pop()) || '';
};
export const esquema = txt => frontmatter(txt).body.split('\n').map((l, i) => ({ l, i })).filter(x => /^#{1,4}\s/.test(x.l)).map(x => ({ nivel: x.l.match(/^#+/)[0].length, texto: x.l.replace(/^#+\s+/, ''), linea: x.i }));
// Una «duda» es una nota directa de revisar/ (no las notas de bloqueo de tareas)
export const esDuda = f => /^revisar\/[^/]+\.md$/i.test(String(f || '')) && !/-bloqueada\.md$/i.test(f);

function arbol(files, q) {
  const raiz = {};
  for (const f of files) { let n = raiz; const p = f.split('/'); p.slice(0, -1).forEach(d => { n = n[d] ||= {}; }); (n.__f ||= []).push(f); }
  const pinta = (n, pref) => {
    const dirs = Object.keys(n).filter(k => k !== '__f').sort((a, b) => a.localeCompare(b, 'es'));
    return dirs.map(d => {
      const id = pref + d + '/', cerrada = S.cerradas.has(id) && !q && !S.soloDudas;
      return `<li class="dtree-d"><button class="lnk" type="button" data-dtoggle="${E(id)}" aria-expanded="${!cerrada}" title="${E(id)}">${cerrada ? '▸' : '▾'} ${E(d)}</button>${cerrada ? '' : `<ul>${pinta(n[d], id)}</ul>`}</li>`;
    }).join('') + (n.__f || []).map(f => `<li><button class="lnk dfile${cur() && cur().ruta === f ? ' on' : ''}${esDuda(f) ? ' duda' : ''}" type="button" data-dopen="${E(f)}" title="${E(f)}${esDuda(f) ? ' · duda pendiente' : ''}">${esDuda(f) ? '<span class="dtag" aria-label="Duda">duda</span>' : ''}<span class="dfn">${E(f.split('/').pop().replace(/\.md$/i, ''))}</span></button></li>`).join('');
  };
  return `<ul class="dtree">${pinta(raiz, '')}</ul>`;
}

export function barraFormato() {
  const b = (c, l, t) => `<button class="btn sec sm" type="button" data-dfmt="${c}" title="${t}">${l}</button>`;
  return b('b', '<b>N</b>', 'Negrita') + b('i', '<i>C</i>', 'Cursiva') + b('h', 'H', 'Título') + b('ul', '• Lista', 'Lista') + b('code', '&lt;/&gt;', 'Código') + b('link', '[[ ]]', 'Enlace a otro documento') + b('task', '☐', 'Tarea');
}
const barra = barraFormato;

function html() {
  const t = cur();
  const lista = S.res ? `<ul class="dtree">${S.res.map(r => `<li><button class="lnk dfile${esDuda(r.ruta) ? ' duda' : ''}" type="button" data-dopen="${E(r.ruta)}" title="${E(r.ruta)}">${esDuda(r.ruta) ? '<span class="dtag">duda</span>' : ''}<span class="dfn">${E(r.ruta)}</span></button>${r.linea ? `<div class="muted small">${E(r.linea)}</div>` : ''}</li>`).join('') || '<li class="muted small">Sin resultados</li>'}</ul>` : arbol(S.soloDudas ? S.files.filter(esDuda) : S.files, S.q);
  const tabs = S.tabs.map((x, i) => `<span class="dtab${i === S.active ? ' on' : ''}"><button class="lnk" type="button" data-dtab="${i}" title="${E(x.ruta)}">${E(x.ruta.split('/').pop())}${sucio(x) ? ' •' : ''}</button><button class="lnk" type="button" data-dclose="${i}" aria-label="Cerrar ${E(x.ruta)}">×</button></span>`).join('');
  const main = t ? `
    <div class="dbar"><span class="muted small">${E(t.ruta)}</span><span class="sp"></span>
      ${['edit:Editar', 'split:Dividido', 'read:Leer'].map(m => { const [k, l] = m.split(':'); return `<button class="btn sec sm${S.modo === k ? ' on' : ''}" type="button" data-dmodo="${k}">${l}</button>`; }).join('')}
      <button class="btn sm" type="button" data-dsave ${sucio(t) && !t.saving ? '' : 'disabled'}>${t.saving ? 'Guardando…' : 'Guardar'}</button>
      <button class="btn sec sm" type="button" data-ddup>Duplicar</button><button class="btn sec sm" type="button" data-dren>Renombrar</button>
      <button class="btn sec sm" type="button" data-act="copy" data-text="${E(t.ruta)}">Copiar ruta</button></div>
    ${S.modo !== 'read' ? `<div class="dfmt">${barra()}</div>` : ''}
    ${esDuda(t.ruta) ? '<div class="warnbox dduda"><span class="dtag">duda</span> Esta nota está pendiente de revisar. Cuando la resuelvas, márcala como resuelta desde el visor Wiki → Dudas.</div>' : ''}
    <div class="dpanes ${S.modo}">${S.modo !== 'read' ? `<textarea id="dta" spellcheck="false" aria-label="Contenido Markdown">${E(t.text)}</textarea>` : ''}${S.modo !== 'edit' ? '<div id="dpv" class="md" aria-label="Vista previa"></div>' : ''}</div>` : '<p class="muted" style="padding:16px">Elige un documento del árbol o crea uno nuevo.</p>';
  const lateral = t ? `<aside class="dside"><h4>Esquema</h4><ul id="dout">${esquema(t.text).map(h => `<li style="margin-left:${(h.nivel - 1) * 10}px"><button class="lnk" type="button" data-dline="${h.linea}">${E(h.texto)}</button></li>`).join('') || '<li class="muted small">Sin títulos</li>'}</ul>
    <h4>Enlazado desde</h4>${S.backError ? `<p role="alert">${E(S.backError)}</p>` : ''}<ul>${S.back.map(f => `<li><button class="lnk" type="button" data-dopen="${E(f)}">${E(f)}</button></li>`).join('') || '<li class="muted small">Nada enlaza aquí</li>'}</ul>${S.backNext !== null ? '<button class="btn sec sm" data-dbackmore>Más enlaces</button>' : ''}</aside>` : '';
  return `<div id="docs-root" data-p="${E(S.project)}" class="docs"><div class="dleft"><div class="dbar"><input id="dq" type="search" placeholder="Buscar en la bóveda…" value="${E(S.q)}" aria-label="Buscar"><button class="btn sm" type="button" data-dnew title="Nuevo documento">+</button><button class="btn sec sm" data-drefresh title="Reconciliar cambios externos">Actualizar</button></div><label class="chk small"><input type="checkbox" id="dsolodudas"${S.soloDudas ? ' checked' : ''}> Solo dudas (${S.files.filter(esDuda).length})</label><p class="muted small" role="status">${S.res ? `${S.res.length} de ${S.searchTotal} resultados` : `${S.files.length} de ${S.total} documentos`} · ${E(S.indexInfo)}</p>${lista}${(S.res ? S.searchNext : S.next) !== null ? '<button class="btn sec sm" data-dmore>Cargar más</button>' : ''}</div>
    <div class="dmain"><div class="dtabs">${tabs}</div>${main}</div>${lateral}</div>`;
}

export function previaHTML(text) {
  const { fm, body } = frontmatter(text);
  return (fm.length ? `<div class="tbl"><table><tbody>${fm.map(([k, v]) => `<tr><th>${E(k)}</th><td>${E(v)}</td></tr>`).join('')}</tbody></table></div>` : '') + mdToHtml(body);
}
function previa() {
  const t = cur(), pv = $('dpv');
  if (!t || !pv) return;
  pv.innerHTML = previaHTML(t.text);
}

function pinta() {
  const root = $('docs-root'); if (!root) return;
  root.outerHTML = html();
  previa();
}

async function recargarLista(more = false) {
  const project = S.project, request = ++listRequest, r = await api('/lista', `&offset=${more ? S.next : 0}`);
  if (project !== S.project || request !== listRequest) return;
  S.files = more ? [...S.files, ...r.ficheros] : r.ficheros;
  S.next = r.nextOffset; S.total = r.total; S.indexInfo = r.lastSync ? 'Índice actualizado a las ' + new Date(r.lastSync).toLocaleTimeString('es') : '';
}
async function backs(more = false) {
  const t = cur(), project = S.project;
  if (!more) { S.back = []; S.backNext = null; S.backError = ''; }
  if (!t) return;
  try {
    const r = await api('/backlinks', `&ruta=${encodeURIComponent(t.ruta)}&offset=${more ? S.backNext : 0}`);
    if (project !== S.project || t !== cur()) return;
    S.back = more ? [...S.back, ...r.ficheros] : r.ficheros; S.backNext = r.nextOffset;
    S.backError = r.ambiguo ? 'Nombre ambiguo: se muestran solo los enlaces con ruta explícita.' : '';
  } catch (e) { if (project === S.project && t === cur()) S.backError = `No se pudieron cargar los enlaces: ${e.message}`; }
}

// Lleva el cursor del editor (y la previa) a una línea 1-based del documento
function irALinea(linea) {
  const ta = $('dta'), n = Number(linea) | 0; if (!ta || n < 1) return;
  const lineas = ta.value.split('\n'), a = lineas.slice(0, n - 1).join('\n').length + (n > 1 ? 1 : 0), b = a + (lineas[n - 1] || '').length;
  ta.focus(); ta.setSelectionRange(a, b);
  const alto = parseFloat(getComputedStyle(ta).lineHeight) || 20; ta.scrollTop = Math.max(0, (n - 4) * alto);
}
async function abrir(ruta, linea = 0) {
  const project = S.project, request = ++openRequest;
  let i = S.tabs.findIndex(t => t.ruta === ruta);
  if (i < 0) {
    try { const r = await api('', `&ruta=${encodeURIComponent(ruta)}`); if (project !== S.project || request !== openRequest) return; i = S.tabs.findIndex(t => t.ruta === r.ruta); if (i < 0) { S.tabs.push({ ruta: r.ruta, orig: r.markdown, text: r.markdown, version: r.version }); i = S.tabs.length - 1; } }
    catch (e) { if (project === S.project && request === openRequest) toast(e.message, 'bad'); return; }
  }
  if (linea && S.modo === 'read') S.modo = 'split';
  S.active = i; await backs(); pinta();
  if (linea) irALinea(linea);
  avisarTutorial('abrir', S.tabs[i]?.ruta);
}
const avisarTutorial = (tipo, ruta) => { if (typeof CustomEvent === 'function') globalThis.dispatchEvent?.(new CustomEvent('factory:tutorial', { detail: { tipo, ruta, proyecto: S.project } })); };
async function guardar() {
  const t = cur(); if (!t || !sucio(t) || t.saving) return;
  const text = t.text;
  t.saving = true; refrescarLigero();
  try { const r = await post('guardar', { ruta: t.ruta, markdown: text, version: t.version }); Object.assign(t, { orig: text, version: r.version }); toast('Guardado'); avisarTutorial('guardar', t.ruta); }
  catch (e) { toast(e.message, 'bad'); }
  finally { t.saving = false; if (t === cur()) refrescarLigero(); }
}
function cerrar(i) {
  const t = S.tabs[i];
  if (sucio(t) && !confirm(`«${t.ruta}» tiene cambios sin guardar. ¿Cerrar y perderlos?`)) return;
  S.tabs.splice(i, 1); S.active = Math.min(S.active >= i ? S.active - 1 : S.active, S.tabs.length - 1); if (S.active < 0 && S.tabs.length) S.active = 0;
  backs().then(pinta);
}
// Aplica un formato Markdown a la selección de un textarea (lo usan Documentos y el editor del Motor)
export function aplicarFormato(ta, k) {
  const a = ta.selectionStart, b = ta.selectionEnd, sel = ta.value.slice(a, b);
  const env = { b: ['**', '**', 'texto'], i: ['*', '*', 'texto'], code: ['`', '`', 'código'], link: ['[[', ']]', 'documento'], h: ['## ', '', 'Título'], ul: ['- ', '', 'elemento'], task: ['- [ ] ', '', 'tarea'] }[k];
  if (!env) return;
  ta.setRangeText(env[0] + (sel || env[2]) + env[1], a, b, 'select'); ta.focus();
}
function formato(k) {
  const ta = $('dta'), t = cur(); if (!ta || !t) return;
  aplicarFormato(ta, k); t.text = ta.value; refrescarLigero();
}
function refrescarLigero() {
  const t = cur(); if (!t) return;
  previa();
  const sv = document.querySelector('[data-dsave]'); if (sv) { sv.disabled = !sucio(t) || t.saving; sv.textContent = t.saving ? 'Guardando…' : 'Guardar'; }
  const tabBtn = document.querySelector(`[data-dtab="${S.active}"]`); if (tabBtn) tabBtn.textContent = t.ruta.split('/').pop() + (sucio(t) ? ' •' : '');
  const out = $('dout'); if (out) out.innerHTML = esquema(t.text).map(h => `<li style="margin-left:${(h.nivel - 1) * 10}px"><button class="lnk" type="button" data-dline="${h.linea}">${E(h.texto)}</button></li>`).join('');
}

export function documentosHTML(project) {
  if (S.project !== project) { Object.assign(S, { project, files: [], tabs: [], active: -1, q: '', res: null, back: [], next: null, total: 0, indexInfo: '', backNext: null, backError: '' }); }
  if (!S.files.length) recargarLista().then(pinta).catch(e => toast(e.message, 'bad'));
  return html();
}
export const documentosMontado = project => !!$('docs-root') && $('docs-root').dataset.p === project;
// Abre (o reutiliza) la pestaña de un documento; si viene de otro proyecto, reinicia el estado como al montar la vista
export function abrirDocumento(ruta, linea = 0, project = S.project) {
  if (project && S.project !== project) Object.assign(S, { project, files: [], tabs: [], active: -1, q: '', res: null, back: [], next: null, total: 0, indexInfo: '', backNext: null, backError: '' });
  return abrir(ruta, linea);
}
export const hayCambiosSinGuardar = () => S.tabs.some(sucio);

let timer = 0;
export function bindDocumentos(root) {
  root.addEventListener('input', e => {
    if (e.target.id === 'dta') { const t = cur(); t.text = e.target.value; refrescarLigero(); }
    if (e.target.id === 'dq') {
      S.q = e.target.value; clearTimeout(timer);
      timer = setTimeout(async () => {
        const q = S.q, project = S.project;
        try {
          const r = q.trim().length >= 2 ? await api('/buscar', `&q=${encodeURIComponent(q)}`) : null;
          if (q !== S.q || project !== S.project) return;
          S.res = r?.resultados ?? null; S.searchNext = r?.nextOffset ?? null; S.searchTotal = r?.total ?? 0;
          pinta(); const i = $('dq'); if (i) { i.focus(); i.setSelectionRange(q.length, q.length); }
        } catch (er) { toast(er.message, 'bad'); }
      }, 250);
    }
  });
  root.addEventListener('keydown', e => { if (e.target.id === 'dta' && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); guardar(); } });
  root.addEventListener('change', e => { if (e.target.id === 'dsolodudas') { S.soloDudas = e.target.checked; S.res = null; S.q = ''; pinta(); } });
  root.addEventListener('click', async e => {
    const g = k => e.target.closest(`[${k}]`);
    let x;
    if ((x = g('data-dbackmore'))) { x.disabled = true; await backs(true); return pinta(); }
    if (g('data-drefresh')) {
      const project = S.project;
      clearTimeout(timer); S.res = null; S.q = '';
      try { const r = await api('/indice'); if (project !== S.project) return; await recargarLista(); await backs(); if (project !== S.project) return; S.indexInfo = `${r.lastSync} · ${r.excluded} documento(s) fuera de búsqueda por tamaño`; pinta(); }
      catch (er) { toast(er.message, 'bad'); }
      return;
    }
    if ((x = g('data-dmore'))) {
      const button = x, project = S.project, query = S.q, offset = S.searchNext;
      button.disabled = true;
      try {
        if (S.res) { const r = await api('/buscar', `&q=${encodeURIComponent(query)}&offset=${offset}`); if (project !== S.project || query !== S.q || !S.res || offset !== S.searchNext) return; S.res.push(...r.resultados); S.searchNext = r.nextOffset; S.searchTotal = r.total; }
        else await recargarLista(true);
        pinta();
      } catch (er) { toast(er.message, 'bad'); }
      finally { if (button.isConnected) button.disabled = false; }
      return;
    }
    if ((x = g('data-wl')) && !g('data-dopen')) {
      e.preventDefault();
      const nombre = x.dataset.wl, ruta = `${nombre.replace(/\.md$/i, '')}.md`;
      try {
        const found = await api('/resolver', `&nombre=${encodeURIComponent(nombre)}`);
        if (found.ruta) return abrir(found.ruta);
        if (found.candidatos.length) return toast('Enlace ambiguo: usa la ruta completa del documento.', 'bad');
      } catch (er) { toast(er.message, 'bad'); return; }
      if (confirm(`«${nombre}» no existe. ¿Crearlo?`)) { try { const r = await post('nuevo', { ruta, markdown: `# ${nombre}\n` }); await recargarLista(); await abrir(r.ruta); } catch (er) { toast(er.message, 'bad'); } }
      return;
    }
    if ((x = g('data-dopen'))) { e.preventDefault(); e.stopPropagation(); return abrir(x.dataset.dopen); }
    if ((x = g('data-dtoggle'))) { const id = x.dataset.dtoggle; S.cerradas.has(id) ? S.cerradas.delete(id) : S.cerradas.add(id); return pinta(); }
    if ((x = g('data-dtab'))) { S.active = +x.dataset.dtab; await backs(); return pinta(); }
    if ((x = g('data-dclose'))) return cerrar(+x.dataset.dclose);
    if ((x = g('data-dmodo'))) { S.modo = x.dataset.dmodo; return pinta(); }
    if ((x = g('data-dfmt'))) return formato(x.dataset.dfmt);
    if ((x = g('data-dline'))) { const ta = $('dta'); if (ta) { const pos = ta.value.split('\n').slice(0, +x.dataset.dline).join('\n').length; ta.focus(); ta.setSelectionRange(pos + 1, pos + 1); } return; }
    if (g('data-dsave')) return guardar();
    if (g('data-dnew')) {
      const n = prompt('Ruta del documento nuevo dentro de la bóveda (p. ej. notas/idea):'); if (!n) return;
      try { const r = await post('nuevo', { ruta: `${n.replace(/\.md$/i, '')}.md`, markdown: `# ${n.split('/').pop()}\n` }); await recargarLista(); await abrir(r.ruta); } catch (er) { toast(er.message, 'bad'); }
      return;
    }
    if (g('data-ddup')) { try { const r = await post('duplicar', { ruta: cur().ruta }); await recargarLista(); await abrir(r.ruta); } catch (er) { toast(er.message, 'bad'); } return; }
    if (g('data-dren')) {
      const t = cur(); if (sucio(t)) return toast('Guarda el documento antes de renombrarlo', 'bad');
      const n = prompt('Nueva ruta (los [[enlaces]] se actualizan):', t.ruta.replace(/\.md$/i, '')); if (!n) return;
      try { const r = await post('renombrar', { ruta: t.ruta, nuevaRuta: `${n.replace(/\.md$/i, '')}.md`, version: t.version }); S.tabs = S.tabs.filter(x => x !== t); S.active = -1; await recargarLista(); toast(`${r.enlacesActualizados.length} enlace(s) actualizados`); await abrir(r.ruta); } catch (er) { toast(er.message, 'bad'); }
    }
  });
  window.addEventListener('beforeunload', e => { if (hayCambiosSinGuardar()) { e.preventDefault(); e.returnValue = ''; } });
}
