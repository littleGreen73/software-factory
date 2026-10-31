import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import os from 'node:os';
import fs from 'node:fs';
import crypto from 'node:crypto';

const exec = promisify(execFile);
export const TOOL_NAMES = ['git', 'powershell', 'claude', 'copilot', 'codex', 'gh'];

// Discover commands without invoking providers, authentication or network requests.
export async function diagnostics(run = exec) {
  const command = `$ErrorActionPreference='Stop'; @(${TOOL_NAMES.map(n => `'${n}'`).join(',')}) | ForEach-Object { [pscustomobject]@{name=$_;available=([bool](Get-Command $_ -ErrorAction SilentlyContinue))} } | ConvertTo-Json -Compress`;
  const { stdout } = await run('powershell', ['-NoProfile', '-NonInteractive', '-Command', command], {
    encoding: 'utf8', windowsHide: true, timeout: 10000, maxBuffer: 65536,
  });
  const tools = JSON.parse(stdout.replace(/^\uFEFF/, ''));
  if (!Array.isArray(tools) || tools.length !== TOOL_NAMES.length || tools.some((t, i) => t.name !== TOOL_NAMES[i] || typeof t.available !== 'boolean')) {
    throw new Error('Respuesta de diagnóstico no válida');
  }
  const application = JSON.parse(fs.readFileSync(new URL('../package.json', import.meta.url), 'utf8'));
  const prompts = ['spec_writer', 'builder', 'reviewer'].map(name => {
    const content = fs.readFileSync(new URL(`../prompts/${name}.md`, import.meta.url), 'utf8');
    return { name, version: content.match(/^<!--\s*prompt-version:\s*([\d.]+)\s*-->/m)?.[1] || null, sha256: crypto.createHash('sha256').update(content).digest('hex') };
  });
  return { application: { version: application.version, indexSchema: 2 }, platform: `${os.platform()} ${os.arch()}`, node: process.version, tools, prompts, authChecked: false, quotaChecked: false };
}
