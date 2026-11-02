import { parentPort, workerData } from 'node:worker_threads';
import { DocumentIndex } from './document-index.js';
import { HistoryIndex } from './history-index.js';

let index, history, last = 0, refreshAfterMs = 2000;
// Tope del intervalo adaptativo; los tests lo bajan para no depender de la velocidad de la máquina.
const maxRefreshMs = Math.max(0, Number(process.env.FACTORY_INDEX_REFRESH_MAX_MS) || 60000);
function reconcile() {
  const start = Date.now(), value = index.sync();
  last = Date.now();
  const durationMs = last - start;
  refreshAfterMs = Math.min(maxRefreshMs, Math.max(2000, durationMs * 9));
  return { ...value, durationMs, refreshAfterMs };
}
async function handle({ id, method, args }) {
  if (method === 'invalidate') { last = 0; return; }
  try {
    index ||= new DocumentIndex(workerData.home);
    if (['conversations', 'conversation', 'proposal', 'usage', 'live', 'taskRuns'].includes(method)) {
      history ||= new HistoryIndex(index.db, workerData.home);
      parentPort.postMessage({ id, value: history[method](...args) });
      return;
    }
    if (!['list', 'search', 'backlinks', 'resolveWiki', 'projectModel', 'queue', 'designData', 'sync'].includes(method)) throw new Error('Operación de índice no válida');
    if (method === 'sync') {
      const value = reconcile();
      parentPort.postMessage({ id, value }); return;
    }
    if (!last || Date.now() - last >= refreshAfterMs) reconcile();
    const value = {
      ...(method === 'projectModel' ? await index.projectModelAsync(...args) : index[method](...args)),
      refreshAfterMs,
    };
    parentPort.postMessage({ id, value });
  } catch (e) { parentPort.postMessage({ id, error: e.message, status: e.status || 503 }); }
}
let queue = Promise.resolve();
parentPort.on('message', message => { queue = queue.then(() => handle(message)); });
