import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';

const exec = promisify(execFile);
const providersFile = engineDir => process.env.FACTORY_PROVIDERS || path.join(engineDir, 'providers.json');
function providerSource(file) {
  try { return fs.readFileSync(file); }
  catch (e) { if (e.code === 'ENOENT') return Buffer.alloc(0); throw e; }
}
export const configVersion = (home, engineDir, sourceFile = providersFile(engineDir)) => crypto.createHash('sha256').update(fs.readFileSync(path.join(home, 'factory.psd1'))).update('\0').update(providerSource(sourceFile)).digest('hex');
export async function executionPreview(engineDir, home, action, args, run = exec, sourceFile = providersFile(engineDir)) {
  const version = configVersion(home, engineDir, sourceFile);
  let config;
  try {
    const { stdout } = await run('powershell', ['-NoProfile', '-NonInteractive', '-File', path.join(engineDir, 'scripts', 'preview-project.ps1'), '-HomePath', home], { encoding: 'utf8', windowsHide: true, timeout: 60000, maxBuffer: 65536 });
    config = JSON.parse(stdout.replace(/^\uFEFF/, ''));
  } catch { throw Object.assign(new Error('No se pudo revisar factory.psd1. Comprueba su formato, permisos y la disponibilidad de PowerShell; no se ha ejecutado la acción.'), { status: 503 }); }
  let custom;
  try {
    const raw = providerSource(sourceFile);
    custom = raw.length ? JSON.parse(raw.toString('utf8').replace(/^\uFEFF/, '')) : {};
    if (!custom || typeof custom !== 'object' || Array.isArray(custom)) throw new Error('Invalid provider map');
  }
  catch { throw Object.assign(new Error('No se pudo revisar la configuración de proveedores; comprueba el archivo local antes de ejecutar.'), { status: 503 }); }
  if (configVersion(home, engineDir, sourceFile) !== version) throw Object.assign(new Error('La configuración cambió durante la revisión; vuelve a intentarlo'), { status: 409 });
  const roles = Object.fromEntries(Object.entries(config.roles).map(([role, v]) => [role, {
    ...v, ...(custom[v.provider] ? { adapter: custom[v.provider].adaptador, model: custom[v.provider].modelo || v.model } : {}),
  }]));
  const billing = v => {
    if (['openai-api', 'anthropic-api', 'gemini-api', 'deepseek-api'].includes(v.adapter || v.provider)) return 'API directa: consumo facturado por el proveedor; no usa la suscripción del CLI. El coste USD se marca desconocido si no se mide.';
    if ((v.adapter || v.provider) === 'claude') return 'CLI Claude: usa la sesión/cuenta configurada en el CLI.';
    if ((v.adapter || v.provider) === 'copilot') return 'CLI Copilot: contabiliza peticiones premium; no informa USD.';
    if ((v.adapter || v.provider) === 'codex') return 'CLI Codex: contabiliza tokens; no informa USD.';
    return 'Consulta la modalidad de facturación del proveedor configurado.';
  };
  for (const role of Object.keys(roles)) roles[role].billing = billing(roles[role]);
  const pipelineRoles = Object.fromEntries(['spec_writer', 'builder', 'reviewer'].map(role => [role, roles[role]]));
  const effects = {
    run: 'Los agentes pueden editar archivos, ejecutar tests y crear commits en ramas de trabajo. El cierre de riesgo bajo puede fusionar en target. Si AutoPR está activo, un cierre puede publicar un PR.',
    chat: 'El agente consulta la bóveda y envía contexto al proveedor. Se guarda la conversación; una propuesta documental solo se aplica con otra confirmación.',
    ask: 'El agente consulta la bóveda y envía contexto al proveedor; se solicita solo lectura.',
    gendoc: 'El agente redacta un borrador usando contexto de la bóveda. No se guarda el documento hasta que lo confirmes aparte.',
    'vault-prompt': 'El agente puede crear o modificar documentos de la bóveda. Esta acción no tiene revisión de diff previa a cada escritura.',
    tests: 'Se ejecuta TestCmd en target con los permisos de tu usuario. No es un sandbox: el comando configurado puede escribir archivos o acceder a la red.',
    'import-issues': 'Lee GitHub con tu sesión de gh y crea tareas locales a partir de las issues seleccionadas.',
    publicar: args.modo === 'publicar' ? 'Publica ramas y PR en el remoto configurado. AutoMergeBajo puede solicitar auto-merge para riesgo bajo; riesgo alto queda para revisión.' : 'Simulación de publicación; no empuja ramas ni crea PR.',
  };
  return {
    version, repository: path.join(home, 'target'), vault: path.join(home, 'vault'),
    providers: action === 'run' ? pipelineRoles : ['ask', 'gendoc', 'chat', 'vault-prompt'].includes(action) ? { assistant: roles[action === 'vault-prompt' ? 'vault_prompt' : 'assistant'] } : {},
    config, effects: effects[action] || 'Consulta informativa local; no ejecuta agentes.',
    isolation: 'Los CLI aplican sus propios permisos; la API directa solo recibe funciones locales con allowlist por rol. Ninguna opción es un sandbox del sistema operativo.',
  };
}
