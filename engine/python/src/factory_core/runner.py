"""Bucle de la cola sin n8n (port de run.ps1).

Procesa tareas hasta ``max_tasks``. Si hay una tarea a medias la reanuda donde se quedo.
Codigos de salida: 0 = termino (cola vacia, cerrada o bloqueada); 2 = tarea PAUSADA o INTERRUMPIDA
(cuota, sesion caducada o tiempo maximo): vuelve a lanzarlo cuando este resuelto.
"""
import json
from typing import Callable

from .pipeline import Pipeline


def empty_queue_lines(result: dict) -> list[str]:
    lines = ["Cola vacía."]
    if result.get("waiting"):
        lines.append("Esperando que se apruebe su spec en Diseño: " + ", ".join(result["waiting"]))
    if result.get("sinProyecto"):
        lines.append("Bóveda compartida: estas tareas no dicen de qué proyecto son y no se ejecutan en ninguno; "
                     "añade «proyecto: <nombre>».")
    if result.get("manuales"):
        lines.append("Tareas manuales o de otro entorno (Mac…), las hace una persona y la factory no las toca: "
                     + ", ".join(result["manuales"]))
    if result.get("enEspera"):
        lines.append("En espera (no se ejecutan hasta que se reanuden): " + ", ".join(result["enEspera"]))
    for task, reason in (result.get("esperaFase") or {}).items():
        lines.append(f"Espera por fase: {task} ({reason}); cierra la fase anterior o márcala como tarea rápida "
                     "(prioridad: urgente / tipo: hotfix)")
    for task, reason in (result.get("esperaDepende") or {}).items():
        lines.append(f"Espera por dependencia: {task} ({reason})")
    if result.get("ajenas"):
        lines.append(f"{result['ajenas']} tarea(s) de otros proyectos que comparten la bóveda (no se tocan).")
    return lines


def run_queue(pipeline: Pipeline, max_tasks: int = 1, emit: Callable[[str], None] = print) -> int:
    with pipeline.operation():
        for _ in range(max_tasks):
            state = pipeline.status()
            if state.get("none"):
                selected = pipeline.next()
                if selected["empty"]:
                    for line in empty_queue_lines(selected):
                        emit(line)
                    break
                emit(f"== {selected['id']} (riesgo declarado: {selected['risk']})"
                     + (" · spec aprobada de Diseño, sin spec_writer" if selected.get("spec") else ""))
            else:
                emit(f"== Reanudando {state['id']} en la etapa '{state['nextStage']}' (estado: {state['status']})")
                if state["status"] != "en curso":
                    # Relaunching the runner is the person's explicit request to resume.
                    pipeline.resume()
            while True:
                stage = pipeline.status()["nextStage"]
                result = pipeline.step()
                if result.get("paused"):
                    emit(f"PAUSADA en '{stage}' por {result['reason']} ({result['status']}). "
                         "Resuelve el motivo y vuelve a ejecutar el runner para reanudar.")
                    return 2
                emit(f"{stage:<7} {json.dumps(result, ensure_ascii=False, separators=(',', ':'))}")
                if stage == "finish":
                    emit(f"cerrada: riesgo={result['risk']} → {result['result']}")
                    break
                if stage == "block":
                    emit("BLOQUEADA → ver vault/revisar/ y vault/.../tasks/blocked/")
                    break
    return 0
