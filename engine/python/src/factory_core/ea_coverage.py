"""Cobertura de escenarios EA comprobada por el motor (hueco 3), sin llamar a ningun agente.

Solo motor Python (PowerShell queda congelado y no recibe propuestas). Casos en
engine/python/contracts/ea-coverage-cases.json.

Alcance (que EA debe cubrir esta tarea):
  1. Si la tarea cita EA-NNN, esos (los que existen en la spec).
  2. Si no, si cita FR-NNN, los EA de la spec que citan esos FR.
  3. Si no, si la spec la escribio la factory para esta tarea, todos los EA de la spec.
  4. Si no (spec de Diseno compartida por varias tareas), no hay alcance: no se comprueba.
Cada EA del alcance es "nuevo" si aparece en las lineas anadidas del diff, "existente"
si solo aparece en el arbol de HEAD (escenario ya cubierto antes) o "falta".
"""

import re

from .spec_lint import EA_LINE, FR_REF, _lines

EA_TOKEN = re.compile(r"(?<![A-Za-z0-9])(EA-\d+)(?!\d)")


def _unique(values):
    seen, result = set(), []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def spec_scenarios(spec_text: str) -> dict[str, list[str]]:
    scenarios: dict[str, list[str]] = {}
    for line in _lines(spec_text):
        match = EA_LINE.search(line)
        if match and match.group(1) not in scenarios:
            scenarios[match.group(1)] = _unique(FR_REF.findall(line))
    return scenarios


def ea_coverage(spec_text: str, task_text: str, own_spec: bool, added_text: str, tree_text: str) -> dict:
    scenarios = spec_scenarios(spec_text)
    task_eas = _unique(EA_TOKEN.findall(task_text))
    task_frs = _unique(FR_REF.findall(task_text))
    unknown: list[str] = []
    if task_eas:
        origin = "tarea-ea"
        scope = [ea for ea in task_eas if ea in scenarios]
        unknown = [ea for ea in task_eas if ea not in scenarios]
    elif task_frs:
        origin = "tarea-fr"
        scope = [ea for ea, frs in scenarios.items() if set(frs) & set(task_frs)]
    elif own_spec:
        origin = "spec-propia"
        scope = list(scenarios)
    else:
        origin = "sin-alcance"
        scope = []
    added = set(EA_TOKEN.findall(added_text))
    tree = set(EA_TOKEN.findall(tree_text))
    new = [ea for ea in scope if ea in added]
    existing = [ea for ea in scope if ea not in added and ea in tree]
    missing = [ea for ea in scope if ea not in added and ea not in tree]
    state = "sin-alcance" if not scope else "incompleta" if missing else "completa"
    return dict(estado=state, origen=origin, alcance=scope, nuevos=new,
                existentes=existing, faltan=missing, desconocidas=unknown)


def feedback(result: dict) -> str:
    return ("HALLAZGO del motor (cobertura EA): estos escenarios de tu alcance no aparecen en ningún test "
            f"(ni en el diff ni en el árbol): {', '.join(result['faltan'])}.\n"
            "Escribe un test por escenario que cite su EA-NNN en el nombre (p. ej. `EA-003 rechaza nombre vacío`), "
            "confírmalo con commit y declara los ficheros en FICHEROS.")
