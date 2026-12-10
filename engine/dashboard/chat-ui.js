// Pestaña «Chat» de la consola: conversación con la IA sobre el proyecto y su bóveda. Los cambios que propone la IA se ven como diff
// y solo se aplican al pulsar «Aplicar» (el servidor aplica lo que guardó en el historial, no lo que envía el navegador).
import { E, getJson, postJson, toast, executionReviewText } from './ui.js';
import { mdToHtml } from './md.js';

const C = { proj: '', conv: '', mensajes: [], lista: [], espera: false, texto: '', cargada: false, before: null, listNext: null, error: '' };
let repintar = () => {};

const nuevoId = () => (Date.now().toString(36) + Math.random().toString(36).slice(2, 8)).slice(0, 20);

// Diff por líneas (LCS). Si el producto es enorme se muestra todo como quitado/añadido.
export function diffLineas(a, b) {
  const x = String(a ?? '').split('\n'), y = String(b ?? '').split('\n');
  if (x.length * y.length > 4e6) return [...x.map(t => ({ t: '-', s: t })), ...y.map(t => ({ t: '+', s: t }))];
  const n = x.length, m = y.length, L = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const out = []; let i = 0, j = 0;
  while (i < n && j < m) {
    if (x[i] === y[j]) { out.push({ t: ' ', s: x[i] }); i++; j++; }
    else if (L[i + 1][j] >= L[i][j + 1]) out.push({ t: '-', s: x[i++] });
    else out.push({ t: '+', s: y[j++] });
  }
  while (i < n) out.push({ t: '-', s: x[i++] });
  while (j < m) out.push({ t: '+', s: y[j++] });
  return out;
}

function diffHTML(c) {
  if (!c.existe) return `<pre class="ch-diff">${c.nuevo.split('\n').map(l => `<span class="add">+ ${E(l)}</span>`).join('\n')}</pre>`;
  const d = diffLineas(c.actual, c.nuevo), cambios = d.filter(l => l.t !== ' ').length;
  if (!cambios) return '<div class="muted small">Sin diferencias con el documento actual.</div>';
  // Se muestran los cambios con 2 líneas de contexto
  const keep = new Set();
  d.forEach((l, i) => { if (l.t !== ' ') for (let k = i - 2; k <= i + 2; k++) keep.add(k); });
  let prev = -2, html = '';
  d.forEach((l, i) => {
    if (!keep.has(i)) return;
    if (i !== prev + 1) html += '<span class="gap">…</span>\n';
    html += `<span class="${l.t === '+' ? 'add' : l.t === '-' ? 'del' : 'ctx'}">${l.t === ' ' ? '  ' : l.t + ' '}${E(l.s)}</span>\n`; prev = i;
  });
  return `<pre class="ch-diff">${html}</pre>`;
}

function cambioHTML(m, c) {
  return `<div class="ch-cambio"><div class="ch-cab"><b>${E(c.ruta)}</b> <span class="muted small">${c.existe ? 'modifica un documento' : 'documento nuevo'}</span></div>
    ${c.error ? `<div class="bad small">${E(c.error)}</div>` : diffHTML(c)}
    ${c.recuperable ? '<p class="muted small">Aplicación interrumpida: el documento puede estar guardado. Recuperar completa el registro sin sobrescribir conflictos.</p>' : ''}
    <div class="ch-b">${c.aplicado ? '<span class="chip ok">aplicado</span>' : `<button class="btn sm" type="button" data-ch="aplicar" data-msg="${m.idx}" data-i="${c.i}" data-version="${E(c.version)}" data-history-version="${E(c.historyVersion || '')}"${c.error ? ' disabled' : ''}>${c.recuperable ? 'Recuperar aplicación' : 'Aplicar'}</button> <span class="muted small">Si no pulsas Aplicar, no se toca nada.</span>`}</div></div>`;
}

export function chatHTML() {
  const lista = C.lista.length ? `<select id="ch-sel" aria-label="Conversaciones anteriores"><option value="">Conversaciones anteriores…</option>${C.lista.map(x => `<option value="${E(x.id)}"${x.id === C.conv ? ' selected' : ''}>${E(x.titulo)}</option>`).join('')}</select>` : '';
  const msgs = C.mensajes.map(m => `<div class="ch-m ch-${m.rol}"><div class="ch-r">${m.rol === 'usuario' ? 'Tú' : m.rol === 'error' ? 'Error' : 'IA'}</div><div class="md">${mdToHtml(m.texto)}</div>${(m.cambios || []).map(c => cambioHTML(m, c)).join('')}</div>`).join('');
  return `<div class="ch"><div class="ch-top"><button class="btn sec sm" type="button" data-ch="nueva">Nueva conversación</button>${lista}${C.listNext !== null ? '<button class="btn sec sm" data-ch="more-conversations">Más conversaciones</button>' : ''}<span class="muted small">Solo ve este proyecto y su bóveda; no escribe nada sin tu confirmación. Cada mensaje gasta cuota.</span></div>
    ${C.error ? `<p role="alert">${E(C.error)} <button class="btn sec sm" data-ch="reload">Reintentar</button></p>` : ''}
    <div class="ch-log" id="ch-log" tabindex="0">${C.before !== null ? '<button class="btn sec sm" data-ch="older">Mensajes anteriores</button>' : ''}${msgs || '<div class="muted small">Pregunta lo que quieras sobre el proyecto o pide cambios en sus documentos.</div>'}${C.espera ? '<div class="ch-m ch-asistente"><div class="ch-r">IA</div><div class="muted">Pensando…</div></div>' : ''}</div>
    <div class="ch-in"><textarea id="ch-in" rows="2" maxlength="2000" placeholder="Escribe tu mensaje (Ctrl+Enter para enviar)" aria-label="Mensaje"${C.espera ? ' disabled' : ''}>${E(C.texto)}</textarea><button class="btn sm" type="button" data-ch="enviar"${C.espera ? ' disabled' : ''}>Enviar</button></div></div>`;
}

async function recargar(project) {
  const conv = C.conv;
  const avisos = [];
  try {
    if (conv) {
      const r = await getJson(`/api/chat?project=${encodeURIComponent(project)}&id=${conv}`);
      if (C.proj !== project || C.conv !== conv) return;
      C.mensajes = r.mensajes; C.before = r.before;
      if (r.pendingBytes) avisos.push('El historial tiene un mensaje final incompleto; se conserva hasta recuperarlo.');
    }
    const r = await getJson(`/api/chat/lista?project=${encodeURIComponent(project)}`);
    if (C.proj !== project || C.conv !== conv) return;
    if (r.pendingBytes && !avisos.length) avisos.push('Hay un historial con un registro final incompleto; se conserva hasta recuperarlo.');
    C.lista = r.conversaciones; C.listNext = r.nextOffset; C.error = avisos.join(' ');
  } catch (e) { if (C.proj === project && C.conv === conv) C.error = `No se pudo cargar el historial: ${e.message}`; }
}
export async function chatCargar(project) {
  if (C.proj !== project) Object.assign(C, { proj: project, conv: '', mensajes: [], lista: [], texto: '', espera: false, before: null, listNext: null, error: '' });
  await recargar(project); repintar(); alFinal();
}
function alFinal() { setTimeout(() => { const l = document.getElementById('ch-log'); if (l) l.scrollTop = l.scrollHeight; const i = document.getElementById('ch-in'); if (i && !C.espera) i.focus(); }, 0); }

async function enviar(project) {
  const texto = (document.getElementById('ch-in')?.value ?? C.texto).trim();
  if (!texto || C.espera || !project) return;
  const previousConversation = C.conv;
  const reviewedConversation = C.conv || nuevoId();
  let reviewedVersion;
  try {
    const preview = await postJson('/api/console/preview', { project, action: 'chat', args: { conv: reviewedConversation, mensaje: texto } });
    if (C.proj !== project || C.conv !== previousConversation || C.espera || !confirm(`${executionReviewText(preview)}\n\nSe enviará tu mensaje y contexto de la conversación al proveedor.`)) return;
    reviewedVersion = preview.version;
  } catch (e) { toast(e.message, 'bad'); return; }
  if (!C.conv) C.conv = reviewedConversation;
  const conv = C.conv;
  C.espera = true; C.texto = '';
  C.mensajes.push({ idx: -1, rol: 'usuario', texto }); repintar(); alFinal();
  try {
    const r = await postJson('/api/console/start', { project, action: 'chat', args: { conv, mensaje: texto }, reviewedVersion, confirmar: true });
    for (;;) {
      await new Promise(ok => setTimeout(ok, 1500));
      const j = await getJson(`/api/console/job?id=${encodeURIComponent(r.id)}&desde=0`);
      if (j.status !== 'running') { if (j.status !== 'ok') toast(`El chat terminó con ${j.status === 'parado' ? 'parada' : 'error'}`, 'bad'); break; }
    }
  } catch (e) { toast(e.message, 'bad'); }
  if (C.proj !== project || C.conv !== conv) return;
  C.espera = false;
  await recargar(project); repintar(); alFinal();
}

// dockEl: contenedor de la consola · getProject · repaint: vuelve a pintar la consola
export function bindChat(dockEl, getProject, repaint) {
  repintar = repaint;
  dockEl.addEventListener('input', e => { if (e.target.id === 'ch-in') C.texto = e.target.value; });
  dockEl.addEventListener('keydown', e => { if (e.target.id === 'ch-in' && e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); enviar(getProject()); } });
  dockEl.addEventListener('change', async e => { if (e.target.id === 'ch-sel') { if (C.espera) { repintar(); return; } C.conv = e.target.value; C.mensajes = []; await recargar(getProject()); repintar(); alFinal(); } });
  dockEl.addEventListener('click', async e => {
    const b = e.target.closest('[data-ch]'); if (!b) return;
    const p = getProject();
    if (b.dataset.ch === 'enviar') enviar(p);
    else if (b.dataset.ch === 'nueva') { if (C.espera) return; Object.assign(C, { conv: '', mensajes: [], texto: '', before: null, error: '' }); repintar(); alFinal(); }
    else if (b.dataset.ch === 'reload') { await recargar(p); repintar(); }
    else if (b.dataset.ch === 'older' || b.dataset.ch === 'more-conversations') {
      const conv = C.conv;
      b.disabled = true;
      try {
        const older = b.dataset.ch === 'older';
        const r = await getJson(older ? `/api/chat?project=${encodeURIComponent(p)}&id=${conv}&before=${C.before}` : `/api/chat/lista?project=${encodeURIComponent(p)}&offset=${C.listNext}`);
        if (C.proj !== p || C.conv !== conv) return;
        if (older) { C.mensajes = [...r.mensajes, ...C.mensajes]; C.before = r.before; }
        else { C.lista.push(...r.conversaciones); C.listNext = r.nextOffset; }
        C.error = r.pendingBytes ? 'El historial tiene un registro final incompleto; se conserva hasta recuperarlo.' : ''; repintar();
      } catch (err) { if (C.proj === p && C.conv === conv) { C.error = err.message; repintar(); } }
    }
    else if (b.dataset.ch === 'aplicar') {
      if (!confirm('¿Aplicar este cambio al documento de la bóveda? Se guarda una copia previa.')) return;
      try { const r = await postJson('/api/chat/aplicar', { project: p, id: C.conv, msg: Number(b.dataset.msg), i: Number(b.dataset.i), version: b.dataset.version, historyVersion: b.dataset.historyVersion }); toast(`Aplicado en ${r.ruta}`); await recargar(p); repintar(); }
      catch (err) { toast(err.message, 'bad'); }
    }
  });
}
