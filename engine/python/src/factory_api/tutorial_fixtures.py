"""Local training material, never a provider prompt or a production project."""

SPEC1 = "02_Requisitos_y_Consultoria/specs/SPEC-001-anadir-productos.md"
SPEC2 = "02_Requisitos_y_Consultoria/specs/SPEC-002-quitar-productos.md"

VAULT = {
    "00_STATUS_CLIENTE.md": """# Panel de Control y Estado: Lista de compras (demo del tutorial)

**Tipo:** proyecto propio
**Propuesta:** [[PROP-01-Lista-de-compras]] · **Requisitos:** [[REQ-F1-01-Lista-de-compras-Requisitos]]

## Objetivos
- **OBJ-1:** Una lista de compras sencilla para practicar el flujo de la factory.

## Fases
| Fase | Responsable | Estado | Progreso | Horas | Fecha |
| :--- | :--- | :---: | :--- | :--- | :--- |
| F1 · Lista básica | Tú | ⏳ | 0% | 0h / 4h | Sin fecha |
| F2 · Compartir | Tú | ⏳ | 0% | 0h / 3h | Sin fecha |

## Próximos pasos
- Revisar la propuesta y aprobar las specs de F1.
""",
    "01_Comercial_y_Propuestas/PROP-01-Lista-de-compras.md": """# PROP-01 · Lista de compras

**Cliente:** demo del tutorial

## Qué se propone
Una pequeña librería para gestionar una lista de compras.

## Alcance
- **F1 · Lista básica:** añadir productos con cantidad y quitarlos.
- **F2 · Compartir:** exportar la lista como texto para enviarla.

## Fuera de alcance
Usuarios, sincronización y precios.
""",
    "02_Requisitos_y_Consultoria/inputs_cliente/2026-01-01_notas-reunion.md": """# Notas de la reunión con el cliente

- Quiere una lista de compras sencilla: añadir y quitar productos con cantidad.
- Se comentó (sin decidir) si se podrían restar productos con cantidades negativas.
""",
    "wiki/contexto/lista-de-compras.md": """# Contexto: lista de compras

Los productos repetidos se suman. Ver [[PROP-01-Lista-de-compras]].
""",
    "wiki/temas/cantidades.md": """# Cantidades

Una cantidad es un número entero. Ver la duda abierta en revisar/ sobre las cantidades negativas.
""",
    "revisar/duda-cantidades-negativas.md": """---
origen: wiki/temas/cantidades.md
---
# ¿Se admiten cantidades negativas?

La reunión dice «restar productos con cantidades negativas», pero la propuesta habla solo de quitar.
Decisión propuesta: rechazar las cantidades negativas y usar «quitar».
""",
    "02_Requisitos_y_Consultoria/REQ-F1-01-Lista-de-compras-Requisitos.md": """# REQ-F1-01 · Requisitos de la lista básica

**Fase**: F1
**Propuesta**: [[PROP-01-Lista-de-compras]]

## Requisitos funcionales
- **RF-01**: Añadir un producto con su cantidad. Un nombre vacío o una cantidad no positiva se rechazan.
- **RF-02**: Quitar un producto de la lista por su nombre.
""",
    SPEC1: """# SPEC-001 · Añadir productos

**Estado**: Aprobada
**Fase**: F1 · Lista básica
**Depende de**: nada
**Requisito**: RF-01
**Origen**: Demo del tutorial

## Requisitos
### Requisitos funcionales
- **FR-001**: Añadir producto: `anadirProducto(lista, nombre, cantidad)` DEBE devolver una lista nueva con el producto.
- **FR-002**: Sumar repetidos: si el producto ya existe, DEBE sumar la cantidad.
- **FR-003**: Validar: un nombre vacío o una cantidad no entera o menor que 1 DEBE lanzar un error.

## Criterios de éxito
- **SC-001**: Tests en verde para los tres requisitos.
""",
    SPEC2: """# SPEC-002 · Quitar productos

**Estado**: Borrador
**Fase**: F1 · Lista básica
**Depende de**: SPEC-001
**Requisito**: RF-02
**Origen**: Demo del tutorial

## Requisitos
### Requisitos funcionales
- **FR-001**: Quitar producto: `quitarProducto(lista, nombre)` DEBE devolver una lista nueva sin ese producto.
- **FR-002**: Producto inexistente: quitar un producto que no está DEBE dejar la lista igual.

## Criterios de éxito
- **SC-001**: Tests en verde para los dos requisitos.
""",
    "03_Arquitectura_y_Codigo/TEC-01-Lista-de-compras.md": """# TEC-01 · Arquitectura y backlog de la lista de compras

Módulo puro en `src/lista.js`, sin dependencias. Tests con `node --test`.

## Backlog
### F1 · Lista básica
| ID | Tarea | Etiquetas | Horas | Depende de | Spec / RF | Entorno | Hecho cuando |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| T-001 | Añadir productos a la lista | feature | 2 | — | SPEC-001 / RF-01 | auto | Tests de añadir en verde |
| T-002 | Quitar productos de la lista | feature | 2 | T-001 | SPEC-002 / RF-02 | auto | Tests de quitar en verde |

### F2 · Compartir
| ID | Tarea | Etiquetas | Horas | Depende de | Spec / RF | Entorno | Hecho cuando |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| T-003 | Exportar la lista como texto | feature | 3 | T-002 | — | auto | Tests de exportar en verde |
""",
}

LIST0 = "export const crearLista = () => [];\n"
LIST1 = LIST0 + """
export function anadirProducto(lista, nombre, cantidad) {
  if (!String(nombre || '').trim()) throw new Error('Nombre vacio');
  const i = lista.findIndex(p => p.nombre === nombre);
  if (i < 0) return [...lista, { nombre, cantidad }];
  return lista.map((p, j) => j === i ? { ...p, cantidad: p.cantidad + cantidad } : p);
}
"""
LIST2 = LIST1.replace("const i =", "if (!Number.isInteger(cantidad) || cantidad < 1) throw new Error('Cantidad invalida');\n  const i =")
TEST0 = """import test from 'node:test';
import assert from 'node:assert/strict';
import { crearLista } from '../src/lista.js';
test('lista nueva vacia', () => { assert.deepEqual(crearLista(), []); });
"""
TEST1 = TEST0.replace("{ crearLista }", "{ crearLista, anadirProducto }") + """
test('anade producto', () => { assert.deepEqual(anadirProducto([], 'leche', 2), [{nombre:'leche',cantidad:2}]); });
test('suma repetidos', () => { assert.equal(anadirProducto(anadirProducto([], 'pan', 1), 'pan', 2)[0].cantidad, 3); });
test('rechaza nombre vacio', () => { assert.throws(() => anadirProducto([], ' ', 1)); });
"""
TEST2 = TEST1 + """
test('rechaza cantidades no positivas', () => { assert.throws(() => anadirProducto([], 'pan', -1)); assert.throws(() => anadirProducto([], 'pan', 0)); });
"""
