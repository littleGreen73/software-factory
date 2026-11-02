import path from 'node:path';
import { Worker } from 'node:worker_threads';

export function createIndexService() {
  const workers = new Map();
  let seq = 0;
  function call(home, method, ...args) {
    let entry = workers.get(home);
    if (!entry) {
      const worker = new Worker(new URL('./index-worker.js', import.meta.url), { workerData: { home } });
      entry = { worker, pending: new Map(), timer: null }; workers.set(home, entry);
      const fail = message => {
        clearTimeout(entry.timer);
        for (const { reject } of entry.pending.values()) reject(Object.assign(new Error(message), { status: 503 }));
        entry.pending.clear();
        if (workers.get(home) === entry) workers.delete(home);
      };
      worker.on('error', () => fail('No se pudo abrir el índice local. Revisa permisos, espacio y versión de Node.'));
      worker.on('exit', () => fail('El proceso de indexación se ha detenido; vuelve a intentarlo.'));
      worker.on('message', ({ id, value, error, status }) => {
        const p = entry.pending.get(id);
        if (!p) return;
        entry.pending.delete(id);
        if (error) p.reject(Object.assign(new Error(`Índice local: ${error}`), { status }));
        else p.resolve(value);
        if (!entry.pending.size) {
          worker.unref();
          entry.timer = setTimeout(() => {
            if (workers.get(home) !== entry || entry.pending.size) return;
            workers.delete(home);
            void worker.terminate();
          }, 60000);
          entry.timer.unref();
        }
      });
      worker.unref();
    }
    return new Promise((resolve, reject) => {
      const id = ++seq;
      clearTimeout(entry.timer);
      entry.pending.set(id, { resolve, reject });
      entry.worker.ref();
      entry.worker.postMessage({ id, method, args });
    });
  }
  async function close() {
    await Promise.all([...workers.values()].map(e => { clearTimeout(e.timer); return e.worker.terminate(); }));
    workers.clear();
  }
  // Cierra el índice de un proyecto (p. ej. antes de borrar su carpeta: SQLite mantiene el fichero abierto)
  async function forget(home) {
    for (const [key, entry] of [...workers]) {
      if (path.resolve(key).toLowerCase() !== path.resolve(home).toLowerCase()) continue;
      workers.delete(key); clearTimeout(entry.timer);
      for (const { reject } of entry.pending.values()) reject(Object.assign(new Error('El índice se ha cerrado'), { status: 503 }));
      entry.pending.clear();
      await entry.worker.terminate();
    }
  }
  function invalidate() {
    for (const entry of workers.values()) entry.worker.postMessage({ method: 'invalidate' });
  }
  return { call, close, invalidate, forget };
}
