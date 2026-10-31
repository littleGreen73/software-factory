import { E } from './ui.js';
import { DESIGN_STAGES, DEV_STAGES } from './stages.js';
import { LESSONS, initialProgress, loadProgress, saveProgress, transition } from './tutorial-model.js';

export function bindTutorial(getView) {
  let state = initialProgress(), error = '', mode = 'welcome', returnFocus = null;
  let diagnosticsResult = null;
  try { state = loadProgress(localStorage); }
  catch { error = 'No se pudo leer el progreso local. Puedes usar el tutorial, pero no se garantiza conservarlo.'; }
  const dialog = document.createElement('dialog');
  dialog.id = 'tutorial-dialog';
  dialog.setAttribute('aria-labelledby', 'tutorial-title');
  document.body.append(dialog);
  const help = document.createElement('button');
  help.type = 'button'; help.className = 'btn sec sm tutorial-help';
  help.textContent = 'Ayuda de esta fase';
  document.body.append(help);
  const persist = () => {
    try { saveProgress(localStorage, state); error = ''; }
    catch { error = 'No se pudo guardar la preferencia o el progreso local. Se conservará solo mientras esta página siga abierta.'; }
    help.hidden = !state.enabled;
  };
  const show = next => {
    mode = next;
    if (!dialog.open) { returnFocus = document.activeElement; dialog.showModal(); }
    paint();
  };
  function close() {
    dialog.close();
    const target = returnFocus && returnFocus !== document.body && returnFocus.isConnected && returnFocus.getClientRects().length ? returnFocus : document.getElementById('more');
    target?.focus();
  }
  function paint() {
    const lesson = { ...LESSONS[state.step] }, done = state.completed.includes(lesson.key);
    if (lesson.key === 'chat' && state.decision === 'rejected') lesson.result = 'Propuesta rechazada en la demo. La copia didáctica no se ha modificado.';
    let title, body;
    if (mode === 'welcome') {
      title = 'Aprende a usar tu Software Factory';
      body = '<p>Recorre las fases con una demo ficticia. No necesitas credenciales, no se modifica tu repositorio y no se consume IA.</p><div class="actions"><button class="btn" data-tutorial="start">Aprender con la demo</button><button class="btn sec" data-tutorial="skip">Continuar sin tutorial</button></div><p class="muted small">Puedes cambiarlo después en Más → Configuración general.</p>';
    } else if (mode === 'settings') {
      title = 'Configuración general';
      body = `<p>Tutorial: <strong>${state.enabled ? 'activado' : 'desactivado'}</strong>. Las preferencias se guardan en este navegador; no se comparten entre equipos.</p><div class="actions"><button class="btn" data-tutorial="${state.enabled ? 'disable' : 'enable'}">${state.enabled ? 'Desactivar ayudas' : 'Activar ayudas'}</button><button class="btn sec" data-tutorial="start">Continuar demo</button><button class="btn sec" data-tutorial="reset">Reiniciar progreso…</button><button class="btn sec" data-tutorial="help">Ayuda por fases</button><button class="btn sec" data-tutorial="diagnostics">Diagnóstico local</button></div><p class="small">Desactivar el tutorial solo oculta las ayudas. No desactiva confirmaciones, controles de gasto ni protecciones. Los proveedores de IA siguen configurándose en su vista.</p>`;
    } else if (mode === 'reset') {
      title = '¿Reiniciar el tutorial?';
      body = '<p>Solo se borrarán los pasos y la nota ficticia del tutorial. No cambia ningún proyecto ni su historial.</p><div class="actions"><button class="btn" data-tutorial="confirm-reset">Reiniciar tutorial</button><button class="btn sec" data-tutorial="settings">Cancelar</button></div>';
    } else if (mode === 'help') {
      title = 'Cómo interactuar con cada fase';
      const current = getView();
      const stages = current === 'diseno' ? DESIGN_STAGES : current === 'desarrollo' ? DEV_STAGES : [...DESIGN_STAGES, ...DEV_STAGES];
      body = `<p>Ayuda informativa: abrirla no ejecuta acciones. Las operaciones de tu proyecto siguen siendo reales y pueden consumir cuota.</p>${stages.map(s => `<details><summary>${E(s.nombre)} · ${E(s.corto)}</summary><p>${E(s.que)}</p><dl><dt>Quién</dt><dd>${E(s.quien)}</dd><dt>Preparar</dt><dd>${E(s.entra)}</dd><dt>Revisar el resultado</dt><dd>${E(s.sale)}</dd><dt>Cuándo avanzar</dt><dd>${E(s.listo)}</dd></dl></details>`).join('')}<button class="btn" data-tutorial="start">Practicar sin cuota</button>`;
    } else if (mode === 'diagnostics') {
      title = 'Diagnóstico local';
      body = '<p id="tutorial-diagnostics" role="status">Comprobando herramientas sin ejecutar IA…</p><p class="small">No se comprueba el inicio de sesión ni la cuota: eso depende del proveedor. La descarga solo contiene los datos mostrados; no se envía a nadie. No incluyas credenciales en mensajes de soporte.</p><button class="btn sec" data-tutorial="export-diagnostics" disabled>Descargar diagnóstico revisado</button><button class="btn sec" data-tutorial="settings">Volver</button>';
    } else {
      title = `${state.step + 1}/${LESSONS.length} · ${lesson.nombre}`;
      const demoExtra = lesson.key === 'documentos'
        ? `<label>Nota ficticia<textarea id="tutorial-note" maxlength="2000" rows="4">${E(state.note)}</textarea></label>`
        : lesson.key === 'chat' ? state.decision === 'accepted' ? `<p>Nota ficticia tras aceptar:</p><pre class="tutorial-diff">${E(state.note)}</pre>` : `<p>Propuesta simulada para la nota:</p><pre class="tutorial-diff">- ${E(state.note)}\n+ Las cantidades deben ser positivas y enteras.</pre>` : '';
      body = `<p class="tutorial-banner" role="status">Demo: datos y resultados simulados; sin consumo de IA.</p><p>${E(lesson.que)}</p><dl><dt>Quién interviene</dt><dd>${E(lesson.quien)}</dd><dt>Qué preparas</dt><dd>${E(lesson.entra)}</dd><dt>Qué revisar</dt><dd>${E(lesson.sale)}</dd><dt>Cuándo avanzar</dt><dd>${E(lesson.listo)}</dd></dl>${demoExtra}<div class="actions"><button class="btn" data-tutorial="complete">${E(lesson.action)}</button>${lesson.key === 'chat' ? '<button class="btn sec" data-tutorial="reject">Rechazar propuesta simulada</button>' : ''}</div>${done ? `<p class="tutorial-result" role="status">${E(lesson.result)}</p>` : ''}<div class="actions tutorial-navigation"><button class="btn sec" data-tutorial="back"${state.step === 0 ? ' disabled' : ''}>Anterior</button>${state.step < LESSONS.length - 1 ? `<button class="btn" data-tutorial="next"${done ? '' : ' disabled'}>Siguiente</button>` : `<button class="btn" data-tutorial="close"${done ? '' : ' disabled'}>Volver a mi proyecto</button>`}<button class="btn sec" data-tutorial="close">Salir y retomar después</button></div>`;
    }
    dialog.innerHTML = `<header class="tutorial-header"><h2 id="tutorial-title" tabindex="-1">${E(title)}</h2><button class="btn sec sm" data-tutorial="${mode === 'welcome' ? 'skip' : 'close'}" aria-label="Cerrar">Cerrar</button></header>${error ? `<p role="alert" class="tutorial-error">${E(error)}</p>` : ''}${body}`;
    dialog.querySelector('#tutorial-title').focus();
  }
  dialog.addEventListener('click', async event => {
    const action = event.target.closest('[data-tutorial]')?.dataset.tutorial;
    if (!action) return;
    if (action === 'close') { close(); return; }
    if (['settings', 'reset', 'help'].includes(action)) { show(action); return; }
    if (action === 'diagnostics') {
      diagnosticsResult = null;
      show(action);
      try {
        const { getJson } = await import('./ui.js');
        const data = await getJson('/api/diagnostics');
        if (mode !== 'diagnostics' || !dialog.open) return;
        diagnosticsResult = data;
        dialog.querySelector('#tutorial-diagnostics').innerHTML = `<strong>Versión ${E(data.application.version)} · ${E(data.platform)} · Node ${E(data.node)}</strong><ul>${data.tools.map(t => `<li>${E(t.name)}: ${t.available ? 'disponible' : 'no encontrado o no ejecutable'}</li>`).join('')}</ul><details><summary>Revisar todos los datos de la descarga</summary><pre>${E(JSON.stringify(data, null, 2))}</pre></details>`;
        dialog.querySelector('[data-tutorial="export-diagnostics"]').disabled = false;
      } catch (e) {
        if (mode === 'diagnostics' && dialog.open) dialog.querySelector('#tutorial-diagnostics').textContent = `No se pudo obtener el diagnóstico: ${e.message}`;
      }
      return;
    }
    if (action === 'export-diagnostics') {
      if (!diagnosticsResult || mode !== 'diagnostics') return;
      const url = URL.createObjectURL(new Blob([JSON.stringify(diagnosticsResult, null, 2)], { type: 'application/json' }));
      const link = document.createElement('a'); link.href = url; link.download = 'factory-diagnostics.json'; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      return;
    }
    if (action === 'start') { state = transition(state, 'enable'); persist(); show('demo'); return; }
    if (action === 'skip') { state = transition(state, action); persist(); if (error) show('settings'); else close(); return; }
    if (action === 'enable' || action === 'disable') { state = transition(state, action); persist(); show('settings'); return; }
    if (action === 'confirm-reset') { state = transition(state, 'reset'); persist(); show('settings'); return; }
    if (mode !== 'demo') return;
    if (action === 'complete' || action === 'reject') {
      const note = dialog.querySelector('#tutorial-note');
      if (note) state.note = note.value.slice(0, 2000);
      if (LESSONS[state.step].key === 'chat' && action !== 'reject') state.note = 'Las cantidades deben ser positivas y enteras.';
      if (LESSONS[state.step].key === 'chat') state.decision = action === 'reject' ? 'rejected' : 'accepted';
      state = transition(state, 'complete');
      persist(); paint();
      if (action === 'reject') dialog.querySelector('.tutorial-result').textContent = 'Propuesta rechazada en la demo. La copia didáctica no se ha modificado.';
      return;
    }
    state = transition(state, action); persist(); paint();
  });
  dialog.addEventListener('input', event => {
    if (event.target.id !== 'tutorial-note') return;
    state.note = event.target.value.slice(0, 2000); persist();
    const alert = dialog.querySelector('.tutorial-error');
    if (error && !alert) { const p = document.createElement('p'); p.className = 'tutorial-error'; p.setAttribute('role', 'alert'); p.textContent = error; dialog.prepend(p); }
    else if (!error && alert) alert.remove();
  });
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    if (mode === 'welcome') { state = transition(state, 'skip'); persist(); }
    if (error) show('settings'); else close();
  });
  help.addEventListener('click', () => show('help'));
  help.hidden = !state.enabled;
  document.getElementById('general-settings').addEventListener('click', () => show('settings'));
  document.getElementById('tutorial-open').addEventListener('click', () => show('help'));
  if (!state.offered) show('welcome');
}
