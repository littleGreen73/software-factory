// Pantalla «Motor»: editar prompts de agentes, skills y documentos maestros (plantilla) y replicar la plantilla a los proyectos.
import { E, chip, getJson, postJson, toast } from './ui.js';
import { barraFormato, previaHTML, aplicarFormato } from './documentos.js';

const TIPOS = [['prompt', 'Agentes (prompts)', 'Globales: los leen todos los proyectos. Un cambio aplica a todos sin replicar.'], ['skill', 'Skills', 'Globales: viven en el motor; un proyecto puede añadir su propio override si lo necesita.'], ['plantilla', 'Documentos maestros', 'Plantilla de bóveda: se copia al crear un proyecto. Usa «Replicar a proyectos» para llevar los cambios a los existentes.']];
const CLAVE = { prompt: 'prompts', skill: 'skills', plantilla: 'plantilla' };
const ESTADO = { nuevo: ['nuevo', 'wip'], igual: ['igual', 'ok'], actualizable: ['actualizable', 'wip'], personalizado: ['personalizado · no se toca', 'warn'] };
const st = { lista: null, tipo: 'prompt', modo: 'split', abierto: null, replica: null, sel: {}, over: {}, root: null, borrador: null, aviso: null, diff: false };
const sucio = () => !!st.abierto && st.borrador !== null && st.borrador !== st.abierto.markdown;

// Diff por líneas (LCS) entre lo guardado y el borrador
function diffHTML(a, b) {
  const x = a.split('\n'), y = b.split('\n'), n = x.length, m = y.length;
  if (n * m > 4e6) return '<div class="small muted">Fichero demasiado grande para mostrar el diff.</div>';
  const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const out = []; let i = 0, j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && x[i] === y[j]) { i++; j++; }
    else if (j < m && (i >= n || L[i][j + 1] >= L[i + 1][j])) out.push(`<div class="df-add">+ ${E(y[j++])}</div>`);
    else out.push(`<div class="df-del">- ${E(x[i++])}</div>`);
  }
  return out.length ? `<pre class="df">${out.join('')}</pre>` : '<div class="small muted">Sin cambios respecto a lo guardado.</div>';
}
// Aviso en línea (sustituye a confirm()): se ejecuta ok() al aceptar
function pedir(texto, ok) { st.aviso = { texto, ok }; pintar(); }

export const motorMontado = () => !!st.root?.isConnected;

async function cargar() {
  try { st.lista = await getJson('/api/motor/lista'); } catch (e) { st.lista = { error: e.message }; }
  pintar();
}
async function cargarReplica() {
  try { st.replica = await getJson('/api/motor/replica'); } catch (e) { toast(e.message, 'bad'); }
  pintar();
}

function pintar() {
  const r = st.root; if (!r?.isConnected) return;
  const L = st.lista;
  if (!L) { r.innerHTML = '<div class="card muted">Cargando…</div>'; return; }
  if (L.error) { r.innerHTML = `<div class="card alert" role="alert">${E(L.error)}</div>`; return; }
  const t = TIPOS.find(x => x[0] === st.tipo);
  const tabs = `<div class="dview" role="tablist" aria-label="Qué editar">${TIPOS.map(([k, l]) => `<button class="tab" role="tab" type="button" data-mt="${k}" aria-selected="${st.tipo === k}">${E(l)}</button>`).join('')}</div>`;
  const ficheros = L[CLAVE[st.tipo]];
  const lista = `<ul class="list">${ficheros.map(f => `<li class="golink" tabindex="0" role="button" data-mf="${E(f)}"><div class="main">${E(f)}</div></li>`).join('') || '<li class="muted small">Sin ficheros</li>'}</ul>`;
  const a = st.abierto && st.abierto.tipo === st.tipo
    ? `<div class="docs solo"><div class="dmain"><div class="dbar"><span class="muted small">${E(st.abierto.rel)}</span> ${sucio() ? '<span class="chip warn">● sin guardar</span>' : ''}<span class="sp"></span>
      ${[['edit', 'Editar'], ['split', 'Dividido'], ['read', 'Leer']].map(([k, l]) => `<button class="btn sec sm${st.modo === k ? ' on' : ''}" type="button" data-mmodo="${k}">${l}</button>`).join('')}
      <button class="btn sm" type="button" data-m="guardar"${sucio() ? '' : ' disabled'} title="Guarda con copia de seguridad">Guardar</button><button class="btn sec sm" type="button" data-m="diff"${sucio() ? '' : ' disabled'}>${st.diff ? 'Ocultar cambios' : 'Ver cambios'}</button></div>
      ${st.modo !== 'read' ? `<div class="dfmt">${barraFormato()}</div>` : ''}
      <div class="dpanes ${st.modo}">${st.modo !== 'read' ? `<textarea id="m-txt" spellcheck="false" aria-label="Contenido Markdown">${E(st.borrador ?? st.abierto.markdown)}</textarea>` : ''}${st.modo !== 'edit' ? `<div id="m-pv" class="md" aria-label="Vista previa">${previaHTML(st.borrador ?? st.abierto.markdown)}</div>` : ''}</div>
      ${st.diff && sucio() ? diffHTML(st.abierto.markdown, st.borrador) : ''}</div></div>` : '';
  const rep = st.tipo === 'plantilla' ? replicaHTML() : '';
  const aviso = st.aviso ? `<div class="card alert" role="alertdialog" aria-label="Confirmación" style="margin-bottom:10px"><div>${E(st.aviso.texto)}</div><div class="actions" style="margin-top:8px"><button class="btn sm" type="button" data-m="aviso-ok">Continuar</button><button class="btn sec sm" type="button" data-m="aviso-no">Cancelar</button></div></div>` : '';
  r.innerHTML = `${tabs}<div class="sub" style="margin-bottom:10px">${E(t[2])}</div>${aviso}<div class="grid cols2"><div class="card">${lista}</div><div>${a || '<div class="card muted small">Elige un fichero para editarlo.</div>'}</div></div>${rep}`;
  if (st.aviso) r.querySelector('[data-m="aviso-ok"]')?.focus();
}

function replicaHTML() {
  if (!st.replica) return '<div class="card" style="margin-top:12px"><div class="label">Replicar a proyectos</div><div class="small muted">Compara la plantilla con cada proyecto antes de tocar nada.</div><div class="actions" style="margin-top:8px"><button class="btn sec sm" type="button" data-m="comparar">Comparar con los proyectos</button></div></div>';
  return `<div class="card" style="margin-top:12px"><div class="label">Replicar a proyectos</div>
    <div class="small muted">«Actualizable»: el proyecto no lo tocó, se actualiza solo. «Personalizado»: lo cambió el proyecto; por defecto no se pisa. Siempre se guarda copia de seguridad.</div>
    ${st.replica.map(p => `<div class="group" style="margin-top:10px"><b>${E(p.proyecto)}</b></div><ul class="list">${p.ficheros.filter(f => f.estado !== 'igual').map(f => {
      const k = `${p.proyecto}|${f.rel}`, per = f.estado === 'personalizado';
      return `<li><label class="chk small"><input type="checkbox" data-mr="${E(k)}"${st.sel[k] ?? !per ? ' checked' : ''}> ${E(f.rel)}</label> ${chip(...ESTADO[f.estado])}${per ? `<label class="chk small"><input type="checkbox" data-mo="${E(k)}"${st.over[k] ? ' checked' : ''}> sobrescribir lo personalizado</label>` : ''}</li>`;
    }).join('') || '<li class="muted small">Al día</li>'}</ul><div class="actions"><button class="btn sm" type="button" data-m="replicar" data-p="${E(p.proyecto)}">Replicar a ${E(p.proyecto)}</button></div>`).join('')}
    <div class="actions" style="margin-top:8px"><button class="btn sec sm" type="button" data-m="comparar">Volver a comparar</button></div></div>`;
}

export function mountMotor(root) {
  const nuevo = st.root !== root;
  st.root = root;
  if (nuevo) {
    addEventListener('beforeunload', e => { if (sucio()) { e.preventDefault(); e.returnValue = ''; } });
    root.addEventListener('click', async ev => {
      const t = ev.target.closest('[data-mt],[data-mf],[data-m],[data-mmodo],[data-dfmt]'); if (!t) return;
      if (t.dataset.mmodo) { st.modo = t.dataset.mmodo; pintar(); return; }
      if (t.dataset.dfmt) { const ta = root.querySelector('#m-txt'); if (ta) { aplicarFormato(ta, t.dataset.dfmt); ta.dispatchEvent(new Event('input', { bubbles: true })); } return; }
      try {
        const abrir = async rel => { st.abierto = await getJson(`/api/motor/leer?tipo=${st.tipo}&rel=${encodeURIComponent(rel)}`); st.borrador = null; st.diff = false; st.aviso = null; pintar(); };
        const dir = 'Hay cambios sin guardar; si continúas se pierden.';
        if (t.dataset.mt) { const go = () => { st.tipo = t.dataset.mt; st.abierto = null; st.borrador = null; st.diff = false; st.aviso = null; pintar(); }; if (sucio()) pedir(dir, go); else go(); }
        else if (t.dataset.mf) { if (sucio()) pedir(dir, () => abrir(t.dataset.mf)); else await abrir(t.dataset.mf); }
        else if (t.dataset.m === 'aviso-ok') { const f = st.aviso?.ok; st.aviso = null; await f?.(); if (!st.aviso) pintar(); }
        else if (t.dataset.m === 'aviso-no') { st.aviso = null; pintar(); }
        else if (t.dataset.m === 'diff') { st.diff = !st.diff; pintar(); }
        else if (t.dataset.m === 'guardar') {
          const md = root.querySelector('#m-txt').value;
          const r = await postJson('/api/motor/guardar', { tipo: st.abierto.tipo, rel: st.abierto.rel, markdown: md, version: st.abierto.version });
          st.abierto.version = r.version; st.abierto.markdown = md; st.borrador = null; st.diff = false; toast(r.replica); st.replica = null; pintar();
        }
        else if (t.dataset.m === 'comparar') await cargarReplica();
        else if (t.dataset.m === 'replicar') {
          const p = t.dataset.p, pr = st.replica.find(x => x.proyecto === p);
          const ficheros = pr.ficheros.filter(f => f.estado !== 'igual' && (st.sel[`${p}|${f.rel}`] ?? f.estado !== 'personalizado')).map(f => f.rel);
          const sobre = pr.ficheros.some(f => st.over[`${p}|${f.rel}`] && ficheros.includes(f.rel));
          if (!ficheros.length) return toast('No hay ficheros seleccionados', 'warn');
          const noPers = sobre ? ficheros : ficheros.filter(rel => pr.ficheros.find(f => f.rel === rel).estado !== 'personalizado');
          pedir(`Replicar ${noPers.length} fichero(s) a ${p}${sobre ? ' (incluye sobrescribir personalizados)' : ''}. Se guarda copia de seguridad.`, async () => {
            try {
              const r = await postJson('/api/motor/replicar', { project: p, ficheros: noPers, sobrescribirPersonalizados: sobre, confirmar: true });
              toast(`${r.replicados.length} replicado(s), ${r.omitidos.length} omitido(s)`); await cargarReplica();
            } catch (e) { toast(e.message, 'bad'); }
          });
        }
      } catch (e) { toast(e.message, 'bad'); }
    });
    root.addEventListener('input', ev => {
      if (ev.target.id !== 'm-txt') return;
      const antes = sucio(); st.borrador = ev.target.value;
      const pv = root.querySelector('#m-pv'); if (pv) pv.innerHTML = previaHTML(st.borrador);
      if (antes !== sucio()) { const { selectionStart: s, selectionEnd: e2 } = ev.target; pintar(); const n = root.querySelector('#m-txt'); n?.focus(); n?.setSelectionRange(s, e2); }
    });
    root.addEventListener('change', ev => {
      const t = ev.target;
      if (t.dataset.mr) st.sel[t.dataset.mr] = t.checked;
      if (t.dataset.mo) st.over[t.dataset.mo] = t.checked;
    });
  }
  if (!st.lista) cargar(); else pintar();
}
