import json
import re
from pathlib import Path

from factory_core.configuration import load_configuration
from factory_core.pipeline import Pipeline
from factory_core.integrity import RestoreFailure
from factory_core.provider_registry import load_router
from factory_core.providers import ProviderPaused
from factory_core.storage import exclusive_write, write_json
from .chat_runtime import describe, review_version
from .markdown import MarkdownError, linked, local_factory


class PipelineRuntimeError(ValueError):
    pass


def arguments(args: dict):
    maximum = args.get("max", 1)
    if type(maximum) is not int or not 1 <= maximum <= 5:
        raise MarkdownError(400, "El maximo de tareas debe ser un entero entre 1 y 5")
    return dict(max=maximum)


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
    for task, reason in result.get("esperaFase", {}).items():
        lines.append(f"Espera por fase: {task} ({reason}); cierra la fase anterior o márcala como tarea rápida "
                     "(prioridad: urgente / tipo: hotfix)")
    for task, reason in result.get("esperaDepende", {}).items():
        lines.append(f"Espera por dependencia: {task} ({reason})")
    if result.get("ajenas"):
        lines.append(f"{result['ajenas']} tarea(s) de otros proyectos que comparten la bóveda (no se tocan).")
    return lines


def roles(config):
    return ("spec_writer", "builder", "reviewer", *(("verifier",) if config.VerifyFindings else ()))


def providers(config, engine: Path):
    return {role + (f"-fallback-{number}" if number else ""): item
            for role in roles(config) for number, item in enumerate(describe(config, engine, role))}


def version(home: Path, engine: Path, vault: Path, args: dict, config):
    return review_version(home, engine, vault, args, roles=roles(config))


def ensure_recovered(home: Path):
    marker = local_factory(home) / "pipeline-step.pending.json"
    if marker.exists() or linked(marker):
        raise MarkdownError(409, "Etapa interrumpida sin cierre seguro; conserva pipeline-step.pending.json "
                            "y las copias de integridad para recuperacion manual antes de ejecutar")
    return marker


def execute(payload: dict):
    if payload.get("confirmed") is not True:
        raise PipelineRuntimeError("Ejecutar la factory requiere revision y confirmacion explicitas")
    home, engine, vault = (Path(payload[key]).resolve(strict=True) for key in ("home", "engine", "vault"))
    from .tutorial_demo import reject_real_execution
    reject_real_execution(home)
    directory = local_factory(home)
    cancel_file = Path(payload["cancelFile"])
    if (cancel_file.parent != directory / "console-cancel" or not re.fullmatch(r"[a-f0-9]{32}", cancel_file.name)
            or linked(cancel_file.parent) or linked(cancel_file)):
        raise PipelineRuntimeError("Canal de parada de pipeline no valido")
    if any(linked(path) for path in (home / "target", directory / "state.lock",
                                    local_factory(engine) / "global-run.lock")):
        raise PipelineRuntimeError("Target y bloqueos del pipeline no pueden ser enlaces")
    args = arguments(payload["args"])
    config = load_configuration(home / "factory.psd1")
    if version(home, engine, vault, args, config) != payload["reviewedVersion"]:
        raise PipelineRuntimeError("La configuracion cambio desde la revision")
    def cancelled():
        if linked(cancel_file.parent) or linked(cancel_file):
            raise PipelineRuntimeError("Canal de parada modificado; requiere revision")
        return cancel_file.exists()

    def router(role):
        if version(home, engine, vault, args, config) != payload["reviewedVersion"]:
            raise ProviderPaused("configuracion", "Configuracion o prompts cambiaron; revisa antes de reanudar")
        return load_router(config, role, engine / "providers.json", enabled=True)

    pipeline = Pipeline(engine, home, vault, config, payload["version"], target=home / "target",
                        router_factory=router, cancelled=cancelled, allow_publish=False)
    with pipeline.operation():
        checkpoint = ensure_recovered(home)
        if version(home, engine, vault, args, config) != payload["reviewedVersion"]:
            raise PipelineRuntimeError("La configuracion cambio mientras esperaba el motor")
        if pipeline.state_file.exists() and pipeline.state_file.stat().st_size > 4_000_000:
            raise PipelineRuntimeError("Estado demasiado grande; requiere revision")
        for _ in range(args["max"]):
            pipeline._check_cancelled()
            state = pipeline.status()
            resumed = not state.get("none")
            if not state.get("none") and state["status"] != "en curso":
                pipeline.resume()
            if state.get("none"):
                selected = pipeline.next()
                if selected["empty"]:
                    print("\n".join(empty_queue_lines(selected)), flush=True)
                    return
                print(f"== {selected['id']} (riesgo declarado: {selected['risk']})", flush=True)
            if resumed:
                print(f"== Reanudando {state['id']} en la etapa '{state['nextStage']}' "
                      f"(estado: {state['status']})", flush=True)
            while True:
                state = pipeline.status()
                record = dict(task=state["id"], stage=state["nextStage"], recoveryRequired=True)
                exclusive_write(checkpoint, json.dumps(record).encode("utf-8"))
                try:
                    result = pipeline.step()
                except RestoreFailure as error:
                    write_json(checkpoint, record | dict(detail=str(error)), backup=True)
                    raise
                checkpoint.unlink()
                print(state["nextStage"] + " " + json.dumps(result, ensure_ascii=False), flush=True)
                if result.get("paused"):
                    print(f"PAUSADA en '{state['nextStage']}' por {result['reason']} ({result['status']})", flush=True)
                    raise PipelineRuntimeError("Ejecucion pausada: " + result["reason"])
                if result.get("blocked") and pipeline.status().get("none"):
                    print("BLOQUEADA: requiere revision de hallazgos", flush=True)
                    raise PipelineRuntimeError("Tarea bloqueada; revisa hallazgos antes de continuar")
                if result.get("done"):
                    print(f"cerrada: riesgo={result['risk']} → {result['result']}", flush=True)
                    break
