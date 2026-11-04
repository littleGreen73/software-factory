// Pestaña Estado: panel de control del proyecto (STATUS declarado) frente a lo real según Git y tareas («auditoría dual»).
// El panel NO edita el STATUS: registra partes de avance (ficheros nuevos) y muestra cómo actualizarlo con status_update.md.
import { $, E, chip, ring, postJson, toast, formatCostUSD, mdLink } from './ui.js';
import { coBtn } from './consola.js';

const NIVEL = { ok: 'ok', warn: 'warn', bad: 'bad', na: '' };
const bar = (pct, cls = '') => `<div class="pbar" role="img" aria-label="${pct ?? 0}%"><span class="${cls}" style="width:${Math.max(0, Math.min(100, pct ?? 0))}%"></span></div>`;
const h = n => (n === null || n === undefined ? '—' : `${Math.round(n * 10) / 10}h`);

// ---------- estaciones de la línea de fases ----------
export function phaseModel(e) {
  const fases = e.comparativa.fases;
  if (fases.length) {
    return {
      defs: fases.map(f => ({
        nombre: f.codigo || f.nombre.slice(0, 10), corto: f.nombre.replace(/^Fase\s*\w+:?\s*/i, '').slice(0, 22) || f.nombre,
        quien: f.responsable ? `Responsable: ${f.responsable}` : 'Sin responsable indicado', que: f.nombre,
        entra: f.tecnico ? `${f.tecnico.hechas}/${f.tecnico.total} tareas del TEC hechas (${h(f.tecnico.horasHechas)} de ${h(f.tecnico.horasTotal)})` : 'Sin tareas del TEC para esta fase',
        sale: `Horas declaradas: ${h(f.horasHechas)} / ${h(f.horasTotal)}`, listo: `Progreso 100% · deadline ${f.deadline || 'sin fecha'}`,
      })),
      states: fases.map(f => (f.estado === 'done' ? 'ok' : f.nivel === 'bad' ? 'bad' : f.nivel === 'warn' || f.vencida ? 'paused' : f.estado === 'active' ? 'wip' : 'empty')),
      det: fases.map(f => `Declarado ${f.pct ?? '—'}%${f.tecnico ? ` · real ${f.tecnico.pct}%` : ''}${f.desvio ? ` · desvío ${f.desvio > 0 ? '+' : ''}${f.desvio}` : ''}${f.vencida ? ' · deadline vencido' : ''}`),
      next: fases.findIndex(f => f.estado === 'active'),
    };
  }
  const fa = e.auditoria.fases;       // sin filas en el STATUS: se usan las fases del TEC / la cola
  return {
    defs: fa.map(f => ({ nombre: f.codigo, corto: (f.nombre || '').replace(/^F\w+\s*·\s*/, '').slice(0, 22), quien: 'Según el TEC', que: f.nombre, entra: `${f.hechas}/${f.total} tareas hechas`, sale: `${h(f.horasHechas)} / ${h(f.horasTotal)} del TEC`, listo: 'Todas las tareas hechas' })),
    states: fa.map(f => (f.pct === 100 ? 'ok' : f.pct > 0 ? 'wip' : 'empty')), det: fa.map(f => `${f.hechas}/${f.total} tareas · ${f.pct}%`), next: fa.findIndex(f => f.pct < 100),
  };
}

// ---------- franja fija (siempre visible sobre las pestañas) ----------
export function stripHTML(e, extra = '') {
  const r = e.resumen, cls = r.semaforo.nivel === 'bad' ? 'ring-bad' : r.semaforo.nivel === 'warn' ? 'ring-warn' : 'ring-ok';
  const horas = r.horasTec.total ? `${h(r.horasTec.hechas)} / ${h(r.horasTec.total)} del TEC` : 'sin horas en el TEC';
  return `<div class="card strip">${ring(r.pct ?? 0, 44, cls)}
    <div class="main"><div class="eyebrow">Estado del proyecto</div><div class="h3">${E(r.faseActiva || 'Sin fase activa indicada')}</div>
      <div class="muted small">Real según Git y tareas: ${r.pctTecnico}% · ${E(horas)}${r.horasAnotadas ? ` · ${h(r.horasAnotadas)} anotadas` : ''}</div></div>
    <div class="chips" style="margin:0">${chip(r.semaforo.texto, r.semaforo.nivel)}${r.partesSinAplicar ? chip(`${r.partesSinAplicar} parte(s) sin aplicar`, 'warn') : ''}</div>
    <button class="btn sec sm" type="button" data-tab="estado">Ver estado</button>${extra}</div>`;
}

// ---------- pestaña ----------
const lista = (items, vacio) => items.length
  ? `<ul class="list">${items.map(i => `<li><span class="dot ${i.hecho ? 'ok' : 'warn'}"></span><div class="main">${E(i.texto)}</div></li>`).join('')}</ul>`
  : `<div class="muted small">${vacio}</div>`;

// ---------- trazabilidad: Fase → RF → Spec → FR → Tarea ----------
const TIPOS = {
  'rf-sin-spec': 'Requisito sin spec', 'spec-sin-rf': 'Spec sin requisito', 'rf-inexistente': 'Requisito que no existe en el REQ', 'spec-sin-fase': 'Spec sin fase',
  'spec-sin-tareas': 'Spec aprobada sin tareas', 'fr-sin-tarea': 'Requisito de la spec sin tarea', 'tarea-fase-distinta': 'Tarea en otra fase que su spec',
  'tarea-sin-rf': 'Tarea sin requisito ni spec', 'tarea-sin-spec': 'Tarea sin spec', 'spec-inexistente': 'Spec que no existe', 'fr-inexistente': 'FR que no existe en la spec',
};
const NIV = { bad: ['Error', 'bad'], warn: ['Aviso', 'warn'], info: ['Nota', ''] };

function specItem(s) {
  const frOk = s.frs.length - s.frSinTarea.length;
  const tareas = s.tareas.length
    ? `<div class="chips tr-tasks">${s.tareas.map(t => chip(t.id, t.hecha ? 'ok' : t.cola === 'pending' ? 'wip' : '')).join('')}</div>`
    : '<div class="sub tr-tasks">sin tareas</div>';
  return `<li><div class="tr-row"><span class="dot ${s.aprobada ? 'ok' : 'wip'}"></span><span class="tr-t"><b>${E(s.id)}</b> ${E(s.titulo)}</span>${chip(s.estado, s.aprobada ? 'ok' : 'warn')}${s.frs.length ? chip(`FR ${frOk}/${s.frs.length}`, frOk === s.frs.length ? 'ok' : '') : ''}</div>${tareas}</li>`;
}
function arbolHTML(z) {
  if (!z.fases.length && !z.rf.length) return '<div class="muted small">Todavía no hay requisitos, specs ni tareas que relacionar.</div>';
  const fases = z.fases.map((f, i) => {
    const rfs = f.rf.map(id => z.rf.find(r => r.id === id)).filter(Boolean);
    const ss = f.specs.ids.map(id => z.specs.find(s => s.id === id)).filter(Boolean);
    const sinRf = ss.filter(s => !s.rf.length);
    const cuerpo = rfs.map(r => `<li class="tr-rf"><div class="tr-row"><span class="dot ok"></span><span class="tr-t"><b>${E(r.id)}</b> ${E(r.titulo)}</span></div><ul class="list tr">${ss.filter(s => s.rf.includes(r.id)).map(specItem).join('')}</ul></li>`).join('')
      + (sinRf.length ? `<li class="tr-rf"><div class="tr-row"><span class="dot warn"></span><span class="tr-t"><b>Sin requisito</b></span></div><ul class="list tr">${sinRf.map(specItem).join('')}</ul></li>` : '');
    const completa = f.tareas.total && f.tareas.hechas === f.tareas.total;
    return `<details class="run"${i === 0 ? ' open' : ''}><summary><b>${E(f.nombre)}</b>${aFase(f.codigo, f).rf}${aFase(f.codigo, f).sp}${aFase(f.codigo, f).ta}</summary>
      <ul class="list tr">${cuerpo || '<li class="sub">Sin requisitos ni specs en esta fase</li>'}</ul></details>`;
  }).join('');
  const sueltos = z.rf.filter(r => !r.specs.length);
  const sinSpec = sueltos.length ? `<div class="group">Requisitos sin spec · ${sueltos.length}</div><ul class="list tr">${sueltos.map(r => `<li><div class="tr-row"><span class="dot warn"></span><span class="tr-t"><b>${E(r.id)}</b> ${E(r.titulo)}</span></div></li>`).join('')}</ul>` : '';
  return fases + sinSpec;
}
function huecosHTML(z) {
  if (!z.huecos.length) return '<div class="muted small">Sin huecos: cada requisito tiene spec, cada spec aprobada tiene tareas y cada tarea sabe de qué viene.</div>';
  return `<ul class="list">${z.huecos.map(h => `<li><span class="dot ${h.nivel === 'bad' ? 'bad' : h.nivel === 'warn' ? 'warn' : ''}"></span><div class="main">${E(h.texto)}<div class="sub">${E(TIPOS[h.tipo] || h.tipo)}</div></div>${chip(NIV[h.nivel][0], NIV[h.nivel][1])}</li>`).join('')}</ul>`;
}

// ---------- consumo por tarea, agente y modelo (fase G) ----------
const kt = n => n >= 1e6 ? (n / 1e6).toFixed(1) + ' M' : n >= 1e3 ? (n / 1e3).toFixed(1) + ' k' : String(n);
const seg = ms => ms >= 60000 ? Math.round(ms / 60000) + ' min' : Math.round(ms / 1000) + ' s';
function consumoHTML(u) {
  if (!u || !u.hayDatos) return '<div class="muted small">Todavía no hay mediciones. Se anotan solas en <code>.factory/usage.jsonl</code> con cada llamada a un agente real.</div>';
  const t = u.total;
  const usd = v => formatCostUSD(v.costUSD, v.sinCosteUSD);
  const fila = (nombre, sub, v) => `<tr><td class="tn"><b>${E(nombre)}</b>${sub ? `<div class="sub">${E(sub)}</div>` : ''}</td><td>${v.llamadas}${v.reintentos ? ` <span class="sub">(${v.reintentos} reint.)</span>` : ''}</td><td>${kt(v.input + v.cacheRead + v.cacheWrite)}</td><td>${kt(v.output)}</td><td>${usd(v)}</td><td>${seg(v.wallMs)}</td></tr>`;
  const tabla = filas => `<table class="ctbl"><thead><tr><th>&nbsp;</th><th>Llamadas</th><th>Entrada</th><th>Salida</th><th>Coste*</th><th>Tiempo</th></tr></thead><tbody>${filas}</tbody></table>`;
  const avisos = `${t.reintentos ? chip(`${t.reintentos} reintento(s) por contrato`, 'warn') : ''}${t.timeouts ? chip(`${t.timeouts} timeout(s)`, 'warn') : ''}${t.sinMedir ? chip(`${t.sinMedir} llamada(s) sin medir`) : ''}`;
  return `<div class="chips">${chip(`${t.llamadas} llamadas`)}${chip(`entrada ${kt(t.input + t.cacheRead + t.cacheWrite)}`)}${chip(`salida ${kt(t.output)}`)}${chip(`coste* ${usd(t)}`, 'wip')}${chip(seg(t.wallMs))}${avisos}</div>
    <div class="group">Por agente y modelo</div>${tabla(u.porAgente.map(x => fila(x.agent, x.model, x)).join(''))}
    <div class="group">Por tarea</div>${tabla(u.porTarea.map(x => fila(x.task, '', x)).join(''))}
    <div class="sub">* Solo se suman USD conocidos (precio de lista, no factura ni cuota). Los datos ausentes y los proveedores sin medición USD no son gratuitos; el total es incompleto si aparece coste desconocido. «Entrada» incluye la caché.</div>`;
}

// Etiqueta que lleva a otra pantalla: Specs o Tareas filtradas por la fase, o a otra tarjeta de esta misma pantalla
const go = (html, destino, fase, titulo, a = '') => `<button class="chipbtn" type="button" data-go="${destino}" data-fase="${destino === 'scroll' ? '' : E(fase || '')}" data-to="${destino === 'scroll' ? E(a) : ''}" title="${E(titulo)}">${html}</button>`;
const aFase = (codigo, f) => ({
  rf: go(chip(`${f.rf.length} RF`), 'specs', codigo, 'Ver las specs de esta fase (cada una indica su RF)'),
  sp: go(chip(`${f.specs.aprobadas}/${f.specs.total} specs`), 'specs', codigo, 'Ver las specs de esta fase'),
  ta: go(chip(`${f.tareas.hechas}/${f.tareas.total} tareas`, f.tareas.total && f.tareas.hechas === f.tareas.total ? 'ok' : ''), 'tareas', codigo, 'Ver las tareas de esta fase'),
});
export function estadoHTML(e) {
  const s = e.status, a = e.auditoria, c = e.comparativa, r = e.resumen, z = e.traza;
  const tzChips = codigo => {
    const f = z && z.fases.find(x => x.codigo === codigo);
    return f ? (({ rf, sp, ta }) => `${rf}${sp}${ta}`)(aFase(codigo, f)) : '';
  };
  const avisos = [];
  if (s.plantilla) avisos.push(['El STATUS sigue siendo la plantilla', `Rellénalo con el prompt <code>prompt_inicio_cliente.md</code> o el de actualizar el STATUS. Mientras tanto se muestra solo lo real según el TEC y la cola.`, 'prompt_inicio_cliente.md']);
  if (c.desactualizado) avisos.push(['El STATUS está desactualizado', `Su última actualización (${E(s.ultimaActualizacion)}) es anterior a la última actividad (commits o tareas cerradas). Registra un parte y actualiza el STATUS con la IA.`, 'status_update.md']);
  if (r.partesSinAplicar) avisos.push([`${r.partesSinAplicar} parte(s) de avance sin aplicar`, `Actualiza el STATUS con la IA: usará tus notas y la foto técnica del parte.`, 'status_update.md']);
  const banner = avisos.map(([t, m, f]) => `<div class="card alert"><div class="label">${t}</div><div class="small">${m}</div>${f ? `<div class="actions">${coBtn(f)}</div>` : ''}</div>`).join('');

  const anotadas = fase => e.partes.filter(p => p.fase && p.fase.toLowerCase() === String(fase || '').toLowerCase()).reduce((x, p) => x + p.horas, 0);
  const fasesTarjetas = (c.fases.length ? c.fases : []).map(f => {
    const est = f.estado === 'done' ? ['Hecha', 'ok'] : f.estado === 'active' ? ['En curso', 'wip'] : f.estado === 'paused' ? ['Pausada', 'warn'] : ['Pendiente', ''];
    return `<div class="card fcard fit"><div class="dhead"><div class="h3">${E(f.nombre)}</div>${chip(est[0], est[1])}</div>
      <div class="muted small">${f.responsable ? E(f.responsable) + ' · ' : ''}Deadline: ${E(f.deadline || 'sin fecha')}${f.vencida ? ' ' + chip('vencido', 'warn') : ''}</div>
      <div class="lbl2"><span>Declarado en el STATUS</span><b>${f.pct ?? '—'}%</b></div>${bar(f.pct, '')}
      <div class="lbl2"><span>Real (Git y tareas)</span><b>${f.tecnico ? f.tecnico.pct + '%' : '—'}</b></div>${f.tecnico ? bar(f.tecnico.pct, 'g') : '<div class="sub">Sin tareas del TEC para esta fase</div>'}
      <div class="chips">${tzChips(f.codigo)}${f.nivel !== 'na' && f.desvio ? go(chip(`desvío ${f.desvio > 0 ? '+' : ''}${f.desvio}`, NIVEL[f.nivel]), 'scroll', '', 'Ver la auditoría: declarado frente a real', 'aud-dual') : ''}
        ${go(chip(`declaradas ${h(f.horasHechas)} / ${h(f.horasTotal)}`), 'scroll', '', 'Ver la auditoría declarada en el STATUS', 'aud-dual')}
        ${f.tecnico && f.tecnico.horasTotal ? go(chip(`TEC ${h(f.tecnico.horasHechas)} / ${h(f.tecnico.horasTotal)} (tareas cerradas)`), 'tareas', f.codigo, 'Ver las tareas de esta fase') : ''}
        ${anotadas(f.codigo) ? go(chip(`anotadas ${h(anotadas(f.codigo))}`, 'wip'), 'scroll', '', 'Ver los partes de avance', 'partes-card') : ''}</div></div>`;
  });
  const sinFila = c.sinFila.length ? `<div class="card alert"><div class="label">Fases del TEC que no están en el STATUS</div><div class="small">${c.sinFila.map(E).join(', ')}: añádelas con la IA.</div><div class="actions">${coBtn('status_update.md')}</div></div>` : '';

  const decl = s.auditoria.filas.length
    ? `<ul class="list">${s.auditoria.filas.map(f => `<li><span class="dot ${/✅/.test(f.resultado) ? 'ok' : /⚠|❌/.test(f.resultado) ? 'warn' : ''}"></span><div class="main"><div><b>${E(f.fuente)}</b> · ${E(f.comprobado)}</div><div class="sub">${E(f.resultado)}</div></div></li>`).join('')}</ul>`
    : '<div class="muted small">El STATUS no trae tabla de auditoría.</div>';
  const u = a.commits.ultimo;
  const real = `<ul class="list">
    <li><span class="dot ok"></span><div class="main">Tareas cerradas: <b>${a.cola.hechas}</b> · pendientes <b>${a.cola.pendientes}</b> · bloqueadas <b>${a.cola.bloqueadas}</b></div></li>
    <li><span class="dot ${a.commits.total ? 'ok' : ''}"></span><div class="main">${a.commits.total} commit(s) en <code>target/</code>${u ? `<div class="sub">Último: <code>${E(u.hash)}</code> · ${E(u.fecha.slice(0, 10))} · ${E(u.asunto)}</div>` : ''}</div></li>
    <li><span class="dot ${a.limpio ? 'ok' : 'warn'}"></span><div class="main">Árbol de trabajo ${a.limpio ? 'limpio' : 'con cambios sin commitear'}</div></li>
    ${a.incoherencias.map(i => `<li><span class="dot warn"></span><div class="main">${E(i)}</div></li>`).join('') || '<li><span class="dot ok"></span><div class="main">Sin incoherencias entre tareas y commits</div></li>'}</ul>`;

  const partes = e.partes.slice().reverse().map(p => `<li><span class="dot ${p.aplicado ? 'ok' : 'warn'}"></span><div class="main"><div>${E(p.fecha)}${p.fase ? ' · ' + E(p.fase) : ''}${p.horas ? ' · ' + h(p.horas) : ''}</div><div class="sub">${mdLink(p.nombre, p)}</div></div>${chip(p.aplicado ? 'aplicado' : 'sin aplicar', p.aplicado ? 'ok' : 'warn')}
    <div class="docact"><button class="lnk" type="button" data-act="copy" data-text="${E(p.ruta)}">Copiar ruta</button></div></li>`).join('');

  const desv = c.fases.reduce((m, f) => (f.nivel !== 'na' && Math.abs(f.desvio || 0) > Math.abs(m) ? f.desvio : m), 0);
  const kpi = (lbl, val, sub, cls = '', to = '') => `<${to ? 'button type="button" data-go="scroll" data-fase="" data-to="' + to + '"' : 'div'} class="ekpi ${cls}"><span class="kl">${lbl}</span><b>${val}</b><span class="ks">${sub}</span></${to ? 'button' : 'div'}>`;
  const kpis = `<div class="kpis">
    ${kpi('Declarado (STATUS)', `${r.pct ?? '—'}%`, E(r.faseActiva || 'Sin fase activa'), '', 'aud-dual')}
    ${kpi('Real (Git y tareas)', `${r.pctTecnico}%`, 'según el TEC', 'g', 'aud-dual')}
    ${kpi('Desvío', `${desv > 0 ? '+' : ''}${desv}`, desv ? 'máx. por fase' : 'sin desvío', desv ? 'warn' : 'ok', 'aud-dual')}
    ${kpi('Tareas', `${a.cola.hechas}`, `pend. ${a.cola.pendientes} · bloq. ${a.cola.bloqueadas}`, a.cola.bloqueadas ? 'warn' : '')}
    ${kpi('Commits', `${a.commits.total}`, a.limpio ? 'árbol limpio' : 'cambios sin commitear', a.limpio ? '' : 'warn')}
    ${kpi('Horas TEC', r.horasTec.total ? `${h(r.horasTec.hechas)}` : '—', r.horasTec.total ? `de ${h(r.horasTec.total)}${r.horasAnotadas ? ` · ${h(r.horasAnotadas)} anotadas` : ''}` : 'sin horas en el TEC')}
  </div>`;

  const lateral = `${banner}${sinFila}
      <div class="card fit short"><div class="label">Bloqueos</div>${lista(s.bloqueos, 'Sin bloqueos declarados.')}</div>
      <div class="card fit short"><div class="label">Pendientes del usuario</div>${lista(s.pendientes, 'Nada pendiente.')}</div>
      <div class="card fit short"><div class="label">Riesgos abiertos</div>${lista(s.riesgos, 'Sin riesgos declarados.')}</div>
      <div class="card fit short" id="partes-card"><div class="label">Parte de avance (negocio + foto técnica)</div>
        <div class="muted small">Anota lo que no se deduce del código (reuniones, aprobaciones, horas tuyas). Se guarda con la foto técnica de ahora como un fichero nuevo; el STATUS lo actualizas con el prompt.</div>
        <div class="cmd">${coBtn('status_update.md')}</div>
        <div class="actions"><button class="btn sm" type="button" data-act="parte">+ Registrar parte</button></div>
        ${partes ? `<ul class="list docs" style="margin-top:12px">${partes}</ul>` : ''}</div>`;

  const principal = `<div class="grid pgrid">${fasesTarjetas.join('') || '<div class="card"><div class="muted">El STATUS no tiene tabla de fases; se muestran las fases del TEC en la línea de arriba.</div></div>'}</div>
      ${z ? `<div class="card fit tall"><div class="label">Trazabilidad · ${z.resumen.rf} RF · ${z.resumen.specsAprobadas}/${z.resumen.specs} specs aprobadas · ${z.resumen.tareasHechas}/${z.resumen.tareas} tareas hechas${z.autogeneradas ? ` · ${z.autogeneradas} spec(s) autogeneradas aparte` : ''}</div>${arbolHTML(z)}</div>
      <div class="card fit tall"><div class="label">Huecos de trazabilidad · ${z.huecos.length}</div>${huecosHTML(z)}</div>` : ''}
      ${e.consumo ? `<div class="card fit tall"><div class="label">Consumo de los agentes · tokens, coste y tiempo</div>${consumoHTML(e.consumo)}</div>` : ''}
      <div class="grid wide" id="aud-dual"><div class="card fit"><div class="label">Auditoría declarada en el STATUS${s.auditoria.fecha ? ` (${E(s.auditoria.fecha)})` : ''}</div>${decl}</div>
        <div class="card fit"><div class="label">Calculada ahora · técnica (Git y tareas)</div>${real}</div></div>`;

  return `${kpis}<div id="asm-slot"></div>
    <div class="ecols"><div class="grid ecol emain">${principal}</div><div class="grid ecol eside">${lateral}</div></div>`;
}

// ---------- parte de avance ----------
export function openParteDialog(ctx) {
  const e = ctx.estado, dlg = $('dlg');
  const fases = e ? e.comparativa.fases.filter(f => f.codigo) : [];
  dlg.innerHTML = `<form method="dialog" class="form"><div class="eyebrow">Estado · ${E(ctx.project)}</div><div class="h1s">Registrar parte de avance</div>
    <p class="muted small">Se guarda como fichero nuevo en <code>partes/</code>, junto con la foto técnica automática (tareas, horas del TEC y commits). No modifica el STATUS.</p>
    <label for="p-n">Notas de negocio (reuniones, aprobaciones, cambios de alcance…)</label><textarea id="p-n" name="notas" rows="5" maxlength="8000" placeholder="Ej.: el cliente aprobó la spec 3; se amplía el plazo de la F1 una semana"></textarea>
    <label for="p-h">Horas que has dedicado desde el último parte (opcional)</label><input id="p-h" name="horas" type="number" min="0" max="200" step="0.25" inputmode="decimal">
    <label for="p-f">Fase a la que se imputan (opcional)</label><select id="p-f" name="fase"><option value="">— ninguna en concreto —</option>${fases.map(f => `<option value="${E(f.codigo)}"${f.estado === 'active' ? ' selected' : ''}>${E(f.nombre)}</option>`).join('')}</select>
    <div class="err" id="dlg-err" role="alert"></div>
    <div class="actions end"><button class="btn sec sm" type="button" data-cancel>Cancelar</button><button class="btn sm" id="dlg-ok" type="submit">Registrar</button></div></form>`;
  const form = dlg.querySelector('form');
  form.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel'));
  form.addEventListener('submit', async ev => {
    ev.preventDefault();
    const ok = $('dlg-ok'); ok.disabled = true; $('dlg-err').textContent = '';
    try {
      const fd = new FormData(form);
      const r = await postJson('/api/estado/parte', { project: ctx.project, notas: String(fd.get('notas') || ''), horas: String(fd.get('horas') || ''), fase: String(fd.get('fase') || '') });
      dlg.close('ok'); toast(`Parte registrado: ${r.creado.split('/').pop()}`); ctx.refresh();
    } catch (err) { $('dlg-err').textContent = err.message; ok.disabled = false; }
  });
  dlg.showModal();
  $('p-n').focus();
}
