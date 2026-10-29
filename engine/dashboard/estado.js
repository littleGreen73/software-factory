// Pestaña Estado: panel de control del proyecto (STATUS declarado) frente a lo real según Git y tareas («auditoría dual»).
// El panel NO edita el STATUS: registra partes de avance (ficheros nuevos) y muestra cómo actualizarlo con status_update.md.
import { $, E, chip, ring, postJson, toast } from './ui.js';

const NIVEL = { ok: 'ok', warn: 'warn', bad: 'bad', na: '' };
const bar = (pct, cls = '') => `<div class="pbar" role="img" aria-label="${pct ?? 0}%"><span class="${cls}" style="width:${Math.max(0, Math.min(100, pct ?? 0))}%"></span></div>`;
const h = n => (n === null || n === undefined ? '—' : `${Math.round(n * 10) / 10}h`);
const CMD = 'ejecuta prompts/status_update.md';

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
export function stripHTML(e) {
  const r = e.resumen, cls = r.semaforo.nivel === 'bad' ? 'ring-bad' : r.semaforo.nivel === 'warn' ? 'ring-warn' : 'ring-ok';
  const horas = r.horasTec.total ? `${h(r.horasTec.hechas)} / ${h(r.horasTec.total)} del TEC` : 'sin horas en el TEC';
  return `<div class="card strip">${ring(r.pct ?? 0, 44, cls)}
    <div class="main"><div class="eyebrow">Estado del proyecto</div><div class="h3">${E(r.faseActiva || 'Sin fase activa indicada')}</div>
      <div class="muted small">Real según Git y tareas: ${r.pctTecnico}% · ${E(horas)}${r.horasAnotadas ? ` · ${h(r.horasAnotadas)} anotadas` : ''}</div></div>
    <div class="chips" style="margin:0">${chip(r.semaforo.texto, r.semaforo.nivel)}${r.partesSinAplicar ? chip(`${r.partesSinAplicar} parte(s) sin aplicar`, 'warn') : ''}</div>
    <button class="btn sec sm" type="button" data-tab="estado">Ver estado</button></div>`;
}

// ---------- pestaña ----------
const lista = (items, vacio) => items.length
  ? `<ul class="list">${items.map(i => `<li><span class="dot ${i.hecho ? 'ok' : 'warn'}"></span><div class="main">${E(i.texto)}</div></li>`).join('')}</ul>`
  : `<div class="muted small">${vacio}</div>`;

export function estadoHTML(e) {
  const s = e.status, a = e.auditoria, c = e.comparativa, r = e.resumen;
  const avisos = [];
  if (s.plantilla) avisos.push(['El STATUS sigue siendo la plantilla', `Rellénalo con <code>prompts/prompt_inicio_cliente.md</code> o <code>${CMD}</code>. Mientras tanto se muestra solo lo real según el TEC y la cola.`]);
  if (c.desactualizado) avisos.push(['El STATUS está desactualizado', `Su última actualización (${E(s.ultimaActualizacion)}) es anterior a la última actividad (commits o tareas cerradas). Registra un parte y ejecuta <code>${CMD}</code>.`]);
  if (r.partesSinAplicar) avisos.push([`${r.partesSinAplicar} parte(s) de avance sin aplicar`, `Ejecuta <code>${CMD}</code>: usará tus notas y la foto técnica del parte.`]);
  const banner = avisos.map(([t, m]) => `<div class="card alert"><div class="label">${t}</div><div class="small">${m}</div></div>`).join('');

  const anotadas = fase => e.partes.filter(p => p.fase && p.fase.toLowerCase() === String(fase || '').toLowerCase()).reduce((x, p) => x + p.horas, 0);
  const fasesTarjetas = (c.fases.length ? c.fases : []).map(f => {
    const est = f.estado === 'done' ? ['Hecha', 'ok'] : f.estado === 'active' ? ['En curso', 'wip'] : f.estado === 'paused' ? ['Pausada', 'warn'] : ['Pendiente', ''];
    return `<div class="card fcard fit"><div class="dhead"><div class="h3">${E(f.nombre)}</div>${chip(est[0], est[1])}</div>
      <div class="muted small">${f.responsable ? E(f.responsable) + ' · ' : ''}Deadline: ${E(f.deadline || 'sin fecha')}${f.vencida ? ' ' + chip('vencido', 'warn') : ''}</div>
      <div class="lbl2"><span>Declarado en el STATUS</span><b>${f.pct ?? '—'}%</b></div>${bar(f.pct, '')}
      <div class="lbl2"><span>Real (Git y tareas)</span><b>${f.tecnico ? f.tecnico.pct + '%' : '—'}</b></div>${f.tecnico ? bar(f.tecnico.pct, 'g') : '<div class="sub">Sin tareas del TEC para esta fase</div>'}
      <div class="chips">${f.nivel !== 'na' && f.desvio ? chip(`desvío ${f.desvio > 0 ? '+' : ''}${f.desvio}`, NIVEL[f.nivel]) : ''}
        ${chip(`declaradas ${h(f.horasHechas)} / ${h(f.horasTotal)}`)}
        ${f.tecnico && f.tecnico.horasTotal ? chip(`TEC ${h(f.tecnico.horasHechas)} / ${h(f.tecnico.horasTotal)} (tareas cerradas)`) : ''}
        ${anotadas(f.codigo) ? chip(`anotadas ${h(anotadas(f.codigo))}`, 'wip') : ''}</div></div>`;
  });
  const sinFila = c.sinFila.length ? `<div class="card alert"><div class="label">Fases del TEC que no están en el STATUS</div><div class="small">${c.sinFila.map(E).join(', ')}: añádelas con ${'<code>' + CMD + '</code>'}.</div></div>` : '';

  const decl = s.auditoria.filas.length
    ? `<ul class="list">${s.auditoria.filas.map(f => `<li><span class="dot ${/✅/.test(f.resultado) ? 'ok' : /⚠|❌/.test(f.resultado) ? 'warn' : ''}"></span><div class="main"><div><b>${E(f.fuente)}</b> · ${E(f.comprobado)}</div><div class="sub">${E(f.resultado)}</div></div></li>`).join('')}</ul>`
    : '<div class="muted small">El STATUS no trae tabla de auditoría.</div>';
  const u = a.commits.ultimo;
  const real = `<ul class="list">
    <li><span class="dot ok"></span><div class="main">Tareas cerradas: <b>${a.cola.hechas}</b> · pendientes <b>${a.cola.pendientes}</b> · bloqueadas <b>${a.cola.bloqueadas}</b></div></li>
    <li><span class="dot ${a.commits.total ? 'ok' : ''}"></span><div class="main">${a.commits.total} commit(s) en <code>target/</code>${u ? `<div class="sub">Último: <code>${E(u.hash)}</code> · ${E(u.fecha.slice(0, 10))} · ${E(u.asunto)}</div>` : ''}</div></li>
    <li><span class="dot ${a.limpio ? 'ok' : 'warn'}"></span><div class="main">Árbol de trabajo ${a.limpio ? 'limpio' : 'con cambios sin commitear'}</div></li>
    ${a.incoherencias.map(i => `<li><span class="dot warn"></span><div class="main">${E(i)}</div></li>`).join('') || '<li><span class="dot ok"></span><div class="main">Sin incoherencias entre tareas y commits</div></li>'}</ul>`;

  const partes = e.partes.slice().reverse().map(p => `<li><span class="dot ${p.aplicado ? 'ok' : 'warn'}"></span><div class="main"><div>${E(p.fecha)}${p.fase ? ' · ' + E(p.fase) : ''}${p.horas ? ' · ' + h(p.horas) : ''}</div><div class="sub">${E(p.nombre)}</div></div>${chip(p.aplicado ? 'aplicado' : 'sin aplicar', p.aplicado ? 'ok' : 'warn')}
    <div class="docact"><a class="lnk" href="obsidian://open?path=${encodeURIComponent(p.ruta)}">Abrir</a><button class="lnk" type="button" data-act="copy" data-text="${E(p.ruta)}">Copiar ruta</button></div></li>`).join('');

  return `${banner}${sinFila}<div id="asm-slot"></div>
    <div class="grid pgrid">${fasesTarjetas.join('') || '<div class="card"><div class="muted">El STATUS no tiene tabla de fases; se muestran las fases del TEC en la línea de arriba.</div></div>'}</div>
    <div class="label-out">Auditoría dual</div>
    <div class="grid wide"><div class="card fit"><div class="label">Declarada en el STATUS${s.auditoria.fecha ? ` (${E(s.auditoria.fecha)})` : ''}</div>${decl}</div>
      <div class="card fit"><div class="label">Calculada ahora · técnica (Git y tareas)</div>${real}</div></div>
    <div class="grid wide">
      <div class="card fit short"><div class="label">Bloqueos</div>${lista(s.bloqueos, 'Sin bloqueos declarados.')}</div>
      <div class="card fit short"><div class="label">Pendientes del usuario</div>${lista(s.pendientes, 'Nada pendiente.')}</div>
      <div class="card fit short"><div class="label">Riesgos abiertos</div>${lista(s.riesgos, 'Sin riesgos declarados.')}</div>
      <div class="card fit short"><div class="label">Parte de avance (negocio + foto técnica)</div>
        <div class="muted small">Anota lo que no se deduce del código (reuniones, aprobaciones, horas tuyas). Se guarda con la foto técnica de ahora como un fichero nuevo; el STATUS lo actualizas con el prompt.</div>
        <div class="cmd"><code>${CMD}</code> <button class="lnk" type="button" data-act="copy" data-text="${CMD}">Copiar</button></div>
        <div class="actions"><button class="btn sm" type="button" data-act="parte">+ Registrar parte</button></div>
        ${partes ? `<ul class="list docs" style="margin-top:12px">${partes}</ul>` : ''}</div>
    </div>`;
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
