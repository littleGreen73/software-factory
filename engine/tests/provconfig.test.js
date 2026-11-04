import test from 'node:test';
import assert from 'node:assert/strict';
import { configHTML } from '../dashboard/provconfig.js';

test('provider configuration warns about Gemini unpaid-tier data use', () => {
  const html = configHTML({
    propios: [],
    adaptadores: ['gemini-api'],
    porRol: {},
    proveedor: 'claude',
    respaldo: [],
    limites: null,
  });

  assert.match(html, /Antes de usar Gemini API/);
  assert.match(html, /no envíes información sensible, confidencial ni personal/);
  assert.match(html, /https:\/\/ai\.google\.dev\/gemini-api\/terms/);
  assert.match(html, /no puede detectar tu modalidad de facturación o región/);
});

test('assistant assignment is shown only when the backend supports it', () => {
  const config = {
    propios: [], adaptadores: ['claude'], porRol: { assistant: 'claude' },
    proveedor: 'claude', respaldo: [], limites: null,
  };
  assert.doesNotMatch(configHTML(config), /data-pc-rol="assistant"/);
  const html = configHTML({ ...config, rolesAsignables: ['builder', 'assistant'] });
  assert.match(html, /Chat \/ asistente/);
  assert.match(html, /data-pc-rol="assistant"/);
});

test('vault prompt assignment requires backend capability without changing Node roles', () => {
  const config = {
    propios: [], adaptadores: ['claude'], porRol: { vault_prompt: 'claude' },
    proveedor: 'claude', respaldo: [], limites: null,
  };
  assert.doesNotMatch(configHTML(config), /data-pc-rol="vault_prompt"/);
  const html = configHTML({ ...config, rolesAsignables: ['builder', 'assistant', 'vault_prompt'] });
  assert.match(html, /Prompts de la bóveda/);
  assert.match(html, /data-pc-rol="vault_prompt"/);
  assert.match(html, /data-pc-rol="vault_prompt"><option value="">[^<]+<\/option><option value="claude" selected>/);
});
