// Un único bucle para todos los refrescos periódicos: no corre con la pestaña oculta, no solapa llamadas de una misma tarea
// y duerme hasta la siguiente tarea vencida (máximo MAX_ESPERA para notar que una tarea se activa).
const MAX_ESPERA = 2000;

export function crearPoll(env = {}) {
  const now = env.now || (() => Date.now());
  const setT = env.setT || ((f, ms) => setTimeout(f, ms));
  const clearT = env.clearT || (h => clearTimeout(h));
  const oculto = env.oculto || (() => typeof document !== 'undefined' && document.hidden);
  const tareas = new Map();
  let handle = null;

  function pasada() {
    handle = null;
    if (!oculto()) {
      const t0 = now();
      for (const t of tareas.values()) {
        if (t.busy || t.next > t0 || !t.activo()) continue;
        t.next = t0 + t.ms;
        t.busy = true;
        Promise.resolve().then(t.fn).catch(() => {}).finally(() => { t.busy = false; });
      }
    }
    programar();
  }

  function programar() {
    if (handle !== null) clearT(handle);
    handle = null;
    if (!tareas.size || oculto()) return;
    const t0 = now();
    let espera = MAX_ESPERA;
    for (const t of tareas.values()) if (t.activo()) espera = Math.min(espera, Math.max(0, t.next - t0));
    handle = setT(pasada, Math.max(espera, 50));
  }

  return {
    registrar(id, ms, activo, fn) {
      tareas.set(id, { ms, activo, fn, next: now() + ms, busy: false });
      programar();
    },
    quitar(id) { tareas.delete(id); programar(); },
    // Pospone la tarea tras un refresco hecho por otra vía (p. ej. un load manual)
    tocar(id) { const t = tareas.get(id); if (t) t.next = now() + t.ms; },
    despertar() { programar(); },
    ids: () => [...tareas.keys()],
  };
}

export const poll = crearPoll();
if (typeof document !== 'undefined') document.addEventListener('visibilitychange', () => { if (!document.hidden) poll.despertar(); });
