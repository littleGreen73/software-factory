import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from contextlib import ExitStack
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from factory_core.configuration import NAME, load_configuration, parse_psd1
from factory_core.directory_links import directory_link
from factory_core.models import CoreModel
from factory_core.mutations import MARKER, ensure_no_mutation
from factory_core.providers import stop_process
from factory_core.storage import atomic_write, exclusive_write, file_lock, read_json, write_json
from .markdown import linked, local_factory, MarkdownError
from .project_settings import replace_settings

router = APIRouter()
logger = logging.getLogger(__name__)
URL = re.compile(r"(?:https?://[^\s]+|ssh://[^\s]+|git://[^\s]+|git@[A-Za-z0-9._-]+:[^\s]+)")
BRANCH = re.compile(r"[A-Za-z0-9._/-]{1,60}")
ALLOWED = {"name", "repo", "repoMode", "vault", "testCmd", "baseBranch", "runTests", "sharedVault"}


class ProjectCreationError(ValueError):
    pass


class CreationEdit(CoreModel):
    owner: str
    path: str = Field(min_length=1, max_length=500)
    before: str | None
    after: str


class CreationJournal(CoreModel):
    transaction: str = Field(pattern=r"^[a-f0-9]{32}$")
    key: str = Field(pattern=r"^[a-f0-9]{64}$")
    options: dict
    phase: Literal["preparing", "applying", "complete"]
    home: str
    vault: str | None
    registry: dict[str, str]
    edits: list[CreationEdit] = Field(max_length=1000)


def options(body):
    if not isinstance(body, dict) or set(body) - ALLOWED:
        raise MarkdownError(400, "Parametros de alta desconocidos")
    if any(not isinstance(value, str) or "\0" in value or len(value) > 4096
           for key, value in body.items() if key not in ("runTests", "sharedVault")):
        raise MarkdownError(400, "Parametros de alta no validos")
    if any(type(body[key]) is not bool for key in ("runTests", "sharedVault") if key in body):
        raise MarkdownError(400, "Las opciones de alta deben ser booleanas")
    result = dict(name="", repo="", vault="", repoMode="clonar", testCmd="npm test",
                  baseBranch="main", runTests=False, sharedVault=False) | body
    result = {key: value.strip() if isinstance(value, str) else value for key, value in result.items()}
    if result["repoMode"] not in ("clonar", "enlazar"):
        raise MarkdownError(400, "Modo de repositorio no valido")
    result["testCmd"] = result["testCmd"] or "npm test"
    result["baseBranch"] = result["baseBranch"] or "main"
    return result


def command(args, *, cwd=None, timeout=120, env=None):
    with tempfile.TemporaryDirectory(prefix="factory-new-command-") as directory:
        output, error = Path(directory) / "stdout", Path(directory) / "stderr"
        environment = (os.environ if env is None else env) | {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
        with output.open("wb") as stdout, error.open("wb") as stderr:
            child = subprocess.Popen(args, cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                                     stdout=stdout, stderr=stderr, start_new_session=os.name != "nt")
            deadline = time.monotonic() + timeout
            try:
                while child.poll() is None:
                    if output.stat().st_size + error.stat().st_size > 4_000_000:
                        raise ProjectCreationError("Salida de comprobacion demasiado grande")
                    if time.monotonic() >= deadline:
                        raise subprocess.TimeoutExpired(args, timeout)
                    time.sleep(0.05)
            except BaseException:
                stop_process(child)
                raise
        if child.returncode:
            raise ProjectCreationError(f"El comando local fallo (codigo {child.returncode}); revisa requisitos y acceso")
        if output.stat().st_size > 65536 or error.stat().st_size > 4_000_000:
            raise ProjectCreationError("Salida de comprobacion demasiado grande")
        return output.read_text(encoding="utf-8").strip()


def git(*args, cwd=None, timeout=120):
    return command(["git", "--no-pager", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=",
                    "-c", "gc.auto=0", "-c", "maintenance.auto=false", *args], cwd=cwd, timeout=timeout)


def safe_path(root: Path, relative: str):
    if not isinstance(relative, str) or not relative or "\\" in relative or ":" in relative or "\0" in relative:
        raise ProjectCreationError("Ruta de plantilla no valida")
    path = root / relative
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ProjectCreationError("Ruta de plantilla fuera del ambito")
    current = root
    for part in Path(relative).parts:
        current /= part
        if linked(current):
            raise ProjectCreationError("La plantilla o estructura de boveda contiene enlaces")
    return path


def local_directory(path):
    resolved = path.resolve(strict=True)
    if not resolved.is_dir() or str(resolved).startswith("\\\\"):
        raise ProjectCreationError("Las uniones y datos de alta requieren carpetas locales")
    return resolved


def requirements(engine):
    values = read_json(engine / "vault-required.json")
    if (not isinstance(values, dict) or any(not isinstance(values.get(key), list)
            or any(not isinstance(item, str) or not item for item in values[key]) for key in ("dirs", "files"))):
        raise ProjectCreationError("Lista de estructura de boveda no valida")
    for item in values["dirs"] + values["files"]:
        safe_path(engine.parent / "template" / "vault", item)
    return values


def owners(entries, vault):
    return [(name, Path(home).resolve(strict=True)) for name, home in entries.items()
            if (Path(home) / "vault").exists() and (Path(home) / "vault").resolve(strict=True) == vault]


def check(opts, engine, registry, projects_root):
    checks, plan = [], []
    def add(level, identifier, title, detail=""):
        checks.append(dict(nivel=level, id=identifier, titulo=title, detalle=detail))
    entries = registry.entries()
    name, repo, vault = (opts[key] for key in ("name", "repo", "vault"))
    base, test = opts["baseBranch"], opts["testCmd"]
    directory = projects_root / name
    if not NAME.fullmatch(name) or name.upper() in {"CON", "PRN", "AUX", "NUL",
                                                       *(f"COM{i}" for i in range(1, 10)),
                                                       *(f"LPT{i}" for i in range(1, 10))}:
        add("bad", "nombre", "Nombre no valido", "Letras, numeros, guiones; hasta 41 caracteres.")
    elif name.casefold() in {key.casefold() for key in entries} or directory.exists() or linked(directory):
        add("bad", "nombre", "Nombre o carpeta de proyecto ya existente", str(directory))
    else:
        add("ok", "nombre", f"Nombre libre: {name}", str(directory))
        plan.append(f"Carpeta del proyecto: {directory}")
    git_available = shutil.which("git") is not None
    add("ok" if git_available else "bad", "git", "git instalado" if git_available else "No se encuentra git")
    add("ok" if shutil.which("claude") else "warn", "claude",
        "claude instalado" if shutil.which("claude") else "No se encuentra claude en PATH",
        "No es necesario para crear el proyecto; no se ejecuta ningun proveedor.")
    branch_valid = bool(BRANCH.fullmatch(base)) and not base.startswith("-")
    if branch_valid and git_available:
        try:
            git("check-ref-format", "--branch", base, timeout=15)
        except (ProjectCreationError, OSError, subprocess.TimeoutExpired):
            branch_valid = False
    if not branch_valid:
        add("bad", "rama", "Nombre de rama base no valido")
    local_repo = None
    if not repo:
        add("bad" if opts["repoMode"] == "enlazar" else "ok", "repo",
            "Enlazar necesita repo local" if opts["repoMode"] == "enlazar" else "Repo nuevo y vacio")
        plan.append("Repo vacio en target/")
    elif repo.startswith("-") or not URL.fullmatch(repo) and not Path(repo).is_absolute():
        add("bad", "repo", "Ruta o URL de repo no valida")
    elif URL.fullmatch(repo):
        if opts["repoMode"] == "enlazar":
            add("bad", "repo", "No se puede enlazar una URL")
        elif git_available and branch_valid:
            try:
                refs = git("ls-remote", "--heads", "--", repo, timeout=20)
                add("ok", "repo", "Repo remoto accesible")
                found = any(line.endswith("refs/heads/" + base) for line in refs.splitlines())
                add("ok" if found else "bad", "rama", "Rama base disponible" if found else "No existe la rama base")
                plan.append("Clonar repo en target/ sin modificar la fuente")
            except (ProjectCreationError, OSError, subprocess.TimeoutExpired):
                add("bad", "repo", "No se puede leer el repo remoto", "Comprueba URL y acceso; no se muestran credenciales.")
    elif Path(repo).is_dir() and git_available:
        try:
            local_repo = local_directory(Path(repo))
            if directory.resolve().is_relative_to(local_repo):
                raise ProjectCreationError("La carpeta de alta no puede estar dentro del repositorio original")
            top = git("rev-parse", "--show-toplevel", cwd=local_repo, timeout=15)
            if Path(top).resolve(strict=True) != local_repo:
                raise ProjectCreationError("Debe ser la raiz del repo")
            add("ok", "repo", "Repo local valido", str(local_repo))
            if branch_valid:
                try:
                    git("rev-parse", "--verify", "--quiet", "refs/heads/" + base, cwd=local_repo, timeout=15)
                    add("ok", "rama", "Rama base disponible")
                except ProjectCreationError:
                    add("bad", "rama", "No existe la rama base")
            dirty = git("status", "--porcelain", cwd=local_repo, timeout=15)
            if dirty:
                add("warn" if opts["repoMode"] == "enlazar" else "ok", "limpio",
                    "El repo original tiene cambios sin confirmar", "No se modifican durante el alta.")
            if test.startswith("npm") and not (local_repo / "package.json").exists():
                add("warn", "tests", "Comando npm sin package.json", "Indica el comando de tu stack.")
            plan.append("target apunta al repo local" if opts["repoMode"] == "enlazar" else "Clon dedicado en target/")
        except (ProjectCreationError, OSError, subprocess.TimeoutExpired):
            local_repo = None
            add("bad", "repo", "La carpeta no es la raiz de un repo Git legible")
    else:
        add("bad", "repo", "Ruta de repositorio no disponible")
    if not vault:
        add("bad" if opts["sharedVault"] else "ok", "boveda",
            "Compartir requiere boveda existente" if opts["sharedVault"] else "Boveda nueva desde plantilla")
        plan.append("Boveda nueva desde plantilla")
    elif not Path(vault).is_absolute() or not Path(vault).is_dir():
        add("bad", "boveda", "La boveda no existe")
    else:
        actual = local_directory(Path(vault))
        if directory.resolve().is_relative_to(actual):
            add("bad", "boveda", "La carpeta de alta no puede estar dentro de la boveda adoptada")
        shared = owners(entries, actual)
        if shared and not opts["sharedVault"] or opts["sharedVault"] and not shared:
            add("bad", "boveda", "Propiedad de boveda incompatible",
                "Marca compartida solo cuando ya exista otro proyecto propietario.")
        else:
            add("ok", "boveda", "Boveda existente: se adopta", str(actual))
            required = requirements(engine)
            for kind, predicate in (("dirs", Path.is_dir), ("files", Path.is_file)):
                for item in required[kind]:
                    path = safe_path(actual, item)
                    if path.exists() and not predicate(path):
                        add("bad", "estructura", "Tipo de elemento incompatible", item)
            missing = [item + "/" for item in required["dirs"] if not safe_path(actual, item).is_dir()]
            missing += [item for item in required["files"] if not safe_path(actual, item).is_file()]
            add("warn" if missing else "ok", "estructura", f"Faltan {len(missing)} elementos",
                ", ".join(missing))
            if shared:
                add("warn", "compartida", "Boveda compartida con: " + ", ".join(name for name, _ in shared),
                    "Se actualizan propietarios y tareas sin proyecto; cada nueva tarea debe declarar proyecto.")
            plan.append("Completar solo elementos ausentes; conservar lo existente")
    valid_test = bool(test) and len(test) <= 200 and not re.search(r"['\r\n]", test)
    if not valid_test:
        add("bad", "tests", "Comando de tests no valido", "Maximo 200 caracteres; sin comillas simples ni saltos.")
    elif opts["runTests"] and local_repo is not None and not any(item["nivel"] == "bad" for item in checks):
        try:
            shell = (subprocess.list2cmdline([os.environ.get("ComSpec", r"C:\Windows\System32\cmd.exe")])
                     + ' /d /s /c "' + test + '"' if os.name == "nt" else ["/bin/sh", "-c", test])
            command(shell, cwd=local_repo, timeout=120)
            add("ok", "tests", "Los tests pasan en el repo tal como esta", test)
        except (ProjectCreationError, OSError, subprocess.TimeoutExpired):
            add("warn", "tests", "Los tests FALLAN en el repo tal como esta", "No se certifica una linea base verde.")
    elif opts["runTests"]:
        add("warn", "tests", "No se ejecutan los tests ahora", "Solo se ejecutan con un repo local.")
    else:
        add("ok", "tests", "Comando de tests: " + test, "No se ha ejecutado.")
    level = "bad" if any(item["nivel"] == "bad" for item in checks) else "warn" if any(
        item["nivel"] == "warn" for item in checks) else "ok"
    return dict(ok=level != "bad", nivel=level, checks=checks, plan=plan, dir=str(directory))


def template_files(root):
    if linked(root):
        raise ProjectCreationError("La plantilla no puede ser un enlace")
    total, count = 0, 0
    for directory, folders, files in os.walk(root, followlinks=False):
        for name in folders + files:
            path = Path(directory) / name
            if linked(path):
                raise ProjectCreationError("La plantilla contiene enlaces")
        for name in files:
            path = Path(directory) / name
            count += 1
            total += path.stat().st_size
            if count > 10000 or total > 512_000_000:
                raise ProjectCreationError("Plantilla demasiado grande")
            yield path.relative_to(root), path


def prepare_home(home, opts, engine):
    template = engine.parent / "template"
    # Preflight the full template before creating any project-owned directory.
    files = list(template_files(template / "vault"))
    source = template / "factory.psd1"
    if linked(source) or source.stat().st_size > 1_000_000:
        raise ProjectCreationError("Plantilla de configuracion no valida")
    settings = replace_settings(source.read_bytes().decode("utf-8"), {
        "ProjectName": opts["name"], "SharedVault": opts["sharedVault"],
        "TestCmd": opts["testCmd"], "BaseBranch": opts["baseBranch"],
    }).encode("utf-8")
    home.mkdir()
    exclusive_write(home / "factory.psd1", settings)
    if opts["repoMode"] == "enlazar":
        directory_link(home / "target", Path(opts["repo"]))
    elif opts["repo"]:
        git("clone", "--no-hardlinks", "--branch", opts["baseBranch"], "--", opts["repo"],
            str(home / "target"), timeout=180)
    else:
        (home / "target").mkdir()
        git("init", "--quiet", "-b", opts["baseBranch"], str(home / "target"))
        git("-c", "user.name=factory", "-c", "user.email=factory@local", "-c", "commit.gpgsign=false",
            "commit", "--quiet", "--allow-empty", "-m", "Repo inicial", cwd=home / "target")
    if opts["vault"]:
        directory_link(home / "vault", Path(opts["vault"]))
    else:
        (home / "vault").mkdir()
        for relative in requirements(engine)["dirs"]:
            safe_path(home / "vault", relative).mkdir(parents=True, exist_ok=True)
        for relative, path in files:
            exclusive_write(home / "vault" / relative, path.read_bytes())
        git("init", "--quiet", "-b", "main", str(home / "vault"))
        git("add", "--all", cwd=home / "vault")
        git("-c", "user.name=factory", "-c", "user.email=factory@local", "-c", "commit.gpgsign=false",
            "commit", "--quiet", "-m", "Boveda inicial desde plantilla", cwd=home / "vault")
    load_configuration(home / "factory.psd1")


def read_text(path, *, maximum=1_600_000):
    if linked(path):
        raise ProjectCreationError("Los archivos de alta no pueden ser enlaces")
    try:
        info = path.stat()
        if not path.is_file() or info.st_size > maximum:
            raise ProjectCreationError("Archivo de alta no valido o demasiado grande")
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None


def plan_edits(opts, engine, entries):
    if not opts["vault"]:
        return []
    vault = Path(opts["vault"]).resolve(strict=True)
    required = requirements(engine)
    edits = []
    for relative in required["files"]:
        path = safe_path(vault, relative)
        if path.exists():
            if not path.is_file():
                raise ProjectCreationError("Un documento requerido es un directorio")
            continue
        source = safe_path(engine.parent / "template" / "vault", relative)
        after = read_text(source)
        if after is None:
            raise ProjectCreationError("Falta un documento de plantilla requerido")
        edits.append(dict(owner="vault", path=relative, before=None, after=after))
    shared = owners(entries, vault)
    if shared:
        for name, home in shared:
            path = home / "factory.psd1"
            before = read_text(path, maximum=1_000_000)
            if before is None:
                raise ProjectCreationError("Falta configuracion del propietario anterior")
            config = load_configuration(path)
            updates = {"SharedVault": True}
            if not config.ProjectName:
                updates["ProjectName"] = name
            elif config.ProjectName.casefold() != name.casefold():
                raise ProjectCreationError("ProjectName del propietario no coincide con su registro")
            after = replace_settings(before, updates)
            edits.append(dict(owner="project:" + name, path="factory.psd1", before=before, after=after))
        if len(shared) == 1:
            pending = safe_path(vault, "03_Arquitectura_y_Codigo/tasks/pending")
            if pending.exists():
                for path in sorted(pending.glob("*.md")):
                    if path.name.startswith("_"):
                        continue
                    relative = path.relative_to(vault).as_posix()
                    before = read_text(safe_path(vault, relative))
                    if before is not None and not re.search(r"^proyecto:", before, re.M | re.I):
                        after = re.sub(r"^(\ufeff?---\r?\n)",
                                       lambda match: match[0] + "proyecto: " + shared[0][0] + "\n", before, count=1)
                        if after != before:
                            edits.append(dict(owner="vault", path=relative, before=before, after=after))
    if len(edits) > 1000 or len(json.dumps(edits).encode("utf-8")) > 16_000_000:
        raise ProjectCreationError("Demasiados cambios compartidos; requiere preparacion manual")
    return edits


def edit_path(edit, opts, before, engine):
    if not isinstance(edit, dict) or set(edit) != {"owner", "path", "before", "after"}:
        raise ProjectCreationError("Edicion de recuperacion no valida")
    if not isinstance(edit["after"], str) or edit["before"] is not None and not isinstance(edit["before"], str):
        raise ProjectCreationError("Contenido de recuperacion no valido")
    if edit["owner"] == "vault" and opts["vault"]:
        vault = Path(opts["vault"]).resolve(strict=True)
        if edit["before"] is None:
            if edit["path"] not in requirements(engine)["files"]:
                raise ProjectCreationError("Documento de recuperacion fuera de la estructura requerida")
        elif not re.fullmatch(r"03_Arquitectura_y_Codigo/tasks/pending/[^/]+\.md", edit["path"]):
            raise ProjectCreationError("Documento compartido fuera de las tareas pendientes")
        return safe_path(vault, edit["path"])
    owner = edit["owner"].removeprefix("project:")
    if not edit["owner"].startswith("project:") or owner not in before or edit["path"] != "factory.psd1":
        raise ProjectCreationError("Propietario de recuperacion no valido")
    home = Path(before[owner]).resolve(strict=True)
    if not opts["vault"] or (home / "vault").resolve(strict=True) != Path(opts["vault"]).resolve(strict=True):
        raise ProjectCreationError("El propietario cambio de boveda")
    if edit["before"] is None:
        raise ProjectCreationError("Falta configuracion original en el journal")
    original = {key.casefold(): value for key, value in parse_psd1(edit["before"]).items()}
    updates = {"SharedVault": True}
    if not original.get("projectname"):
        updates["ProjectName"] = owner
    if edit["after"] != replace_settings(edit["before"], updates):
        raise ProjectCreationError("El journal intenta cambiar otros ajustes del propietario")
    return safe_path(home, "factory.psd1")


def create(opts, engine, registry, projects_root, *, prepare=None):
    control = local_factory(engine)
    journal, marker = control / "project-create.json", engine / MARKER
    registry_path = registry.path
    if any(linked(path) for path in (journal, marker, registry_path, registry_path.parent,
                                    control / "global-run.lock", control / "projects.lock")):
        raise ProjectCreationError("Los controles de alta no pueden ser enlaces")
    with file_lock(control / "global-run.lock"), file_lock(control / "projects.lock"):
        key = hashlib.sha256(json.dumps(opts, sort_keys=True).encode("utf-8")).hexdigest()
        record = None
        if journal.exists():
            if journal.stat().st_size > 20_000_000:
                raise ProjectCreationError("Journal de alta demasiado grande; conserva para recuperar")
            try:
                record = CreationJournal.model_validate(read_json(journal)).model_dump()
            except ValueError:
                raise ProjectCreationError("Journal de alta no valido; conserva para recuperar") from None
            if not NAME.fullmatch(opts["name"]) or Path(record["home"]).parent != projects_root:
                raise ProjectCreationError("Journal de alta fuera de la raiz de proyectos")
        if record and record["key"] == key and record["phase"] == "complete" and marker.exists():
            expected = record["registry"] | {opts["name"]: record["home"]}
            if (record["options"] != opts or record["home"] != str(projects_root / opts["name"])
                    or registry.entries() != expected):
                raise ProjectCreationError("El registro cambio despues del alta; conserva el journal")
            validate_home(Path(record["home"]), opts, record)
            clear_marker(marker, record)
            return result(opts, Path(record["home"]))
        if record and record["phase"] != "complete":
            if (record.get("key") != key or record.get("options") != opts
                    or record.get("home") != str(projects_root / opts["name"])
                    or not re.fullmatch(r"[a-f0-9]{32}", record.get("transaction", ""))
                    or not marker.exists() or read_json(marker) != dict(
                        transaction=record["transaction"], home=record["home"])):
                raise ProjectCreationError("Otra alta requiere recuperacion; no se sustituira")
            if record["phase"] == "preparing":
                raise ProjectCreationError("Preparacion interrumpida: conserva carpeta y journal; requiere recuperacion manual")
            before = record.get("registry")
            if not isinstance(before, dict) or not isinstance(record.get("edits"), list):
                raise ProjectCreationError("Journal de alta incompleto")
        else:
            if record:
                clear_marker(marker, record)
            ensure_no_mutation(engine)
            report = check(opts | dict(runTests=False), engine, registry, projects_root)
            if not report["ok"]:
                return JSONResponse(dict(error="La comprobacion tiene errores", comprobacion=report), status_code=409)
            before = registry.entries()
            record = dict(transaction=uuid.uuid4().hex, key=key, options=opts, phase="preparing",
                          home=report["dir"], registry=before, edits=[],
                          vault=str(local_directory(Path(opts["vault"]))) if opts["vault"] else None)
            write_json(journal, record)
            exclusive_write(marker, json.dumps(dict(transaction=record["transaction"], home=record["home"])).encode("utf-8"))
        home = Path(record["home"])
        with ExitStack() as locks:
            if opts["vault"]:
                for _, owner in sorted(owners(before, Path(opts["vault"]).resolve(strict=True))):
                    for name in ("state.lock", "markdown.lock", "configuration.lock"):
                        path = local_factory(owner) / name
                        if linked(path):
                            raise ProjectCreationError("Los bloqueos de propietarios no pueden ser enlaces")
                        locks.enter_context(file_lock(path))
            if record["phase"] == "preparing":
                record["edits"] = plan_edits(opts, engine, before)
                write_json(journal, record)
                # All external edits are compare-and-swap below; never delete a failed build or adopted tree.
                projects_root.mkdir(parents=True, exist_ok=True)
                (prepare or prepare_home)(home, opts, engine)
                record["phase"] = "applying"
                write_json(journal, record)
            validate_home(home, opts, record)
            targets = [edit_path(edit, opts, before, engine) for edit in record["edits"]]
            if len(set(targets)) != len(targets):
                raise ProjectCreationError("El journal contiene destinos duplicados")
            if opts["vault"]:
                actual = Path(opts["vault"]).resolve(strict=True)
                if (home / "vault").resolve(strict=True) != actual:
                    raise ProjectCreationError("La boveda de alta cambio")
                for relative in requirements(engine)["dirs"]:
                    safe_path(actual, relative).mkdir(parents=True, exist_ok=True)
            for edit, path in zip(record["edits"], targets):
                current = read_text(path)
                if current == edit["after"]:
                    continue
                if current != edit["before"]:
                    raise ProjectCreationError("Cambio externo durante el alta; se conserva sin sobrescribir: " + edit["path"])
                if current is None:
                    exclusive_write(path, edit["after"].encode("utf-8"))
                else:
                    atomic_write(path, edit["after"].encode("utf-8"), backup=True)
            after = before | {opts["name"]: str(home)}
            current = registry.entries()
            if current not in (before, after):
                raise ProjectCreationError("El registro cambio durante el alta; se conserva sin sobrescribir")
            if current != after:
                write_json(registry_path, after, backup=True)
            record["phase"] = "complete"
            write_json(journal, record)
            clear_marker(marker, record)
    return result(opts, home)


def validate_home(home, opts, record):
    if not home.is_dir() or linked(home):
        raise ProjectCreationError("La carpeta de alta cambio; conserva el journal")
    if (linked(home / "factory.psd1") or load_configuration(home / "factory.psd1").ProjectName != opts["name"]
            or not (home / "target").is_dir() or not (home / "vault").is_dir()):
        raise ProjectCreationError("El proyecto preparado cambio; conserva el journal")
    if opts["vault"] and (str(local_directory(Path(opts["vault"]))) != record["vault"]
                          or str((home / "vault").resolve(strict=True)) != record["vault"]):
        raise ProjectCreationError("La boveda de alta cambio; conserva el journal")


def clear_marker(marker, record):
    if marker.exists():
        if linked(marker) or read_json(marker) != dict(transaction=record["transaction"], home=record["home"]):
            raise ProjectCreationError("Otra mutacion requiere recuperacion; no se retirara su marca")
        marker.unlink()


def result(opts, home):
    return dict(nombre=opts["name"], dir=str(home), salida="Proyecto creado por el motor Python nativo")


def context(request):
    engine, registry = request.app.state.engine, request.app.state.registry
    root = request.app.state.projects_root
    if linked(root):
        raise ProjectCreationError("La raiz de proyectos no puede ser un enlace")
    return engine, registry, root.resolve()


@router.post("/api/projects/check")
def check_project(request: Request, body: dict):
    opts = options(body)
    try:
        return check(opts, *context(request))
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        logger.error("Comprobacion de alta no disponible (%s)", type(error).__name__)
        raise MarkdownError(409, "No se pudo completar la comprobacion; revisa rutas, plantillas y permisos") from None


@router.post("/api/projects/new", status_code=201)
def new_project(request: Request, body: dict):
    opts = options(body)
    try:
        return create(opts, *context(request))
    except ProjectCreationError as error:
        raise MarkdownError(409, str(error)) from None
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        logger.error("Alta interrumpida (%s); conserva carpeta y journal", type(error).__name__)
        raise MarkdownError(409, "Alta interrumpida; conserva carpeta y project-create.json para recuperar. "
                            "No se borra ni sobrescribe contenido existente.") from None
