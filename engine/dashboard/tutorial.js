import { E, getJson, postJson, toast } from './ui.js';
import { DESIGN_STAGES, DEV_STAGES } from './stages.js';
import { DEMO, PASOS, evaluar, initialProgress, loadProgress, saveProgress, transition } from './tutorial-model.js';

export const diagnosticRuntime = data => data.python ? `Python ${data.python}` : `Node ${data.node}`;

// Tutorial interactivo: un panel guía (no modal) que recorre el panel real sobre el proyecto «demo» que genera él mismo.
// app = { vista(), proyecto(), seleccionar(nombre), recargar() }
export function bindTutorial(app) {
  const native = document.documentElement?.dataset?.factoryEngine === 'py';
  let state = initialProgress(), error = '', mode = 'welcome', returnFocus = null, diagnosticsResult = null;
  let snap = {}, ocupado = false, trabajando = '', mensaje = '', min = false, demoInfo = null;
  try { state = loadProgress(localStorage); }
  catch { error = 'No se pudo leer el progreso local. Puedes usar el tutorial, pero no se garantiza conservarlo.'; }

  const dialog = document.createElement('dialog');
  dialog.id = 'tutorial-dialog';
  dialog.setAttribute('aria-labelledby', 'tutorial-title');
  const panel = document.createElement('aside');
  panel.id = 'tutorial-panel'; panel.className = 'tut-panel'; panel.hidden = true;
  panel.setAttribute('aria-label', 'Tutorial interactivo');
  const help = document.createElement('button');
  help.type = 'button'; help.className = 'btn sec sm tutorial-help';
  help.textContent = 'Ayuda de esta fase';
  document.body.append(dialog, panel, help);

  const persist = () => {
    try { saveProgress(localStorage, state); error = ''; }
    catch { error = 'No se pudo guardar el progreso local. Se conservará solo mientras esta página siga abierta.'; }
    help.hidden = !state.enabled || state.activo;
  };
  const set = (action, extra) => { state = transition(state, action, extra); persist(); };

  // ── Diálogo: bienvenida, configuración, ayuda por fases y diagnóstico ──
  const show = next => {
    mode = next;
    if (!dialog.open) { returnFocus = document.activeElement; dialog.showModal(); }
    paintDialog();
  };
  function close() {
    dialog.close();
    const target = returnFocus && returnFocus !== document.body && returnFocus.isConnected && returnFocus.getClientRects().length ? returnFocus : document.getElementById('more');
    target?.focus();
  }
  function paintDialog() {
    let title, body;
    const empezar = state.paso || state.hechos.length ? 'Continuar el tutorial' : 'Empezar el tutorial interactivo';
    if (mode === 'welcome') {
      title = 'Aprende a usar tu Software Factory';
      body = `<p>El tutorial crea un proyecto de práctica llamado <b>demo</b> y te guía paso a paso por el panel real: Diseño, tareas, motor, documentos y chat. Tú haces cada paso; el tutorial comprueba que está hecho.</p><p>No necesitas credenciales ni se consume IA: el motor y el chat se simulan. ${native ? 'Al terminar, el demo se retira y se conserva una copia de respaldo. Un demo ajeno no se mueve ni borra.' : 'Al terminar, el demo se borra.'}</p><div class="actions"><button class="btn" data-tutorial="start">${empezar}</button><button class="btn sec" data-tutorial="skip">Ahora no</button></div><p class="muted small">Puedes empezarlo cuando quieras desde Más → Configuración general.</p>`;
    } else if (mode === 'settings') {
      title = 'Configuración general';
      body = `<p>Ayudas: <strong>${state.enabled ? 'activadas' : 'desactivadas'}</strong>. Las preferencias y el progreso del tutorial se guardan en este navegador.</p><div class="actions"><button class="btn" data-tutorial="start">${empezar}</button><button class="btn sec" data-tutorial="${state.enabled ? 'disable' : 'enable'}">${state.enabled ? 'Desactivar ayudas' : 'Activar ayudas'}</button><button class="btn sec" data-tutorial="reset">Reiniciar el tutorial…</button>${demoInfo?.existe ? `<button class="btn sec" data-tutorial="borrar-demo">${native ? 'Retirar el demo conservando respaldo' : 'Borrar el proyecto demo'}</button>` : ''}<button class="btn sec" data-tutorial="help">Ayuda por fases</button><button class="btn sec" data-tutorial="diagnostics">Diagnóstico local</button></div><p class="small">Desactivar las ayudas no desactiva confirmaciones, controles de gasto ni protecciones. Los proveedores de IA se configuran en su vista.</p>`;
    } else if (mode === 'reset') {
      title = '¿Reiniciar el tutorial?';
      body = '<p>Vuelves al primer paso. El demo se generará limpio otra vez al empezar; no se toca ningún otro proyecto.</p><div class="actions"><button class="btn" data-tutorial="confirm-reset">Reiniciar</button><button class="btn sec" data-tutorial="settings">Cancelar</button></div>';
    } else if (mode === 'help') {
      title = 'Cómo interactuar con cada fase';
      const current = app.vista();
      const stages = current === 'diseno' ? DESIGN_STAGES : current === 'desarrollo' ? DEV_STAGES : [...DESIGN_STAGES, ...DEV_STAGES];
      body = `<p>Ayuda informativa: abrirla no ejecuta acciones. Las operaciones de tu proyecto son reales y pueden consumir cuota.</p>${stages.map(s => `<details><summary>${E(s.nombre)} · ${E(s.corto)}</summary><p>${E(s.que)}</p><dl><dt>Quién</dt><dd>${E(s.quien)}</dd><dt>Preparar</dt><dd>${E(s.entra)}</dd><dt>Revisar el resultado</dt><dd>${E(s.sale)}</dd><dt>Cuándo avanzar</dt><dd>${E(s.listo)}</dd></dl></details>`).join('')}<button class="btn" data-tutorial="start">Practicar con el demo</button>`;
    } else {
      title = 'Diagnóstico local';
      body = '<p id="tutorial-diagnostics" role="status">Comprobando herramientas sin ejecutar IA…</p><p class="small">No se comprueba el inicio de sesión ni la cuota: eso depende del proveedor. La descarga solo contiene los datos mostrados; no se envía a nadie. No incluyas credenciales en mensajes de soporte.</p><button class="btn sec" data-tutorial="export-diagnostics" disabled>Descargar diagnóstico revisado</button><button class="btn sec" data-tutorial="settings">Volver</button>';
    }
    dialog.innerHTML = `<header class="tutorial-header"><h2 id="tutorial-title" tabindex="-1">${E(title)}</h2><button class="btn sec sm" data-tutorial="${mode === 'welcome' ? 'skip' : 'close'}" aria-label="Cerrar">Cerrar</button></header>${error ? `<p role="alert" class="tutorial-error">${E(error)}</p>` : ''}${body}`;
    dialog.querySelector('#tutorial-title').focus();
  }
  dialog.addEventListener('click', async event => {
    const action = event.target.closest('[data-tutorial]')?.dataset.tutorial;
    if (!action) return;
    if (action === 'close') { close(); return; }
    if (['settings', 'reset', 'help'].includes(action)) { show(action); return; }
    if (action === 'diagnostics') { diagnostico(); return; }
    if (action === 'export-diagnostics') {
      if (!diagnosticsResult || mode !== 'diagnostics') return;
      const url = URL.createObjectURL(new Blob([JSON.stringify(diagnosticsResult, null, 2)], { type: 'application/json' }));
      const link = document.createElement('a'); link.href = url; link.download = 'factory-diagnostics.json'; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      return;
    }
    if (action === 'start') { close(); empezar(); return; }
    if (action === 'skip') { set('skip'); if (error) show('settings'); else close(); return; }
    if (action === 'enable' || action === 'disable') { set(action); show('settings'); return; }
    if (action === 'confirm-reset') { set('reset'); paintPanel(); show('settings'); return; }
    if (action === 'borrar-demo') { close(); await borrarDemo(false); }
  });
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    if (mode === 'welcome') set('skip');
    if (error) show('settings'); else close();
  });
  async function diagnostico() {
    diagnosticsResult = null;
    show('diagnostics');
    try {
      const data = await getJson('/api/diagnostics');
      if (mode !== 'diagnostics' || !dialog.open) return;
      diagnosticsResult = data;
      dialog.querySelector('#tutorial-diagnostics').innerHTML = `<strong>Versión ${E(data.application.version)} · ${E(data.platform)} · ${E(diagnosticRuntime(data))}</strong><ul>${data.tools.map(t => `<li>${E(t.name)}: ${t.available ? 'disponible' : 'no encontrado o no ejecutable'}</li>`).join('')}</ul><details><summary>Revisar todos los datos de la descarga</summary><pre>${E(JSON.stringify(data, null, 2))}</pre></details>`;
      dialog.querySelector('[data-tutorial="export-diagnostics"]').disabled = false;
    } catch (e) {
      if (mode === 'diagnostics' && dialog.open) dialog.querySelector('#tutorial-diagnostics').textContent = `No se pudo obtener el diagnóstico: ${e.message}`;
    }
  }

  // ── Panel guía ──
  function empezar() {
    set('start', { anterior: app.proyecto() });
    min = false; mensaje = ''; panel.hidden = false;
    paintPanel(); tick();
    panel.querySelector('h2')?.focus();
  }
  function salir() {
    set('pause'); panel.hidden = true; quitarFoco();
    toast('Tutorial en pausa. Retómalo desde Más → Configuración general. El demo sigue ahí hasta que lo borres.');
  }
  const paso = () => PASOS[state.paso];
  const hecho = () => state.hechos.includes(paso().key);
  function botonesAccion(p) {
    const dis = trabajando || (hecho() && p.accion !== 'borrar') ? ' disabled' : '';
    if (p.accion === 'generar') return `<button class="btn" type="button" data-tut="generar"${dis}>${trabajando === 'generar' ? 'Generando… (unos segundos)' : demoInfo?.existe ? 'Generar el demo limpio otra vez' : 'Generar el demo'}</button>`;
    if (p.accion === 'simular') return `<button class="btn" type="button" data-tut="simular"${dis || ((demoInfo?.motor || 0) >= (demoInfo?.etapas?.length || 7) ? ' disabled' : '')}>${trabajando.startsWith('simular') ? 'Simulando… (ejecuta los tests de verdad)' : 'Simular siguiente etapa'}</button> <button class="btn sec" type="button" data-tut="simular-todo"${dis || ((demoInfo?.motor || 0) >= (demoInfo?.etapas?.length || 7) ? ' disabled' : '')}>Simular hasta el cierre</button><span class="muted small"> Etapa ${Math.min(demoInfo?.motor || 0, 7)}/7</span>`;
    if (p.accion === 'pausa') return `<button class="btn" type="button" data-tut="pausa"${dis}>Simular pausa por cuota</button> <button class="btn sec" type="button" data-tut="reanudar"${dis}>Reanudar</button>`;
    if (p.accion === 'borrar') return `<button class="btn" type="button" data-tut="borrar"${dis}>${trabajando === 'borrar' ? native ? 'Retirando…' : 'Borrando…' : native ? 'Retirar el demo y conservar respaldo' : 'Borrar el demo y salir'}</button>`;
    return '';
  }
  function paintPanel() {
    if (panel.hidden) return;
    const p = paso(), ok = hecho(), ultimo = state.paso === PASOS.length - 1;
    const sinDemo = demoInfo && !demoInfo.existe && !['generar', 'fin'].includes(p.key);
    const fueraDemo = demoInfo?.existe && app.proyecto() !== DEMO && p.key !== 'generar';
    const aviso = sinDemo ? `<p class="tut-aviso" role="alert">El proyecto demo no existe. <button class="lnk" type="button" data-tut="generar">Generarlo de nuevo</button></p>`
      : fueraDemo ? `<p class="tut-aviso" role="alert">Estás en «${E(app.proyecto())}». El tutorial trabaja sobre el demo. <button class="lnk" type="button" data-tut="ir-demo">Volver al demo</button></p>` : '';
    panel.classList.toggle('min', min);
    panel.innerHTML = `<header class="tut-head"><span class="tut-n">Tutorial · ${state.paso + 1}/${PASOS.length} · ${E(p.fase)}</span><button class="iconbtn" type="button" data-tut="min" aria-label="${min ? 'Desplegar' : 'Plegar'} el tutorial" aria-expanded="${!min}">${min ? '▴' : '▾'}</button><button class="iconbtn" type="button" data-tut="salir" aria-label="Salir del tutorial" title="Salir (puedes retomarlo luego)">✕</button></header>
      <div class="tut-bar" aria-hidden="true"><i style="width:${Math.round(state.hechos.length / PASOS.length * 100)}%"></i></div>
      <div class="tut-body"><h2 tabindex="-1">${E(p.titulo)}</h2><p>${E(native && p.key === 'fin' ? 'El demo propio se retira del registro y se conserva completo como copia de respaldo, incluidas tus notas de práctica.' : p.texto)}</p>
      <p class="tut-haz"><b>Haz:</b> ${E(native && p.key === 'fin' ? 'Retira el demo conservando el respaldo y vuelve a tu proyecto anterior.' : typeof p.haz === 'function' ? p.haz(snap) : p.haz)}</p>${aviso}
      ${botonesAccion(p) ? `<div class="actions">${botonesAccion(p)}</div>` : ''}
      ${mensaje ? `<p class="tut-msg" role="status">${E(mensaje)}</p>` : ''}
      <p class="tut-estado ${ok ? 'ok' : ''}" role="status">${ok ? '✔ Paso completado' : '… Esperando a que lo hagas'}</p>
      <div class="actions tut-nav"><button class="btn sec sm" type="button" data-tut="back"${state.paso === 0 ? ' disabled' : ''}>Anterior</button>${ultimo ? '' : `<button class="btn sm" type="button" data-tut="next"${ok ? '' : ' disabled'}>Siguiente</button><button class="lnk" type="button" data-tut="saltar" title="Pasa al siguiente sin completar este">Saltar este paso ▸</button>`}</div></div>`;
    resaltar(); aplicarPos();
  }
  // Panel arrastrable: la posición se recuerda y se mantiene dentro de la ventana
  let pos = null; try { pos = JSON.parse(localStorage.getItem('tutPos') || 'null'); } catch { pos = null; }
  function aplicarPos() {
    if (!pos) { panel.classList.remove('moved'); panel.style.left = panel.style.top = ''; return; }
    const w = panel.offsetWidth || 380, h = panel.offsetHeight || 200;
    pos = { x: Math.min(Math.max(0, pos.x), Math.max(0, innerWidth - w)), y: Math.min(Math.max(0, pos.y), Math.max(0, innerHeight - 40)) };
    panel.classList.add('moved'); panel.style.left = pos.x + 'px'; panel.style.top = pos.y + 'px';
  }
  panel.addEventListener('pointerdown', ev => {
    const head = ev.target.closest('.tut-head'); if (!head || ev.target.closest('button')) return;
    const r = panel.getBoundingClientRect(), dx = ev.clientX - r.left, dy = ev.clientY - r.top;
    panel.classList.add('drag'); head.setPointerCapture?.(ev.pointerId);
    const mover = e => { pos = { x: e.clientX - dx, y: e.clientY - dy }; aplicarPos(); };
    const soltar = () => { panel.classList.remove('drag'); head.removeEventListener('pointermove', mover); head.removeEventListener('pointerup', soltar); try { localStorage.setItem('tutPos', JSON.stringify(pos)); } catch { /* sin almacenamiento */ } };
    head.addEventListener('pointermove', mover); head.addEventListener('pointerup', soltar);
  });
  panel.addEventListener('dblclick', ev => { if (ev.target.closest('.tut-head') && !ev.target.closest('button')) { pos = null; try { localStorage.removeItem('tutPos'); } catch { /* nada */ } aplicarPos(); } });
  panel.addEventListener('keydown', ev => {
    if (!ev.target.closest('.tut-head') || !ev.altKey || !/^Arrow/.test(ev.key)) return;
    const r = panel.getBoundingClientRect(); pos = pos || { x: r.left, y: r.top };
    pos = { x: pos.x + (ev.key === 'ArrowRight' ? 24 : ev.key === 'ArrowLeft' ? -24 : 0), y: pos.y + (ev.key === 'ArrowDown' ? 24 : ev.key === 'ArrowUp' ? -24 : 0) };
    aplicarPos(); ev.preventDefault();
  });
  function quitarFoco() { document.querySelectorAll('.tut-foco').forEach(el => el.classList.remove('tut-foco')); }
  function resaltar() {
    const p = paso(), sel = !panel.hidden && !hecho() && p.foco ? p.foco : '';
    document.querySelectorAll('.tut-foco').forEach(el => { if (!sel || !el.matches(sel)) el.classList.remove('tut-foco'); });
    if (sel) document.querySelectorAll(sel).forEach(el => el.classList.add('tut-foco'));
  }

  // Foto de lo necesario para comprobar el paso actual (solo pide lo que ese paso necesita)
  async function tick() {
    if (panel.hidden || ocupado || document.hidden) return;
    ocupado = true;
    try {
      const p = paso(), need = new Set(['demo', ...(p.necesita || [])]);
      demoInfo = await getJson('/api/tutorial/demo');
      snap = { demo: demoInfo, proyecto: app.proyecto(), vista: app.vista(), hash: decodeURIComponent(location.hash) };
      if (demoInfo.existe) {
        const q = `project=${DEMO}`;
        if (need.has('design')) snap.design = await getJson(`/api/design?${q}&fase=todas&all=1`);
        if (need.has('status')) snap.status = await getJson(`/api/status?${q}`);
        if (need.has('chat')) { const c = await getJson(`/api/chat?${q}&id=tutorialdemo`); snap.chat = { aplicado: (c.mensajes || []).some(m => (m.cambios || []).some(x => x.aplicado)) }; }
      }
      const antes = hecho();
      state = evaluar(state, snap);
      if (!antes && hecho()) { persist(); mensaje = ''; }
    } catch { /* el siguiente intento lo vuelve a probar */ }
    finally { ocupado = false; }
    paintPanel();
  }
  async function hacer(nombre, fn) {
    if (trabajando) return;
    trabajando = nombre; mensaje = ''; paintPanel();
    try { await fn(); }
    catch (e) { mensaje = e.message; toast(e.message, 'bad'); }
    finally { trabajando = ''; }
    await tick();
  }
  async function borrarDemo(terminar) {
    await hacer('borrar', async () => {
      const volver = state.anterior;
      if (app.proyecto() === DEMO) await app.seleccionar(volver, { sinDemo: true });   // primero sale del demo: que nada lo esté leyendo
      const r = await postJson('/api/tutorial/demo/borrar', {});
      const resultado = r.respaldo ? `Demo retirado; respaldo conservado en ${r.respaldo}` : 'Demo borrado';
      if (terminar) { set('finish'); panel.hidden = true; quitarFoco(); toast(r.respaldo ? `Tutorial terminado. ${resultado}` : 'Tutorial terminado. El demo se ha borrado.'); }
      else toast(resultado);
      await app.seleccionar(volver, { sinDemo: true });
    });
  }
  panel.addEventListener('click', async e => {
    const b = e.target.closest('[data-tut]'); if (!b) return;
    const a = b.dataset.tut;
    if (a === 'min') { min = !min; paintPanel(); return; }
    if (a === 'salir') { salir(); return; }
    if (a === 'back' || a === 'next' || a === 'saltar') { set(a); mensaje = ''; if (a !== 'back' && paso().key === 'enviar') app.irEtapa?.('backlog'); paintPanel(); panel.querySelector('h2')?.focus(); tick(); return; }
    if (a === 'ir-demo') { await app.seleccionar(DEMO); tick(); return; }
    if (hecho() && paso().accion !== 'borrar' && !(a === 'generar' && demoInfo && !demoInfo.existe)) return;   // paso completado: solo la barra inferior
    if (a === 'generar') {
      await hacer('generar', async () => {
        const r = await postJson('/api/tutorial/demo', {});
        if (r.respaldo) toast(native ? `Demo anterior conservado en ${r.respaldo}` : 'Había otro proyecto «demo»: se ha apartado como copia de respaldo, sin borrarlo.');
        await app.seleccionar(DEMO);
      });
      return;
    }
    if (a === 'simular' || a === 'simular-todo' || a === 'pausa' || a === 'reanudar') {
      await hacer(a, async () => {
        if (a.startsWith('simular') && app.vista() !== 'desarrollo') app.irA?.('desarrollo');
        const r = await postJson('/api/tutorial/simular', { project: DEMO, etapa: a === 'simular' ? 'siguiente' : a === 'simular-todo' ? 'todo' : a });
        mensaje = r.mensaje || '';
        if (a === 'pausa' || a === 'reanudar') set('event', { tipo: a });
        await app.recargar();
      });
      return;
    }
    if (a === 'borrar') await borrarDemo(true);
  });
  window.addEventListener('factory:tutorial', e => {
    if (!state.activo || e.detail?.proyecto !== DEMO) return;
    set('event', e.detail); tick();
  });
  setInterval(tick, 3000);
  setInterval(() => { if (!panel.hidden && !min && !document.hidden) resaltar(); }, 1000);
  addEventListener('resize', () => { if (pos) aplicarPos(); });

  help.addEventListener('click', () => show('help'));
  help.hidden = !state.enabled || state.activo;
  document.getElementById('general-settings').addEventListener('click', async () => { try { demoInfo = await getJson('/api/tutorial/demo'); } catch { /* sin datos del demo */ } show('settings'); });
  document.getElementById('tutorial-open').addEventListener('click', () => show('help'));
  if (state.activo) { panel.hidden = false; paintPanel(); tick(); }
  else if (!state.offered) show('welcome');
}
