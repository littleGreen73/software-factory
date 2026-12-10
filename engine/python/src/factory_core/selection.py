import re
from pathlib import Path

from .models import Configuration, NextEmpty, NextSelected, Spec, State, Task

TASKS = "03_Arquitectura_y_Codigo/tasks/"
SPECS = "02_Requisitos_y_Consultoria/specs/"


def match(pattern: str, text: str) -> str | None:
    # PowerShell -match is case-insensitive, even with inline (?m).
    result = re.search(pattern, text, re.MULTILINE | re.IGNORECASE)
    return result[1] if result else None


def parse_task(path: str, text: str) -> Task:
    phase = match(r"^origen:.*?\bF(\d+)", text)
    depends = match(r"Depende de:\s*([^\r\n]*)", text) or ""
    environment = match(r"^entorno:\s*(.+?)\s*$", text) or ""
    return Task(
        path=path,
        id=match(r"^id:\s*(\S+)", text) or Path(path).stem,
        phase=int(phase) if phase is not None else None,
        urgent=bool(match(r'^prioridad:\s*"?(urgente)\b', text)
                    or match(r'^tipo:\s*"?(hotfix)\b', text)),
        waiting=bool(match(r"^en_espera:\s*(true|si|sí)\b", text)),
        manual=bool(re.search(r"🍎|\bmac\b|\bios\b|manual", environment, re.IGNORECASE)),
        owner=match(r'^proyecto:\s*"?([A-Za-z0-9_-]+)', text) or "",
        dependencies=list(dict.fromkeys(re.findall(r"T-\d+", depends))),
        risk="alto" if match(r"^riesgo:\s*(alto)", text) else "bajo",
        spec=match(r"^spec:\s*(SPEC-\d+)", text),
    )


def select_next(documents: dict[str, str], config: Configuration, version: str,
                vault: str) -> tuple[NextEmpty | NextSelected, State | None]:
    normalized = {path.replace("\\", "/"): text for path, text in documents.items()}
    tasks = [
        parse_task(path, text) for path, text in normalized.items()
        if path.startswith(TASKS)
        and len(path[len(TASKS):].split("/")) == 2
        and path.lower().endswith(".md") and not Path(path).name.startswith("_")
        and path[len(TASKS):].split("/")[0] in ("pending", "blocked", "waiting")
    ]
    open_phases = [task.phase for task in tasks if task.phase is not None]
    resolved = set()
    for path in normalized:
        if (path.startswith((TASKS + "done/", TASKS + "discarded/"))
                and path.lower().endswith(".md")):
            found = re.match(r"T-\d+", Path(path).name, re.IGNORECASE)
            if found:
                resolved.add(found[0].casefold())
    empty = NextEmpty()
    pending = [task for task in tasks if task.path.startswith(TASKS + "pending/")]
    for task in sorted(pending, key=lambda task: (not task.urgent, Path(task.path).name.casefold())):
        if task.waiting:
            empty.enEspera.append(task.id)
            continue
        if task.manual:
            empty.manuales.append(task.id)
            continue
        if task.owner and config.ProjectName and task.owner.casefold() != config.ProjectName.casefold():
            empty.ajenas += 1
            continue
        if not task.owner and config.SharedVault:
            empty.sinProyecto.append(task.id)
            continue
        if not task.urgent:
            earlier = [phase for phase in open_phases if task.phase is not None and phase < task.phase]
            if earlier:
                empty.esperaFase[task.id] = f"fase F{min(earlier)} sin terminar"
                continue
            depends = [dep for dep in task.dependencies
                       if dep.casefold() != task.id.casefold() and dep.casefold() not in resolved]
            if depends:
                empty.esperaDepende[task.id] = "depende de " + ", ".join(depends)
                continue
        spec = None
        if task.spec:
            candidates = sorted(
                (path for path in normalized
                 if path.startswith(SPECS) and "/" not in path[len(SPECS):]
                 and Path(path).name.casefold().startswith(task.spec.casefold() + "-")
                 and path.lower().endswith(".md")), key=str.casefold
            )
            if candidates:
                spec = Spec(path=candidates[0], approved=bool(
                    match(r"^\*\*Estado\*\*:\s*(Aprobada|Implementada)", normalized[candidates[0]])
                ))
            if spec is None or not spec.approved:
                empty.waiting.append(task.id)
                continue
        state = State(
            task=str(Path(vault).joinpath(*task.path.split("/"))), id=task.id,
            declaredRisk=task.risk, nextStage="build" if spec else "spec",
            engineVersion=version, spec=spec.path if spec else None,
            specSource="diseño" if spec else None,
        )
        return NextSelected(id=task.id, risk=task.risk, spec=state.spec), state
    return empty, None
