// «Nuevo proyecto»: formulario con comprobación en seco. «Crear» solo se activa tras una comprobación sin errores y con el formulario sin tocar.
import { $, E, chip, postJson, toast } from './ui.js';

const NIVEL = { ok: ['ok', 'ok'], warn: ['warn', 'warn'], bad: ['bad', 'bad'] };

function resultHTML(r) {
  const filas = r.checks.map(c => `<li><span class="dot ${NIVEL[c.nivel][0]}"></span><div class="main"><div>${E(c.titulo)}</div>${c.detalle ? `<div class="sub">${E(c.detalle)}</div>` : ''}</div></li>`).join('');
  const plan = r.ok && r.plan.length ? `<div class="group">Se creará</div><ul class="list">${r.plan.map(p => `<li><span class="dot ok"></span><div class="main">${E(p)}</div></li>`).join('')}</ul>` : '';
  return `<div class="group">Comprobación · ${r.nivel === 'ok' ? chip('todo en orden', 'ok') : r.nivel === 'warn' ? chip('con avisos', 'warn') : chip('hay errores', 'bad')}</div><ul class="list">${filas}</ul>${plan}`;
}

export function openNuevo(onCreated) {
  const dlg = $('dlg');
  dlg.innerHTML = `<form method="dialog" class="form" id="np-form"><div class="eyebrow">Proyectos</div><div class="h1s">Nuevo proyecto</div>
    <p class="muted small">Primero «Comprobar»: no crea nada, solo revisa el repo, la bóveda y el comando de tests. «Crear» se activa cuando no hay errores.</p>
    <label for="np-name">Nombre</label><input id="np-name" name="name" autocomplete="off" placeholder="hodie" required maxlength="41">
    <label for="np-repo">Repositorio de código</label>
    <select id="np-repomode" name="repoKind"><option value="nuevo">Nuevo, vacío</option><option value="existente">Ya existe (URL o carpeta)</option></select>
    <div id="np-repo-box" hidden>
      <input id="np-repo" name="repo" autocomplete="off" placeholder="https://github.com/usuario/hodie.git  ·  C:\\ruta\\al\\repo" style="margin-top:8px">
      <select name="repoMode" id="np-mode" style="margin-top:8px"><option value="clonar">Clonar en una copia dedicada (recomendado: tu carpeta no se toca)</option><option value="enlazar">Trabajar en la carpeta indicada (la factory crea ramas en ella)</option></select>
    </div>
    <label for="np-vk">Bóveda de conocimiento</label>
    <select id="np-vk" name="vaultKind"><option value="nueva">Nueva, desde la plantilla</option><option value="existente">Adoptar una existente</option></select>
    <div id="np-vault-box" hidden><input id="np-vault" name="vault" autocomplete="off" placeholder="C:\\ruta\\a\\la\\boveda" style="margin-top:8px">
      <div class="sub" style="margin-top:6px">No se modifica nada de lo que ya hay: solo se crea lo que falte (carpetas de tareas, specs…).</div>
      <label class="chk" style="margin-top:10px!important"><input type="checkbox" name="sharedVault" id="np-shared"> Bóveda compartida con otro proyecto (p. ej. un engine y su app: dos repos, una bóveda). Cada tarea llevará <code>proyecto: nombre</code>.</label></div>
    <label for="np-test">Comando de tests</label><input id="np-test" name="testCmd" value="npm test" maxlength="200">
    <label for="np-base">Rama base</label><input id="np-base" name="baseBranch" value="main" maxlength="60">
    <label class="chk" style="margin-top:12px!important"><input type="checkbox" name="runTests" id="np-run"> Probar los tests ahora (línea base; solo con repo local, puede tardar)</label>
    <div id="np-out" class="hand" aria-live="polite"></div>
    <div class="err" id="np-err" role="alert"></div>
    <div class="actions end"><button class="btn sec sm" type="button" data-cancel>Cancelar</button>
      <button class="btn sec sm" type="button" id="np-check">Comprobar</button>
      <button class="btn sm" type="submit" id="np-create" disabled>Crear</button></div></form>`;
  const form = dlg.querySelector('form');
  const vals = () => {
    const f = new FormData(form);
    return {
      name: String(f.get('name') || '').trim(),
      repo: f.get('repoKind') === 'existente' ? String(f.get('repo') || '').trim() : '',
      repoMode: f.get('repoMode'),
      vault: f.get('vaultKind') === 'existente' ? String(f.get('vault') || '').trim() : '',
      testCmd: String(f.get('testCmd') || '').trim() || 'npm test',
      baseBranch: String(f.get('baseBranch') || '').trim() || 'main',
      runTests: f.get('runTests') === 'on',
      sharedVault: f.get('vaultKind') === 'existente' && f.get('sharedVault') === 'on',
    };
  };
  const reset = () => { $('np-create').disabled = true; };
  const sync = () => { $('np-repo-box').hidden = $('np-repomode').value !== 'existente'; $('np-vault-box').hidden = $('np-vk').value !== 'existente'; reset(); };
  form.addEventListener('input', sync); form.addEventListener('change', sync);
  form.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel'));
  $('np-check').addEventListener('click', async () => {
    const b = $('np-check'); b.disabled = true; b.textContent = 'Comprobando…'; $('np-err').textContent = ''; reset();
    try {
      const r = await postJson('/api/projects/check', vals());
      $('np-out').innerHTML = resultHTML(r);
      $('np-create').disabled = !r.ok;
    } catch (e) { $('np-err').textContent = e.message; }
    b.disabled = false; b.textContent = 'Comprobar';
  });
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const ok = $('np-create'); ok.disabled = true; ok.textContent = 'Creando…'; $('np-err').textContent = '';
    try {
      const r = await postJson('/api/projects/new', vals());
      dlg.close('ok');
      toast(`Proyecto «${r.nombre}» creado`);
      onCreated(r.nombre);
    } catch (err) { $('np-err').textContent = err.message; ok.disabled = false; ok.textContent = 'Crear'; }
  });
  dlg.showModal();
  $('np-name').focus();
}
