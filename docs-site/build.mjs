// Prepara la fuente de la web de documentación (GitHub Pages) sin duplicar las guías:
// copia docs-site/ (portada, diseño, configuración), las guías de la raíz con su front matter,
// la licencia y el prototipo estático del panel. Jekyll construye después el HTML.
// Uso: node docs-site/build.mjs [carpeta-destino]   (por defecto _site-src/)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

// Guías publicadas. Una guía nueva solo aparece en la web si se añade aquí.
export const GUIDES = [
  'README.md',
  'GUIA_DE_USO.md',
  'GUIA_CONFIGURACION.md',
  'GUIA_DISTRIBUCION.md',
  'PENDIENTES.md',
  'PLAN_MVP_HODIE_Y_PROVEEDORES.md',
];

const PROTOTYPE = ['engine/dashboard/prototipo/index.html', 'engine/dashboard/prototipo/apple.html'];
// Módulos y estilos del panel que usa el prototipo (se sirven desde la raíz en el panel local).
const PANEL_ASSETS = ['factory.css', 'assembly.js', 'stages.js', 'ui.js'];

export function titleOf(markdown, fallback) {
  const line = markdown.split(/\r?\n/).find(l => /^#\s+\S/.test(l));
  return line ? line.replace(/^#\s+/, '').trim() : fallback;
}

// Front matter + contenido protegido de Liquid: lo que parezca {{ }} o {% %} en una guía se publica tal cual.
export function wrapGuide(markdown, sourcePath) {
  const body = markdown.replace(/^﻿/, '').replace(/\r\n/g, '\n');
  if (body.includes('{% endraw %}')) throw new Error(`${sourcePath}: contiene {% endraw %} y no se puede proteger`);
  const title = titleOf(body, path.basename(sourcePath, '.md'));
  // La licencia se publica como LICENSE.txt para que el navegador la muestre en vez de descargarla.
  const content = body.replace(/\]\(LICENSE\)/g, '](LICENSE.txt)');
  return [
    '---',
    `title: ${JSON.stringify(title)}`,
    `source_path: ${JSON.stringify(sourcePath)}`,
    '---',
    '{% raw %}',
    content.trimEnd(),
    '{% endraw %}',
    '',
  ].join('\n');
}

function copyDir(from, to) {
  fs.mkdirSync(to, { recursive: true });
  for (const entry of fs.readdirSync(from, { withFileTypes: true })) {
    const a = path.join(from, entry.name), b = path.join(to, entry.name);
    if (entry.isDirectory()) copyDir(a, b);
    else if (entry.name !== 'build.mjs' && !entry.name.endsWith('.test.js')) fs.copyFileSync(a, b);
  }
}

export function build(out = path.join(ROOT, '_site-src'), root = ROOT) {
  out = path.resolve(out);
  if (out === path.resolve(root)) throw new Error('El destino no puede ser la raíz del repositorio');
  fs.rmSync(out, { recursive: true, force: true });
  copyDir(path.join(root, 'docs-site'), out);
  for (const guide of GUIDES) {
    fs.writeFileSync(path.join(out, guide), wrapGuide(fs.readFileSync(path.join(root, guide), 'utf8'), guide));
  }
  fs.copyFileSync(path.join(root, 'LICENSE'), path.join(out, 'LICENSE.txt'));
  const proto = path.join(out, 'prototipo');
  fs.mkdirSync(proto, { recursive: true });
  for (const asset of PANEL_ASSETS) fs.copyFileSync(path.join(root, 'engine/dashboard', asset), path.join(proto, asset));
  for (const file of PROTOTYPE) {
    // En Pages el sitio vive bajo /software-factory/: las rutas absolutas del panel pasan a relativas.
    let html = fs.readFileSync(path.join(root, file), 'utf8');
    for (const asset of PANEL_ASSETS) html = html.replaceAll(`"/${asset}"`, `"./${asset}"`).replaceAll(`'/${asset}'`, `'./${asset}'`);
    fs.writeFileSync(path.join(proto, path.basename(file)), html);
  }
  return out;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const out = build(process.argv[2] ? path.resolve(process.argv[2]) : undefined);
  console.log(`Fuente de la web lista en ${path.relative(process.cwd(), out) || '.'}`);
}
