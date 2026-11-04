// Pestaña Diseño: estado de cada etapa leído de la bóveda + carga de datos (solo añade ficheros nuevos).
import { $, E, chip, chipGo, postJson, postConPlan, toast, confirmTaskDiscard, mdLink } from './ui.js';
import { goAttrs } from './nav.js';
import { DESIGN_STAGES, DESIGN_PROMPTS } from './stages.js';
import { openParteDialog } from './estado.js';
import { coBtn } from './consola.js';

export const designStates = d => DESIGN_STAGES.map(s => d.stages[s.key].estado);          // ok | wip | empty
export const designDetails = d => DESIGN_STAGES.map(s => d.stages[s.key].resumen);
export const designNextIndex = d => DESIGN_STAGES.findIndex(s => s.key === d.siguiente);

const EST = { ok: ['Hecho', 'ok'], wip: ['En borrador', 'wip'], empty: ['Pendiente', ''] };
// Etiqueta de cada etapa: la que toca es «Siguiente» (única animada); las vacías posteriores, «Bloqueada por <etapa previa>»
export function stageLabel(d, key) {
  const i = DESIGN_STAGES.findIndex(s => s.key === key), n = designNextIndex(d), est = d.stages[key].estado;
  if (key === d.siguiente) return ['Siguiente', 'next'];
  if (n >= 0 && i > n && est === 'empty' && d.stages[DESIGN_STAGES[i - 1].key].estado !== 'ok') return [`Bloqueada por ${DESIGN_STAGES[i - 1].nombre}`, 'blocked'];
  return EST[est];
}
const kb = n => (n < 1024 ? `${n} B` : n < 1048576 ? `${Math.round(n / 1024)} KB` : `${(n / 1048576).toFixed(1)} MB`);

// El nombre/título abre el documento en el editor del panel (ruta relativa a la bóveda); «Ficha» abre su ficha si la tiene
function docRow(name, doc, extra = '', abre = '') {
  const ruta = typeof doc === 'string' ? doc : doc.ruta;
  return `<li><span class="dot ok"></span><div class="main"><div class="docname">${mdLink(name, doc)}</div>${extra ? `<div class="sub">${extra}</div>` : ''}</div>
    <div class="docact">${abre ? `<button class="lnk" type="button" ${abre} title="Abrir la ficha">Ficha</button>` : ''}
    <button class="lnk" type="button" data-act="copy" data-text="${E(ruta)}" title="Copiar la ruta del fichero">Copiar ruta</button></div></li>`;
}
function pageControl(d, key) {
  const p = d.paginacion?.[key];
  if (!p || p.pages <= 1) return '';
  return `<div class="opag" role="navigation" aria-label="Páginas de ${E(key)}"><button class="btn sm sec" type="button" data-dpage="${E(key)}" data-page="${p.page - 1}" ${p.page <= 1 ? 'disabled' : ''}>‹ Anterior</button><span class="small muted">${p.desde}–${p.hasta} de ${p.total} · página ${p.page} de ${p.pages}</span><button class="btn sm sec" type="button" data-dpage="${E(key)}" data-page="${p.page + 1}" ${p.page >= p.pages ? 'disabled' : ''}>Siguiente ›</button></div>`;
}
function docList(rows, d, key) {
  if (!rows.length) return '<div class="muted small">Todavía no hay documentos.</div>';
  return `<ul class="list docs">${rows.join('')}</ul>${pageControl(d, key)}`;
}
const promptHint = key => DESIGN_PROMPTS[key]
  ? `<div class="cmd">${coBtn(DESIGN_PROMPTS[key].file, DESIGN_PROMPTS[key].nota || '')}</div>` : '';
const btn = (act, label, cls = 'sec') => `<button class="btn ${cls} sm" type="button" data-act="${act}">${E(label)}</button>`;

function designParts(d) {
  const phaseAttrs = d.fase && d.fase !== 'todas' ? { fase: d.fase } : {};
  const nav = opts => goAttrs({ ...opts, ...phaseAttrs });
  const sig = DESIGN_STAGES.find(s => s.key === d.siguiente);
  const D = d.docs, S = d.stages;
  const card = (key, body, actions) => {
    const def = DESIGN_STAGES.find(s => s.key === key), [lbl, cls] = stageLabel(d, key);
    return `<div class="card dcard fit${key === d.siguiente ? ' is-next' : ''}" data-stage="${E(key)}"><div class="dhead"><div class="h3">${E(def.nombre)}</div>${chip(lbl, cls)}</div>
      <div class="muted small">${E(S[key].resumen)}</div>${body}${promptHint(key)}<div class="actions">${actions}</div></div>`;
  };
  const specRows = D.specs.map(s => {
    const abre = nav({ go: 'specs', id: s.id });
    const est = s.factory ? chipGo('autogenerada', '', nav({ go: 'specs', filtro: 'todas' }), 'Ver todas las specs') : chipGo(s.estado, s.aprobada ? 'ok' : 'warn', nav({ go: 'specs', filtro: s.aprobada ? 'Aprobada' : 'Borrador' }), `Ver las specs en estado ${s.aprobada ? 'Aprobada' : 'Borrador'}`);
    const extra = `${est} ${chipGo(`${s.fr} FR`, '', abre, `Abrir la ficha de ${s.id}`)} ${chipGo(`${s.sc} SC`, '', abre, `Abrir la ficha de ${s.id}`)}${s.aclaraciones ? ' ' + chipGo(`${s.aclaraciones} dudas`, 'warn', abre, `Abrir la ficha de ${s.id}`) : ''}`;
    return docRow(`${s.id} · ${s.titulo || s.nombre}`, s, extra, abre);
  });
  // Chips del wiki: todos abren el visor; los que están a 0 salen atenuados con «+» para crear la primera nota
  const wikiChips = Object.entries(D.wiki).map(([k, n]) => n
    ? `<button class="chip chipbtn" type="button" data-wiki="${E(k)}" title="Leer ${E(k)} en el wiki">${E(k)} ${n}</button>`
    : `<span class="chip dim" title="Aún no hay notas en wiki/${E(k)}">${E(k)} 0<button class="chipadd" type="button" data-act="wiki-new" data-carpeta="wiki/${E(k)}" title="Crear la primera nota en wiki/${E(k)}" aria-label="Crear la primera nota en ${E(k)}">+</button></span>`).join(' ');
  const dudasChip = D.dudas
    ? `<button class="chip chipbtn warn" type="button" data-wiki="dudas" title="Ver las dudas pendientes de revisar"><b aria-hidden="true">!</b> ${D.dudas} dudas</button>`
    : `<button class="chip chipbtn dim" type="button" data-wiki="dudas" title="No hay dudas pendientes">0 dudas</button>`;
  const tecRows = (D.tecDocs || D.tec.map(nombre => ({ nombre, ruta: `03_Arquitectura_y_Codigo/${nombre}` }))).map(t => docRow(t.titulo || t.nombre, t, t.fases?.length ? t.fases.map(f => chip(f)).join(' ') : ''));
  const avisos = d.avisos?.length ? `<details class="card avisos"><summary><span class="chip warn">${d.paginacion?.avisos?.total ?? d.avisos.length}</span> aviso(s) de calidad: documentos, FR o RF sin título</summary><ul class="list">${d.avisos.map(a => `<li><span class="chip">${E(a.tipo.toUpperCase())}</span> ${mdLink(a.texto, a)}</li>`).join('')}</ul></details>${pageControl(d, 'avisos')}` : '';
  const cards = [
    card('propuesta',
      docList(D.propuestas.map(p => docRow(p.titulo || p.nombre, p)), d, 'propuestas') +
      `<div class="sub" style="margin-top:8px">Material subido: ${D.inputs.length ? D.inputs.map(i => `${E(i.nombre)} (${kb(i.size)})`).join(' · ') : 'ninguno'} · ${D.inputsTotal ?? D.inputs.length} en total</div>${pageControl(d, 'inputs')}`,
      btn('upload', '+ Subir material') + btn('new:propuesta', '+ Nueva propuesta')),
    card('wiki', `<div class="chips">${wikiChips}${dudasChip}</div>`, `<button class="btn sec sm" type="button" data-wiki="indice">Abrir el wiki</button>`),
    card('requisitos', docList(D.reqs.map(r => docRow(r.titulo || r.nombre, r, chip(`${r.rf} RF`))), d, 'reqs'), btn('new:req', '+ Nuevo REQ')),
    card('specs', docList(specRows, d, 'specs'), btn('new:spec', '+ Nueva spec')),
    card('arquitectura', docList(tecRows, d, 'tecDocs'), ''),
    card('backlog',
      `<div class="chips">${chipGo(`${d.cola.pendientes} en cola`, d.cola.pendientes ? 'wip' : '', nav({ go: 'tareas', filtro: 'En cola' }), 'Ver las tareas en cola')}${chipGo(`${d.cola.hechas} hechas`, d.cola.hechas ? 'ok' : '', nav({ go: 'tareas', filtro: 'Hecha' }), 'Ver las tareas hechas')}${d.cola.bloqueadas ? chipGo(`${d.cola.bloqueadas} bloqueadas`, 'warn', nav({ go: 'tareas', filtro: 'Bloqueada' }), 'Ver las tareas bloqueadas') : ''}</div>` +
      ((d.handoffTotal ?? d.handoff.length) ? `<div class="sub" style="margin-top:8px"><button class="lnk" type="button" ${nav({ go: 'tareas', filtro: 'Sin enviar' })}>${d.handoffTotal ?? d.handoff.length} tarea(s) del TEC aún sin enviar</button></div>` : ''),
      btn('new:tarea', '+ Nueva tarea') + `<button class="btn sm" type="button" data-act="handoff" ${d.handoffTotal ?? d.handoff.length ? '' : 'disabled'}>Enviar a Desarrollo${(d.handoffTotal ?? d.handoff.length) ? ` (${d.handoffTotal ?? d.handoff.length})` : ''}</button>`),
  ];
  const nHand = d.handoffTotal ?? d.handoff.length;
  const backlog = () => {
    const grupos = [];
    for (const h of d.handoff) { const k = h.fase || 'Sin fase'; let g = grupos.find(x => x.fase === k); if (!g) grupos.push(g = { fase: k, items: [] }); g.items.push(h); }
    const filas = g => `<ul class="list">${g.items.map(h => `<li><span class="dot ${h.specAprobada === false || h.enEspera ? 'warn' : 'wip'}"></span><div class="main"><div class="tname"><b>${E(h.id)}</b> · ${E(h.titulo)}</div><div class="sub">${h.spec ? `${E(h.spec)} ${h.specAprobada ? '✔ aprobada' : '⏳ sin aprobar (esperará)'}` : 'sin spec: la factory la escribirá'}${h.dependeDe?.length ? ` · depende de ${E(h.dependeDe.join(', '))}` : ''}${h.enEspera ? ' · en espera' : ''}</div></div>${chip('Sin enviar', 'wip')}</li>`).join('')}</ul>`;
    return `<div class="card backlog-panel"><div class="dhead"><div class="h3">Backlog del TEC · tareas por fase</div>${chip(`${nHand} sin enviar`, nHand ? 'wip' : 'ok')}</div>
      <div class="muted small">Estas son las tareas de la tabla Backlog del TEC. «Enviar a Desarrollo» las deja en la cola; no arranca el motor ni gasta cuota.</div>
      <div class="chips" style="margin:8px 0">${chipGo(`${d.cola.pendientes} en cola`, d.cola.pendientes ? 'wip' : '', nav({ go: 'tareas', filtro: 'En cola' }), 'Ver las tareas en cola')}${chipGo(`${d.cola.hechas} hechas`, d.cola.hechas ? 'ok' : '', nav({ go: 'tareas', filtro: 'Hecha' }), 'Ver las tareas hechas')}</div>
      ${grupos.length ? grupos.map(g => `<div class="group">${E(g.fase)} · ${g.items.length} tarea(s)</div>${filas(g)}`).join('') : '<div class="muted small">No hay tareas pendientes de enviar.</div>'}
      <div class="actions">${btn('new:tarea', '+ Nueva tarea')}<button class="btn sm" type="button" data-act="handoff" ${nHand ? '' : 'disabled'}>Enviar a Desarrollo${nHand ? ` (${nHand})` : ''}</button></div></div>`;
  };
  const vistaBar = `<div class="dview" role="tablist" aria-label="Vista de Diseño"><button class="tab" role="tab" type="button" data-dview="etapas" aria-selected="${vistaDiseno === 'etapas'}">Etapas</button><button class="tab" role="tab" type="button" data-dview="backlog" aria-selected="${vistaDiseno === 'backlog'}">Backlog${nHand ? ` <span class="nn">${nHand}</span>` : ''}</button></div>`;
  const sg = (cls, inner, attrs = '') => `<span class="sig ${cls}${attrs ? ' golink' : ''}"${attrs}><i></i>${inner}</span>`;
  const faseSel = d.fases?.length ? `<span class="sig ok" title="Propuesta, material y wiki son contexto compartido. Requisitos, specs y backlog se calculan por fase; «listo» no aprueba el resultado de negocio."><i></i><label for="design-phase">Fase</label><span class="psel fsel"><select id="design-phase"><option value="todas"${d.fase === 'todas' ? ' selected' : ''}>Resumen global</option>${d.fases.map(f => `<option value="${E(f.codigo)}"${d.fase === f.codigo ? ' selected' : ''}>${E(f.nombre)}</option>`).join('')}</select></span></span>` : '';
  const sigAccion = sig
    ? sg('warn', `Siguiente acción <b>${E(sig.nombre)} · ${E(sig.corto)}</b>`, ` tabindex="0" role="button" data-stage-go="${E(sig.key)}" title="${E(sig.que)} · pulsa para ir a su tarjeta"`)
    : sg('ok', 'Diseño <b>completo</b>', ` title="Las tareas del TEC ya están en la cola de Desarrollo"`);
  const nDudas = D.dudas || 0;
  const cabecera = `<div class="signals" role="status" aria-label="Señales del diseño">${faseSel}${sigAccion}${sg(nDudas ? 'warn' : 'ok', `Dudas <b>${nDudas}</b>`, ` tabindex="0" role="button" data-wiki="dudas" title="Ver las dudas pendientes"`)}${sg(nHand ? 'warn' : 'ok', `Sin enviar <b>${nHand}</b>`, ` tabindex="0" role="link" ${nav({ go: 'tareas', filtro: 'Sin enviar' })} title="Ver las tareas sin enviar"`)}</div>`;
  return { cabecera, cuerpo: `${avisos}${vistaBar}${vistaDiseno === 'backlog' ? backlog() : `<div class="grid dgrid">${cards.join('')}</div>`}` };
}
export const designCabeceraHTML = d => designParts(d).cabecera;
export const designHTML = d => designParts(d).cuerpo;

let vistaDiseno = 'etapas';
export const getDesignView = () => vistaDiseno;
export const setDesignView = v => { vistaDiseno = v === 'backlog' ? 'backlog' : 'etapas'; };

// ---------- diálogos de carga ----------
const field = (id, label, input) => `<label for="${id}">${label}</label>${input}`;
const phaseField = (ctx, required = false) => field('f-phase', 'Fase del incremento (F0, F1…)', `<input id="f-phase" name="fase" value="${E(/^F\d+[a-z]?$/.test(ctx.d.fase) ? ctx.d.fase : '')}" pattern="F[0-9]+[a-z]?" maxlength="12"${required ? ' required' : ''} placeholder="F1">`);
const FORMS = {
  upload: () => ({ titulo: 'Subir material', ayuda: 'Se guarda en inputs_cliente/ con la fecha de hoy. Nunca se sobrescribe nada.',
    html: field('f-file', 'Ficheros (md, txt, csv, json, pdf, docx, xlsx, pptx, png, jpg · máx. 10 MB cada uno)', '<input id="f-file" name="files" type="file" multiple required>') }),
  'new:propuesta': () => ({ titulo: 'Nueva propuesta', ayuda: 'Crea PROP-NN desde la plantilla comercial de la bóveda.',
    html: field('f-t', 'Cliente o título', '<input id="f-t" name="titulo" required maxlength="120" autocomplete="off">') }),
  'new:req': ctx => ({ titulo: 'Nuevo documento de requisitos', ayuda: 'Crea REQ-Fn-NN para esta fase sin sobrescribir requisitos previos. Define qué mejora de negocio se espera, no solo funcionalidades.',
    html: field('f-t', 'Título', '<input id="f-t" name="titulo" required maxlength="120" autocomplete="off">') + phaseField(ctx, true) +
      field('f-result', 'Resultado de negocio esperado de la fase', '<textarea id="f-result" name="resultado" required rows="3" maxlength="1000" placeholder="Qué mejora observable obtiene el usuario; si falta una métrica, indícala como pendiente"></textarea>') }),
  'new:spec': ctx => ({ titulo: 'Nueva spec', ayuda: 'Crea SPEC-NNN en Borrador con el siguiente número libre. Se aprueba después con spec_revision.',
    html: field('f-t', 'Nombre de la función', '<input id="f-t" name="titulo" required maxlength="120" autocomplete="off">') +
      phaseField(ctx) +
      field('f-rf', 'Requisito (opcional, p. ej. RF-03)', '<input id="f-rf" name="rf" maxlength="10" placeholder="RF-03" autocomplete="off">') +
      field('f-o', 'Origen (opcional)', '<input id="f-o" name="origen" maxlength="120" placeholder="reunión del 12/10, nota de inputs…" autocomplete="off">') }),
  'new:tarea': ctx => ({ titulo: 'Nueva tarea', ayuda: 'Se crea en la cola de Desarrollo. Si citas una spec, la factory espera a que esté Aprobada y la usa sin volver a especificar.',
    html: field('f-t', 'Título', '<input id="f-t" name="titulo" required maxlength="120" autocomplete="off">') +
      field('f-q', 'Qué se pide', '<textarea id="f-q" name="que" rows="3" maxlength="4000"></textarea>') +
      field('f-c', 'Criterios de «hecho» (uno por línea)', '<textarea id="f-c" name="criterios" rows="3" placeholder="Test: …&#10;Tests en verde"></textarea>') +
      field('f-r', 'Riesgo', '<select id="f-r" name="riesgo"><option value="bajo">Bajo</option><option value="alto">Alto (revisión humana)</option></select>') +
      field('f-s', 'Spec de Diseño (opcional)', `<select id="f-s" name="spec"><option value="">— ninguna: la factory escribe su spec —</option>${ctx.d.docs.specs.filter(s => !s.factory).map(s => `<option value="${E(s.id)}">${E(s.id)} · ${E(s.titulo)} (${E(s.estado)})</option>`).join('')}</select>`) }),
  handoff: ctx => {
    // Orden de ejecución sugerido (el servidor ya los trae por fase y dependencias): se agrupan por fase, cada una con su casilla
    const grupos = [];
    for (const h of ctx.d.handoff) { const k = h.fase || 'Sin fase'; let g = grupos.find(x => x.fase === k); if (!g) grupos.push(g = { fase: k, items: [] }); g.items.push(h); }
    const fila = h => `<div class="hrow"><label class="chk"><input type="checkbox" name="ids" value="${E(h.id)}"${h.enEspera || h.manual ? ' data-espera="1"' : ''} ${h.specAprobada === false || h.enEspera || h.manual ? '' : 'checked'}>
      <span class="hmain"><span class="hprio" title="Orden de ejecución sugerido">#${h.prioridad}</span> <b>${E(h.id)}</b> · ${E(h.titulo)}${h.manual ? ` <span class="chip warn" title="El TEC la marca para ${E(h.entorno)}: la hace una persona y la factory no la ejecutará">${E(h.entorno)} manual</span>` : ''}${h.enEspera ? ' <span class="chip warn" title="Marcada en espera: no se marca sola; márcala tú para enviarla y se reanuda">en espera</span>' : ''}<span class="sub">${h.enEspera && h.motivoEspera ? `${E(h.motivoEspera)} · ` : ''}${h.spec ? `${E(h.spec)} ${h.specAprobada ? '✔ aprobada' : '⏳ sin aprobar (esperará)'}` : 'sin spec: la factory la escribirá'}${h.dependeDe.length ? ` · depende de ${E(h.dependeDe.join(', '))}` : ''}</span></span></label>
      <label class="chk small"><input type="checkbox" name="altos" value="${E(h.id)}"> riesgo alto</label></div>`;
    return { titulo: 'Enviar a Desarrollo', ayuda: 'Crea en la cola las tareas del TEC que aún no están, en el orden sugerido (por fase y dependencias). Las que citan una spec sin aprobar esperarán; vienen sin marcar.',
      html: `<div class="hbar"><label class="chk"><input type="checkbox" id="h-all"> <b>Seleccionar todas</b></label><span class="hcount muted small" id="h-count"></span>
        <label class="chk small"><input type="checkbox" id="h-ok"> solo con spec aprobada o sin spec</label></div>
        <div class="hbar hdesc"><input id="h-motivo" type="text" placeholder="Motivo obligatorio al descartar; nota opcional al cerrar" maxlength="200" aria-label="Motivo del descarte o nota de cierre"><button class="btn sec sm" type="button" id="h-hechas" title="Se hicieron a mano o con otra herramienta: cuentan como hechas y no se envían">Marcar como hechas</button><button class="btn sec sm" type="button" id="h-desc" title="Quita las marcadas de esta lista (no se envían); se pueden restaurar desde Tareas → Descartadas">Descartar las marcadas</button></div>
        <div class="hand">${grupos.map(g => `<div class="hgrp"><label class="chk hgh"><input type="checkbox" data-hfase> <b>${E(g.fase)}</b> <span class="muted small">· ${g.items.length} tarea(s)</span></label>${g.items.map(fila).join('')}</div>`).join('')}</div>`,
      init(form) {
        const ids = () => [...form.querySelectorAll('input[name="ids"]')];
        const sinEspera = () => ids().filter(i => !i.dataset.espera);                 // «seleccionar todas» y las casillas de fase no marcan las que están en espera
        const sync = () => {
          const t = sinEspera(), n = t.filter(i => i.checked).length, nTodas = ids().filter(i => i.checked).length;
          const all = form.querySelector('#h-all'); all.checked = n === t.length && t.length > 0; all.indeterminate = n > 0 && n < t.length;
          form.querySelectorAll('.hgrp').forEach(g => { const xs = [...g.querySelectorAll('input[name="ids"]')], c = xs.filter(i => i.checked).length, f = g.querySelector('[data-hfase]'); f.checked = c === xs.length; f.indeterminate = c > 0 && c < xs.length; });
          form.querySelector('#h-count').textContent = `${nTodas} de ${ids().length} seleccionadas`;
          form.querySelector('#dlg-ok').disabled = nTodas === 0; form.querySelector('#h-desc').disabled = nTodas === 0; form.querySelector('#h-hechas').disabled = nTodas === 0;
        };
        form.addEventListener('change', e => {
          if (e.target.id === 'h-all') sinEspera().forEach(i => { i.checked = e.target.checked; });
          else if (e.target.dataset.hfase !== undefined) e.target.closest('.hgrp').querySelectorAll('input[name="ids"]').forEach(i => { if (!i.dataset.espera) i.checked = e.target.checked; });
          else if (e.target.id === 'h-ok') { const ok = new Set(ctx.d.handoff.filter(h => h.specAprobada !== false && !h.enEspera && !h.manual).map(h => h.id)); ids().forEach(i => { i.checked = e.target.checked ? ok.has(i.value) : false; }); }
          sync();
        });
        form.querySelector('#h-hechas').addEventListener('click', async () => {
          const marcadas = ids().filter(i => i.checked).map(i => i.value);
          if (!marcadas.length || (marcadas.length === 1 && !confirm('¿Marcar la tarea como hecha? Se hizo fuera de la factory: cuenta como hecha en su spec y en el avance y no se enviará.'))) return;
          try {
            const r = await postConPlan('/api/tareas/cerrar', 'cerrar', { project: ctx.project, ids: marcadas, motivo: form.querySelector('#h-motivo').value });
            if (!r) return;
            form.closest('dialog').close('ok');
            toast(`${r.cerradas.length} marcada(s) como hechas${r.omitidas.length ? ` · ${r.omitidas.length} omitida(s)` : ''}`);
            ctx.refresh();
          } catch (err) { form.querySelector('#dlg-err').textContent = err.message; }
        });
        form.querySelector('#h-desc').addEventListener('click', async () => {
          const marcadas = ids().filter(i => i.checked).map(i => i.value);
          if (!marcadas.length) return;
          try {
            const motivo = confirmTaskDiscard(marcadas, form.querySelector('#h-motivo').value);
            if (motivo === null) return;
            const r = await postConPlan('/api/tareas/descartar', 'descartar', { project: ctx.project, ids: marcadas, motivo, confirmar: true });
            if (!r) return;
            form.closest('dialog').close('ok');
            toast(`${r.descartadas.length} descartada(s)${r.omitidas.length ? ` · ${r.omitidas.length} omitida(s)` : ''}`);
            ctx.refresh();
          } catch (err) { form.querySelector('#dlg-err').textContent = err.message; }
        });
        sync();
      } };
  },
};

function toB64(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onerror = () => reject(new Error(`No se pudo leer ${file.name}`));
    r.onload = () => { const bytes = new Uint8Array(r.result); let s = ''; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000)); resolve(btoa(s)); };
    r.readAsArrayBuffer(file);
  });
}

export function openDialog(kind, ctx) {
  const def = FORMS[kind]?.(ctx);
  if (!def) return;
  const dlg = $('dlg');
  dlg.innerHTML = `<form method="dialog" class="form"><div class="eyebrow">Diseño · ${E(ctx.project)}</div><div class="h1s">${E(def.titulo)}</div>
    <p class="muted small">${E(def.ayuda)}</p>${def.html}<div class="err" id="dlg-err" role="alert"></div>
    <div class="actions end"><button class="btn sec sm" type="button" data-cancel>Cancelar</button><button class="btn sm" id="dlg-ok" type="submit" value="ok">${kind === 'upload' ? 'Subir' : kind === 'handoff' ? 'Enviar' : 'Crear'}</button></div></form>`;
  const form = dlg.querySelector('form');
  def.init?.(form);
  form.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel'));
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const ok = $('dlg-ok'); ok.disabled = true; $('dlg-err').textContent = '';
    try {
      const fd = new FormData(form);
      let msg;
      if (kind === 'upload') {
        const files = fd.getAll('files').filter(f => f.size);
        for (const f of files) await postJson('/api/design/upload', { project: ctx.project, filename: f.name, contentBase64: await toB64(f) });
        msg = `${files.length} fichero(s) subido(s)`;
      } else if (kind === 'handoff') {
        const r = await postConPlan('/api/design/handoff', 'handoff', { project: ctx.project, ids: fd.getAll('ids'), altos: fd.getAll('altos') });
        if (!r) { ok.disabled = false; return; }
        msg = `${r.creadas.length} tarea(s) enviada(s) a Desarrollo${r.omitidas.length ? ` · ${r.omitidas.length} omitida(s)` : ''}`;
      } else {
        const fields = Object.fromEntries([...fd.entries()].map(([k, v]) => [k, String(v)]));
        const r = await postJson('/api/design/new', { project: ctx.project, kind: kind.split(':')[1], fields });
        msg = `Creado ${r.creado.split('/').pop()}`;
      }
      dlg.close('ok');
      toast(msg);
      ctx.refresh();
    } catch (err) {
      $('dlg-err').textContent = err.message;
      ok.disabled = false;
    }
  });
  dlg.showModal();
  dlg.querySelector('input:not([type=checkbox]),textarea,select')?.focus();
}

// ---------- modo foco: etapa del tren ↔ su tarjeta ----------
let foco = null;
export function salirFoco() {
  if (!foco) return;
  clearTimeout(foco.t);
  foco.root.classList.remove('stage-focus');
  foco.root.querySelectorAll('.dcard.focus-on').forEach(c => c.classList.remove('focus-on', 'pulse'));
  foco.asm?.via(-1);
  foco = null;
}
export const focoActivo = () => foco?.key || '';
// Primer clic: oscurece el resto, ilumina la vía hasta la etapa y centra su tarjeta. Segundo clic en la misma etapa: abre su contenido.
export function enfocarEtapa(root, key, asm, abrir, { reaplicar = false } = {}) {
  const i = DESIGN_STAGES.findIndex(s => s.key === key);
  const card = root?.querySelector(`.dcard[data-stage="${key}"]`);
  if (i < 0 || !card) return false;
  if (foco?.key === key && !reaplicar) { salirFoco(); abrir?.(key); return true; }
  salirFoco();
  const quieto = reaplicar || globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  root.classList.add('stage-focus'); card.classList.add('focus-on'); asm?.via(i);
  if (!quieto) card.classList.add('pulse');
  if (!reaplicar) card.scrollIntoView?.({ behavior: quieto ? 'auto' : 'smooth', block: 'center' });
  foco = { root, key, asm, t: setTimeout(() => card.classList.remove('pulse'), 1500) };
  return true;
}
// Qué abre cada etapa en el segundo clic
export const STAGE_OPEN = { propuesta: 'new:propuesta', wiki: 'wiki', requisitos: 'new:req', specs: 'new:spec', arquitectura: '', backlog: 'handoff' };

// Delegación de clics de la pestaña Diseño
export function bindDesign(root, ctx) {
  root.onclick = async e => {
    const dv = e.target.closest('[data-dview]');
    if (dv) { setDesignView(dv.dataset.dview); root.dispatchEvent(new CustomEvent('design-view')); return; }
    const pg = e.target.closest('[data-dpage]');
    if (pg) {
      try { await ctx().setPage?.(pg.dataset.dpage, Number(pg.dataset.page)); }
      catch (err) { toast(err.message, 'bad'); }
      return;
    }
    const b = e.target.closest('[data-act]');
    if (!b) return;
    const act = b.dataset.act;
    if (act === 'copy') {
      try { await navigator.clipboard.writeText(b.dataset.text); toast('Copiado'); } catch { toast('No se pudo copiar; selecciónalo a mano', 'bad'); }
    } else if (act === 'parte') openParteDialog(ctx());
    else if (act === 'wiki-new') {
      const n = prompt(`Nombre de la primera nota en ${b.dataset.carpeta}/:`); if (!n?.trim()) return;
      try {
        const r = await postJson('/api/md/nuevo', { project: ctx().project, ruta: `${b.dataset.carpeta}/${n.trim().replace(/\.md$/i, '').replace(/[\\/:*?"<>|]/g, '-')}.md`, markdown: `# ${n.trim()}\n` });
        toast(`Creado ${r.ruta}`); (await import('./editor.js')).openEditor(ctx().project, r.ruta, 1); ctx().refresh?.();
      } catch (err) { toast(err.message, 'bad'); }
    }
    else if (!ctx().d) toast('Espera a que cargue el diseño', 'bad');
    else {
      let context = ctx();
      if ((act === 'handoff' || act === 'new:tarea') && context.loadFull) {
        try { context = await context.loadFull(); }
        catch (err) { toast(err.message, 'bad'); return; }
      }
      openDialog(act, context);
    }
  };
}
