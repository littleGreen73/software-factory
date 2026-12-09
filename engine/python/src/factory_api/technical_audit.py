import math
import os
import re
import subprocess
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from factory_core.repository import Repository, RepositoryError
from .declared_status import number, parse_date
from .markdown import MarkdownError
from .records import ProjectSource, norm_phase, tec_records


@contextmanager
def read_repository(target: Path):
    try:
        yield Repository(target, timeout=8, output_limit=4_000_000)
    except (RepositoryError, OSError, subprocess.TimeoutExpired):
        raise MarkdownError(503, "No se pudo auditar Git; conserva target y revisa su disponibilidad") from None


# The audit runs several git processes. Like status-lib.js, reuse the result while the .git metadata
# (HEAD, index, refs, reflog) is unchanged; the age cap covers unindexed working-tree edits.
GIT_SNAPSHOT_MAX_AGE = 30.0
_snapshots: dict = {}
_snapshots_lock = threading.Lock()


def clear_git_snapshots():
    with _snapshots_lock:
        _snapshots.clear()


def _git_dir(target: Path) -> Path | None:
    path = target / ".git"
    try:
        if path.is_dir():
            return path
        match = re.search(r"(?m)^gitdir:\s*(.+)$", path.read_text(encoding="utf-8"))
        return (target / match[1].strip()).resolve() if match else None
    except OSError:
        return None


def git_signature(target: Path) -> str | None:
    directory = _git_dir(target)
    if directory is None:
        return None

    def stat(path):
        try:
            info = os.stat(path)
            return f"{info.st_mtime_ns}:{info.st_size}"
        except OSError:
            return "-"
    refs = []
    for root, _, files in os.walk(directory / "refs" / "heads"):
        refs += [f"{os.path.join(root, name)}={stat(os.path.join(root, name))}" for name in sorted(files)]
    names = ("HEAD", "index", "packed-refs", os.path.join("logs", "HEAD"), "ORIG_HEAD", "MERGE_HEAD")
    return "|".join([str(directory), *(stat(directory / name) for name in names), *sorted(refs)])


def git_snapshot(target: Path, base_branch: str = "main") -> dict:
    key, signature = (str(target), base_branch), git_signature(target)
    with _snapshots_lock:
        previous = _snapshots.get(key)
    if (signature and previous and previous[0] == signature
            and time.monotonic() - previous[1] < GIT_SNAPSHOT_MAX_AGE):
        return dict(previous[2])
    snapshot = _git_snapshot(target, base_branch)
    current = git_signature(target)
    if current:
        with _snapshots_lock:
            _snapshots[key] = (current, time.monotonic(), snapshot)
    return dict(snapshot)


def _git_snapshot(target: Path, base_branch: str) -> dict:
    with read_repository(target) as repo:
        branches = repo.git("for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines()
        base = base_branch
        if base not in branches:
            if base == "main" and "master" in branches:
                base = "master"
            else:
                raise MarkdownError(409, "Falta la rama base configurada para auditar el repositorio")
        return dict(log=repo.git("log", "--all", "--format=%h|%cI|%s", "-n", "1000").strip(),
                    ramas=repo.git("branch", "--list", "factory/*", "--no-merged", base).strip(),
                    status=repo.git("--no-optional-locks", "status", "--porcelain").strip())


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def technical_audit(source: ProjectSource, snapshot: dict) -> dict:
    queue = {kind: [task["id"] for task in source.tasks if task["k"] == kind]
             for kind in ("pending", "done", "blocked")}
    done = set(queue["done"])
    commit_ids, latest, total = {}, None, 0
    for line in snapshot["log"].splitlines():
        fields = line.split("|")
        if len(fields) < 3:
            raise MarkdownError(503, "Registro Git no valido para la auditoria")
        commit = dict(hash=fields[0], fecha=fields[1], asunto="|".join(fields[2:]))
        total += 1
        if latest is None:
            latest = commit
        for identifier in re.findall(r"\bT-[0-9]+\b", commit["asunto"], re.ASCII):
            commit_ids.setdefault(identifier, commit)
    branches = [re.sub(r"^[*+\s]+", "", line) for line in snapshot["ramas"].splitlines()]
    branches = [line for line in branches if line]
    clean = snapshot["status"] == ""
    tec = [task for task in tec_records(source.documents) if task["id"] not in source.excluded_task_ids]
    phases = {}
    for task in tec:
        code = norm_phase(task["fase"]) or "F?"
        phase = phases.setdefault(code, dict(codigo=code, nombre=task["fase"], total=0, hechas=0,
                                             horasHechas=0, horasTotal=0))
        hours = number(task["horas"])
        phase["total"] += 1
        phase["horasTotal"] += hours
        if task["id"] in done:
            phase["hechas"] += 1
            phase["horasHechas"] += hours
    origin = "TEC" if tec else "cola"
    if not tec and sum(len(items) for items in queue.values()):
        phases["COLA"] = dict(codigo="COLA", nombre="Cola de la factory",
                              total=sum(len(items) for items in queue.values()), hechas=len(queue["done"]),
                              horasHechas=0, horasTotal=0)
    overall = dict(total=0, hechas=0, horasHechas=0, horasTotal=0)
    for phase in phases.values():
        phase["pct"] = math.floor(phase["hechas"] / phase["total"] * 100 + 0.5) if phase["total"] else 0
        for key in overall:
            overall[key] += phase[key]
    overall["pct"] = math.floor(overall["hechas"] / overall["total"] * 100 + 0.5) if overall["total"] else 0
    issues = [f"{identifier} está en «done» pero ningún commit la cita"
              for identifier in queue["done"] if total and identifier not in commit_ids]
    issues.extend(f"{identifier} aparece en un commit pero no está en la cola de tareas"
                  for identifier in commit_ids if not any(identifier in items for items in queue.values()))
    if branches:
        issues.append(f"{len(branches)} rama(s) factory/* sin fusionar (a la espera de tu revisión): "
                      + ", ".join(branches))
    if not clean:
        issues.append("El repo de trabajo (target/) tiene cambios sin commitear")
    activity = []
    if latest:
        try:
            activity.append(datetime.fromisoformat(latest["fecha"]).astimezone(timezone.utc))
        except ValueError:
            raise MarkdownError(503, "Fecha Git no valida para la auditoria") from None
    for task in source.tasks:
        value = source.task_times.get(f"{task['k']}/{task['archivo']}")
        if task["k"] == "done" and value is not None:
            try:
                activity.append(datetime.fromtimestamp(math.floor(value + 0.5) / 1000, timezone.utc))
            except (ValueError, OverflowError, OSError):
                raise MarkdownError(503, "Fecha de cierre no valida para la auditoria") from None
    return dict(origen=origin, fases=list(phases.values()), **{"global": overall},
                cola=dict(pendientes=len(queue["pending"]), hechas=len(queue["done"]),
                          bloqueadas=len(queue["blocked"])), commits=dict(total=total, ultimo=latest, ids=commit_ids),
                ramasSinFusionar=branches, limpio=clean, incoherencias=issues, unmatchedTec=[],
                ultimaActividad=_iso(max(activity)) if activity else None)


def compare(status: dict, audit: dict, today: datetime | None = None) -> dict:
    today = (today or datetime.now(timezone.utc)).astimezone(timezone.utc).date()
    by_code = {phase["codigo"]: phase for phase in audit["fases"]}
    phases = []
    for phase in status["fases"]:
        actual = by_code.get(phase["codigo"]) if phase["codigo"] else None
        deviation = actual["pct"] - phase["pct"] if actual and phase["pct"] is not None else None
        level = ("na" if deviation is None else "bad" if abs(deviation) >= 25
                 else "warn" if abs(deviation) >= 10 else "ok")
        deadline = parse_date(phase["deadline"])
        phases.append(dict(phase, tecnico={key: actual[key] for key in
                                          ("pct", "hechas", "total", "horasHechas", "horasTotal")}
                           if actual else None, desvio=deviation, nivel=level,
                           vencida=deadline is not None and deadline.date() < today and phase["estado"] != "done"))
    missing = [phase["codigo"] for phase in audit["fases"]
               if not any(item["codigo"] == phase["codigo"] for item in status["fases"])] if audit["origen"] == "TEC" else []
    updated = parse_date(status["ultimaActualizacion"])
    activity = datetime.fromisoformat(audit["ultimaActividad"]) if audit["ultimaActividad"] else None
    stale = bool(updated and activity and updated.date() < activity.date())
    if status["plantilla"]:
        light = dict(nivel="warn", texto="STATUS sin rellenar")
    elif any(phase["nivel"] == "bad" for phase in phases):
        light = dict(nivel="bad", texto="Desvío grande")
    elif any(phase["nivel"] == "warn" or phase["vencida"] for phase in phases):
        light = dict(nivel="warn", texto="Deadline vencido" if any(phase["vencida"] for phase in phases) else "Desvío")
    elif stale:
        light = dict(nivel="warn", texto="STATUS desactualizado")
    else:
        light = dict(nivel="ok", texto="Sin desvíos")
    return dict(fases=phases, sinFila=missing, desactualizado=stale, semaforo=light)
