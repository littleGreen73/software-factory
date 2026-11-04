// «Quitar proyecto de la factoría»: solo lo borra del registro; no toca el repo, la bóveda ni las ramas.
import { $, E, postJson, toast } from './ui.js';

export function openQuitar(nombre, onQuitado) {
  const dlg = $('dlg');
  dlg.innerHTML = `<form method="dialog" class="form" id="qp-form"><div class="eyebrow">Proyectos</div><div class="h1s">Quitar «${E(nombre)}» de la factoría</div>
    <p class="muted small">Solo se quita del registro del panel y del motor: <b>no se borra</b> el repositorio, la bóveda, las ramas ni el historial. Se guarda una copia del registro y puedes volver a adoptarlo con «Nuevo proyecto → Ya existe / Adoptar una existente». Si el motor está trabajando en él, no se permite.</p>
    <label for="qp-name">Escribe el nombre del proyecto para confirmar</label><input id="qp-name" autocomplete="off" placeholder="${E(nombre)}">
    <div class="err" id="qp-err" role="alert"></div>
    <div class="actions end"><button class="btn sec sm" type="button" data-cancel>Cancelar</button><button class="btn sm" type="submit" id="qp-ok" disabled>Quitar de la factoría</button></div></form>`;
  const ok = $('qp-ok');
  $('qp-name').addEventListener('input', e => { ok.disabled = e.target.value.trim() !== nombre; });
  dlg.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel'));
  dlg.querySelector('form').addEventListener('submit', async e => {
    e.preventDefault(); ok.disabled = true; $('qp-err').textContent = '';
    try {
      await postJson('/api/projects/quitar', { name: nombre, confirmar: true });
      dlg.close('ok'); toast(`«${nombre}» quitado de la factoría (los ficheros siguen en disco)`); onQuitado();
    } catch (err) { $('qp-err').textContent = err.message; ok.disabled = false; }
  });
  dlg.showModal(); $('qp-name').focus();
}
