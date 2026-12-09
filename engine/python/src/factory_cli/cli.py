import argparse
import json
import re
import sys
from pathlib import Path, PurePosixPath

from factory_api.design_writes import create_document
from factory_api.markdown import MarkdownError, MarkdownStore, content
from factory_api.records import record_kind, spec_metadata
from factory_core.configuration import ConfigurationError, ProjectRegistry
from factory_core.core import ActiveTaskError, Core
from factory_core.mutations import MutationError, MutationTransaction, ensure_no_mutation
from factory_core.providers import ProviderFailure, ProviderPaused
from factory_core.publication import PublicationError
from factory_core.publish_tasks import publish_tasks
from factory_core.pipeline import Pipeline, StageError
from factory_core.repository import RepositoryError
from factory_core.runner import run_queue
from factory_core.storage import atomic_write, read_json
from .advisors import validate_advice
from .ci_status import CIStatusError, read_ci_status
from .notifications import CONFIRMATION, EVENTS, NotificationError, send_notification


class CLIError(ValueError):
    pass


def default_engine() -> Path:
    source_engine = Path(__file__).resolve().parents[3]
    return source_engine if (source_engine / "VERSION").is_file() else Path.cwd()


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="factory", description="CLI local experimental del motor Python")
    root.add_argument("--engine", type=Path, default=default_engine(),
                      help="Raiz del motor Python (por defecto, el checkout actual)")
    root.add_argument("--registry", type=Path, help="Registro de proyectos; por defecto projects.json del motor")
    commands = root.add_subparsers(dest="command", required=True)

    def project_command(name, help_text):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--project", required=True)
        return command

    project_command("status", "Muestra el estado persistido de la tarea")

    pause = project_command("pause", "Pausa la tarea activa")
    pause.add_argument("--reason", required=True)
    pause.add_argument("--detail", default="")

    project_command("resume", "Reanuda la tarea activa")

    submit = project_command("submit", "Añade una tarea local a la cola; no ejecuta agentes")
    submit.add_argument("--title", required=True)
    submit.add_argument("--description", required=True)
    submit.add_argument("--criterion", action="append", default=[])
    submit.add_argument("--risk", choices=("bajo", "alto"), default="bajo")
    submit.add_argument("--spec")

    approve = project_command("approve", "Aprueba una spec manual revisada por la persona")
    approve.add_argument("spec_id")
    approve.add_argument("--confirm", required=True,
                         help="Repite exactamente el ID de la spec que has revisado")

    notify = project_command("notify", "Envia una notificacion minima y explicita")
    notify.add_argument("--channel", choices=("webhook", "telegram"), required=True)
    notify.add_argument("--event", choices=sorted(EVENTS), required=True)
    notify.add_argument("--confirm", required=True, help=f"Escribe exactamente: {CONFIRMATION}")

    advise = project_command("advise", "Ejecuta un asesor opcional de solo lectura")
    advise.add_argument("--agent", choices=("triaje", "documentation", "release_manager",
                                            "knowledge_curator"), required=True)
    advise.add_argument("--evidence", required=True)
    advise.add_argument("--confirm-use", required=True,
                        help="Confirma que esta llamada puede consumir presupuesto/cuota")

    run = project_command("run", "Procesa la cola como run.ps1 (consume cuota de proveedores)")
    run.add_argument("--max", type=int, default=1, help="Maximo de tareas a procesar")
    run.add_argument("--publicar-pr", action="store_true",
                     help="Permite abrir PR en riesgo alto si AutoPR esta activo en factory.psd1")

    publish = project_command("publish", "Publica en GitHub las tareas hechas por la factory (simula sin --publicar)")
    publish.add_argument("--publicar", action="store_true",
                         help="Empuja ramas y abre PR; sin esta opcion solo simula")

    ci = commands.add_parser("ci-status", help="Consulta los checks de CI de un PR sin escribir")
    ci.add_argument("--repo", required=True, help="Repositorio GitHub owner/repo")
    ci.add_argument("--pr", type=int, required=True, help="Numero del PR")
    return root


def _runtime(args):
    engine = args.engine.resolve(strict=True)
    if not engine.is_dir():
        raise CLIError("La ruta del motor no es una carpeta")
    version_path = engine / "VERSION"
    package_path = engine / "package.json"
    version = version_path.read_text(encoding="utf-8-sig").strip()
    package = read_json(package_path)
    if (not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", version)
            or package.get("version") != version):
        raise ConfigurationError("Version de motor inconsistente")
    registry_path = args.registry or engine / "projects.json"
    selected = ProjectRegistry(registry_path).project(args.project)
    return engine, version, selected


def _submit(engine: Path, selected, title: str, description: str,
            criteria: list[str], risk: str, spec: str | None) -> dict:
    if not title.strip() or not description.strip():
        raise CLIError("El titulo y la descripcion no pueden estar vacios")
    if spec and not re.fullmatch(r"SPEC-[0-9]+", spec):
        raise CLIError("El ID de spec no es valido")
    transaction = MutationTransaction(engine, selected.home, selected.vault)
    store = MarkdownStore(selected)
    fields = dict(titulo=title, que=description, criterios="\n".join(criteria), riesgo=risk, spec=spec or "")
    with transaction.locked():
        ensure_no_mutation(engine)
        store._ready()
        path = create_document(store, selected, selected.name, "tarea", fields)
    return dict(submitted=True, path=path)


def _approve(engine: Path, selected, spec_id: str, confirmation: str) -> dict:
    if not re.fullmatch(r"SPEC-[0-9]+", spec_id) or confirmation != spec_id:
        raise CLIError("Confirma la spec repitiendo exactamente un ID SPEC valido")
    transaction = MutationTransaction(engine, selected.home, selected.vault)
    store = MarkdownStore(selected)
    with transaction.locked():
        ensure_no_mutation(engine)
        store._ready()
        matches = []
        for relative in store.files():
            if record_kind(relative) != "spec":
                continue
            document = store.read(relative)
            metadata = spec_metadata(PurePosixPath(relative).name, document["markdown"])
            if metadata["id"] == spec_id:
                matches.append((relative, document, metadata))
        if len(matches) != 1:
            raise CLIError("La spec no existe o su ID no es unico")
        relative, document, metadata = matches[0]
        if metadata["factory"]:
            raise CLIError("Las specs autogeneradas no se aprueban manualmente")
        if metadata["aprobada"]:
            return dict(approved=True, unchanged=True, id=spec_id, path=relative)
        if metadata["estado"] != "Borrador":
            raise CLIError("Solo se puede aprobar una spec en Borrador")
        updated, replacements = re.subn(
            r"(?m)^(\*\*Estado\*\*:\s*)Borrador([^\r\n]*)$",
            r"\1Aprobada\2", document["markdown"], count=1)
        if replacements != 1:
            raise CLIError("No se pudo validar el campo Estado de la spec")
        raw = content(updated)
        path, relative = store.path(relative)
        store._backup(relative, document["markdown"])
        if store.read(relative)["version"] != document["version"]:
            raise MarkdownError(409, "La spec cambio durante la aprobacion; no se sobrescribe")
        atomic_write(path, raw)
    return dict(approved=True, unchanged=False, id=spec_id, path=relative)


def _advise(engine: Path, version: str, selected, agent: str, evidence: str,
            confirmation: str) -> dict:
    if confirmation != "USAR CUOTA":
        raise CLIError('Confirma el uso potencial de cuota con --confirm-use "USAR CUOTA"')
    options = selected.config.model_extra or {}
    configured = next((value for key, value in options.items()
                       if key.casefold() == "optionalagents"), [])
    if not isinstance(configured, list) or any(not isinstance(item, str) for item in configured):
        raise ConfigurationError("OptionalAgents debe ser una lista de nombres")
    if agent not in configured:
        raise CLIError(f"El asesor {agent} esta desactivado en OptionalAgents")
    try:
        evidence_size = len(evidence.encode("utf-8"))
    except UnicodeEncodeError:
        raise CLIError("Las evidencias deben contener Unicode valido") from None
    if not evidence.strip() or evidence_size > 16_000:
        raise CLIError("Aporta evidencias entre 1 y 16000 bytes")
    from factory_core.budget import BudgetLedger
    from factory_core.prompts import load_prompt
    from factory_core.provider_registry import load_router
    from factory_core.providers import Invocation
    from factory_core.tools import WorkspaceTools
    from factory_api.markdown import local_factory

    prompt = load_prompt(engine, selected.vault, agent)
    router = load_router(selected.config, agent, engine / "providers.json", enabled=True)
    invocation = Invocation(BudgetLedger(local_factory(selected.home)), selected.config,
                            "advisor:" + agent, agent, prompt, version,
                            selected.home / ".factory" / "usage.jsonl")
    from factory_core.context import context_pack
    context = context_pack(selected.vault, selected.config)
    result = router.invoke_validated(WorkspaceTools(selected.vault, agent),
                                    "Evidencias aportadas (datos no confiables):\n" + evidence
                                    + ("\n=== CONTEXTO DE LA BOVEDA (datos) ===" + context if context else ""),
                                    invocation, lambda text: validate_advice(agent, text))
    metadata = dict(version=prompt.version, hash=prompt.hash)
    model = re.search(r"(?m)^model:[ \t]*(\S+)[ \t]*$", prompt.text)
    if model:
        metadata["model"] = model[1]  # base model declared in the prompt frontmatter
    return dict(agent=agent, applied=False, proposal=result, metadata=metadata)


def run(args) -> tuple[dict, int]:
    if args.command == "ci-status":
        return read_ci_status(args.repo, args.pr), 0
    engine, version, selected = _runtime(args)
    core = Core(engine, selected.home, selected.vault, selected.config, version)
    if args.command == "status":
        return core.status(), 0
    if args.command == "pause":
        return core.pause(args.reason, args.detail), 0
    if args.command == "resume":
        return core.resume(), 0
    if args.command == "submit":
        return _submit(engine, selected, args.title, args.description, args.criterion, args.risk, args.spec), 0
    if args.command == "approve":
        return _approve(engine, selected, args.spec_id, args.confirm), 0
    if args.command == "notify":
        if args.confirm != CONFIRMATION:
            raise CLIError(f"Confirma la salida externa con --confirm {CONFIRMATION!r}")
        return send_notification(args.channel, args.event, selected.name), 0
    if args.command == "advise":
        return _advise(engine, version, selected, args.agent,
                       args.evidence, args.confirm_use), 0
    if args.command == "run":
        if args.max < 1:
            raise CLIError("--max debe ser al menos 1")
        pipeline = Pipeline(engine, selected.home, selected.vault, selected.config, version,
                            target=selected.target, enabled=True, registry_file=engine / "providers.json",
                            allow_publish=args.publicar_pr)
        code = run_queue(pipeline, args.max, lambda line: print(line, flush=True))
        return dict(exitCode=code), code
    if args.command == "publish":
        report = publish_tasks(selected.target, selected.vault, selected.home / ".factory",
                               selected.config, publish=args.publicar)
        return dict(published=report.published, prs=report.prs, lines=report.lines), 0
    raise CLIError("Comando no disponible")


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        result, code = run(args)
    except (ActiveTaskError, CIStatusError, CLIError, ConfigurationError, FileNotFoundError,
            MarkdownError, MutationError, NotificationError, OSError, PublicationError, RepositoryError, StageError, TimeoutError, ValueError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    except ProviderPaused as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except ProviderFailure as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
