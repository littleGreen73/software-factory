// Pantalla «Configuración» de IA: dar de alta proveedores propios con sus claves y asignarlos por rol y como respaldo.
// Las claves se envían al motor local y no vuelven al navegador (solo se muestran sus 4 últimas cifras).
import { E, chip, postJson, toast } from './ui.js';
import { provCfg, loadConfig } from './proveedores.js';

const PLANTILLAS = {
  pasarela: { etiqueta: 'Modelo vía pasarela compatible con Claude (LiteLLM, OpenRouter, DeepSeek…)', adaptador: 'claude', env: ['ANTHROPIC_BASE_URL', 'ANTHROPIC_AUTH_TOKEN'] },
  anthropic: { etiqueta: 'Claude con clave de API', adaptador: 'claude', env: ['ANTHROPIC_API_KEY'] },
  openai: { etiqueta: 'OpenAI con clave de API (Codex)', adaptador: 'codex', env: ['OPENAI_API_KEY'] },
  openaiDirect: { etiqueta: 'OpenAI · API directa (consumo API)', adaptador: 'openai-api', env: ['OPENAI_API_KEY'] },
  anthropicDirect: { etiqueta: 'Anthropic · API directa (consumo API)', adaptador: 'anthropic-api', env: ['ANTHROPIC_API_KEY'] },
  geminiDirect: { etiqueta: 'Gemini · API directa (consumo API)', adaptador: 'gemini-api', env: ['GEMINI_API_KEY'] },
  deepseekDirect: { etiqueta: 'DeepSeek · API directa (consumo API)', adaptador: 'deepseek-api', env: ['DEEPSEEK_API_KEY'] },
  copilot: { etiqueta: 'Copilot con token', adaptador: 'copilot', env: ['COPILOT_GITHUB_TOKEN'] },
};
const ROLES = [['spec_writer', 'Spec writer'], ['builder', 'Builder'], ['reviewer', 'Reviewer']];
const vacio = () => ({ nombre: '', adaptador: 'claude', modelo: '', env: [{ nombre: '', valor: '', puesta: false }], editando: false });
let borrador = vacio();

const opciones = (c, sel, vacioTxt) => `${vacioTxt != null ? `<option value=""${sel ? '' : ' selected'}>${E(vacioTxt)}</option>` : ''}${[...(c.integrados || ['claude', 'copilot', 'codex']), ...c.propios.map(p => p.nombre)].map(n => `<option value="${E(n)}"${n === sel ? ' selected' : ''}>${E(n)}</option>`).join('')}`;

export function configHTML(c) {
  if (c.error) return `<div class="card" role="alert"><div class="label">No se pudo cargar la configuración</div><p>${E(c.error)}</p><p class="muted small">Corrige el archivo local o la conexión y pulsa Actualizar. No se han sustituido tus proveedores.</p></div>`;
  const b = borrador;
  const lista = c.propios.length ? `<ul class="list">${c.propios.map(p => `<li><div class="main"><b>${E(p.nombre)}</b> ${chip(p.adaptador, 'wip')} ${p.modelo ? `<span class="muted small mono">${E(p.modelo)}</span>` : ''}
      <div class="chips">${p.env.map(v => chip(`${v.nombre} ${v.puesta ? '••••' + E(v.fin) : 'sin valor'} · ${v.protegida ? 'Windows DPAPI' : 'legado sin cifrar'}`, v.protegida ? '' : 'warn')).join('')}</div></div>
      <div class="actions"><button class="btn sec sm" type="button" data-pc="editar" data-n="${E(p.nombre)}">Editar</button> <button class="btn sec sm" type="button" data-pc="borrar" data-n="${E(p.nombre)}">Quitar</button></div></li>`).join('')}</ul>`
    : '<div class="muted small">Todavía no hay proveedores propios. Usa el formulario para añadir el primero.</div>';
  const filas = b.env.map((v, i) => `<div class="pc-env"><input class="pc-in" data-pc-env="nombre" data-i="${i}" value="${E(v.nombre)}" placeholder="NOMBRE_DE_VARIABLE" aria-label="Nombre de la variable" spellcheck="false" autocomplete="off">
      <input class="pc-in" data-pc-env="valor" data-i="${i}" type="${/URL|HOST|ENDPOINT/.test(v.nombre) ? 'text' : 'password'}" value="${E(v.valor)}" placeholder="${v.puesta ? 'guardada (déjalo vacío para conservarla)' : 'valor / clave'}" aria-label="Valor" autocomplete="new-password" spellcheck="false">
      <button class="btn sec sm" type="button" data-pc="quitar-var" data-i="${i}" aria-label="Quitar variable">✕</button></div>`).join('');
  const prov = r => c.porRol[r] || '';
  const roles = [...ROLES];
  if (c.rolesAsignables?.includes('assistant')) roles.push(['assistant', 'Chat / asistente']);
  if (c.rolesAsignables?.includes('vault_prompt')) roles.push(['vault_prompt', 'Prompts de la bóveda']);
  return `<div class="card"><div class="label">Proveedores propios</div>${lista}${c.propios.some(p => p.env.some(v => !v.protegida)) ? '<button class="btn sec sm" type="button" data-pc="proteger">Proteger credenciales existentes con Windows</button>' : ''}</div>
    <div class="card"><div class="label">${b.editando ? `Editar «${E(b.nombre)}»` : 'Añadir proveedor'}</div>
      <div class="pc-plant">${Object.entries(PLANTILLAS).map(([k, p]) => `<button class="btn sec sm" type="button" data-pc="plantilla" data-k="${k}">${E(p.etiqueta)}</button>`).join('')}</div>
      <div class="pc-grid">
        <label>Nombre<input class="pc-in" data-pc-f="nombre" value="${E(b.nombre)}" placeholder="p. ej. deepseek" ${b.editando ? 'readonly' : ''} autocomplete="off"></label>
        <label>Se ejecuta con<select class="pc-in" data-pc-f="adaptador">${c.adaptadores.map(a => `<option${a === b.adaptador ? ' selected' : ''}>${a}</option>`).join('')}</select></label>
        <label>Modelo<input class="pc-in" data-pc-f="modelo" value="${E(b.modelo)}" placeholder="nombre del modelo" autocomplete="off"></label>
      </div>
      <div class="label pc-sub">Claves y variables de entorno</div>${filas}
      <div class="actions"><button class="btn sec sm" type="button" data-pc="mas-var">+ Añadir variable</button> <button class="btn sm" type="button" data-pc="guardar">Guardar proveedor</button>${b.editando ? ' <button class="btn sec sm" type="button" data-pc="cancelar">Cancelar</button>' : ''}</div>
      <div class="sub">Las variables se guardan cifradas con Windows DPAPI para este usuario (<code>engine/providers.json</code>, fuera de Git). No son portables a otro usuario/equipo: allí tendrás que introducirlas de nuevo. Solo se descifran al lanzar el agente; no se devuelven al navegador. Los proveedores «API directa» consumen y facturan cuota de API; no usan la suscripción del CLI. El coste en USD se marcará desconocido si el proveedor no lo entrega.</div>
      <p class="sub"><strong>Antes de usar Gemini API:</strong> comprueba si el proyecto tiene facturación activa. Con el nivel sin cargo, Google indica que prompts y respuestas pueden usarse para mejorar productos y ser procesados por revisores humanos; no envíes información sensible, confidencial ni personal. La cuota de pago tiene condiciones distintas. <a href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noopener">Consulta los términos oficiales</a>. La factory no puede detectar tu modalidad de facturación o región.</p></div>
    <div class="card"><div class="label">Uso en este proyecto</div>
      <div class="pc-grid">${roles.map(([r, n]) => `<label>${n}<select class="pc-in" data-pc-rol="${r}">${opciones(c, prov(r), `Por defecto (${c.proveedor})`)}</select></label>`).join('')}</div>
      <div class="label pc-sub">Respaldo si se agota la cuota (en orden)</div>
      <div class="pc-grid">${[0, 1].map(i => `<label>Respaldo ${i + 1}<select class="pc-in" data-pc-resp="${i}">${opciones(c, c.respaldo[i] || '', 'Ninguno')}</select></label>`).join('')}</div>
      <div class="actions"><button class="btn sm" type="button" data-pc="asignar">Guardar uso</button></div></div>
    ${limitesHTML(c.limites)}`;
}

const LIM_UI = [
  ['MaxCallsPerTask', 'Llamadas máximas por tarea', '1'], ['MaxCostUSDPerTask', 'Gasto máximo por tarea (USD)', '0.01'],
  ['MaxCallsPerProject', 'Llamadas máximas del proyecto', '1'], ['MaxCostUSDPerProject', 'Gasto máximo del proyecto (USD)', '0.01'],
  ['MaxRounds', 'Vueltas builder ↔ reviewer', '1'],
];
export function limitesHTML(l) {
  if (!l) return '';
  return `<div class="card"><div class="label">Límites de gasto</div>
      <div class="pc-grid">${LIM_UI.map(([k, n, step]) => `<label>${E(n)}<input class="pc-in" type="number" min="${k === 'MaxRounds' ? 1 : 0}" step="${step}" data-pc-lim="${k}" value="${E(l[k])}" inputmode="decimal"></label>`).join('')}</div>
      <div class="actions"><button class="btn sm" type="button" data-pc="limites">Guardar límites</button></div>
      <div class="sub">0 = sin límite. El motor reserva cada llamada (incluidos reintentos, respaldos y chat) antes de hacerla y, al llegar al tope, pausa la tarea por presupuesto. Una llamada ya en curso puede superar el saldo en USD; un coste desconocido cuenta como agotado si hay límite en USD. Se guardan en <code>factory.psd1</code> del proyecto.</div></div>`;
}

export function bindConfig(root, getProject, refresh) {
  const cfg = () => provCfg[getProject()];
  root.addEventListener('input', e => {
    const t = e.target;
    if (t.dataset.pcF) borrador[t.dataset.pcF] = t.value;
    else if (t.dataset.pcEnv) borrador.env[+t.dataset.i][t.dataset.pcEnv] = t.value;
  });
  root.addEventListener('change', e => {
    const t = e.target, c = cfg();
    if (!c) return;
    if (t.dataset.pcRol) { if (t.value) c.porRol[t.dataset.pcRol] = t.value; else delete c.porRol[t.dataset.pcRol]; }
    else if (t.dataset.pcResp !== undefined) { const r = [...c.respaldo]; r[+t.dataset.pcResp] = t.value; c.respaldo = r.filter(Boolean); }
    else if (t.dataset.pcEnv === 'nombre') refresh();
  });
  root.addEventListener('click', async e => {
    const b = e.target.closest('[data-pc]');
    if (!b) return;
    const a = b.dataset.pc, c = cfg(), p = getProject();
    try {
      if (a === 'plantilla') { const t = PLANTILLAS[b.dataset.k]; borrador = { ...vacio(), adaptador: t.adaptador, env: t.env.map(n => ({ nombre: n, valor: '', puesta: false })) }; refresh(); }
      else if (a === 'mas-var') { borrador.env.push({ nombre: '', valor: '', puesta: false }); refresh(); }
      else if (a === 'quitar-var') { borrador.env.splice(+b.dataset.i, 1); refresh(); }
      else if (a === 'cancelar') { borrador = vacio(); refresh(); }
      else if (a === 'editar') {
        const x = c.propios.find(q => q.nombre === b.dataset.n);
        borrador = { nombre: x.nombre, adaptador: x.adaptador, modelo: x.modelo, editando: true, env: x.env.map(v => ({ nombre: v.nombre, valor: v.valor || '', puesta: !!v.puesta && !v.valor })) };
        refresh();
      }
      else if (a === 'guardar') {
        await postJson('/api/proveedores/guardar', { nombre: borrador.nombre, adaptador: borrador.adaptador, modelo: borrador.modelo, env: borrador.env.filter(v => v.nombre.trim()).map(v => ({ nombre: v.nombre, valor: v.valor })) });
        toast(`Proveedor «${borrador.nombre}» guardado`); borrador = vacio(); await loadConfig(p); refresh();
      }
      else if (a === 'proteger') {
        if (!confirm('¿Cifrar las credenciales locales existentes con Windows DPAPI? Solo este usuario de Windows podrá descifrarlas. En otro equipo o usuario deberás introducirlas de nuevo.')) return;
        await postJson('/api/proveedores/proteger', {}); toast('Credenciales protegidas para este usuario de Windows'); await loadConfig(p); refresh();
      }
      else if (a === 'borrar') {
        if (!confirm(`¿Quitar el proveedor «${b.dataset.n}» y sus claves de este equipo?`)) return;
        await postJson('/api/proveedores/borrar', { nombre: b.dataset.n }); toast('Proveedor quitado'); await loadConfig(p); refresh();
      }
      else if (a === 'asignar') {
        await postJson('/api/proveedores/asignar', { project: p, porRol: c.porRol, respaldo: c.respaldo }); toast('Uso guardado en el proyecto'); await loadConfig(p); refresh();
      }
      else if (a === 'limites') {
        const limites = Object.fromEntries([...root.querySelectorAll('[data-pc-lim]')].map(i => [i.dataset.pcLim, i.value.trim()]));
        await postJson('/api/proveedores/limites', { project: p, limites }); toast('Límites guardados en el proyecto'); await loadConfig(p); refresh();
      }
    } catch (err) { toast(err.message, 'bad'); }
  });
}
