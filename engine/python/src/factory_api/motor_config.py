"""Edicion del motor desde Configuracion: prompts, skills y documentos maestros de la plantilla (como motorcfg.js)."""
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

from .markdown import MarkdownError

MAX = 200000
MANIFEST = Path(".factory") / "template-manifest.json"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8", errors="replace")


def walk_markdown(directory: Path) -> list[str]:
    found = []
    if not directory.exists():
        return found
    for root, folders, files in os.walk(directory):
        folders[:] = [name for name in folders if not re.match(r"^(\.|archivo$)", name)]
        found += [(Path(root) / name).relative_to(directory).as_posix() for name in files
                  if name.lower().endswith(".md")]
    return sorted(found)


def destination(root: Path, kind, relative) -> Path:
    base = {"prompt": root / "engine" / "prompts", "skill": root / ".github" / "skills",
            "plantilla": root / "template" / "vault"}.get(kind) if isinstance(kind, str) else None
    if base is None:
        raise MarkdownError(400, "Tipo no editable")
    if (not isinstance(relative, str) or not relative.lower().endswith(".md") or ".." in relative
            or Path(relative).is_absolute() or relative.startswith(("/", "\\"))):
        raise MarkdownError(400, "Ruta no valida")
    path = (base / relative).resolve()
    if not str(path).startswith(str(base.resolve()) + os.sep):
        raise MarkdownError(400, "Ruta fuera del motor")
    return path


def listing(root: Path) -> dict:
    return dict(prompts=[name for name in walk_markdown(root / "engine" / "prompts") if name != "CHANGELOG.md"],
                skills=walk_markdown(root / ".github" / "skills"),
                plantilla=walk_markdown(root / "template" / "vault"))


def read(root: Path, kind, relative) -> dict:
    path = destination(root, kind, relative)
    if not path.exists():
        raise MarkdownError(404, "No existe")
    markdown = read_text(path)
    return dict(tipo=kind, rel=relative, markdown=markdown, version=digest(markdown))


def save(root: Path, body: dict) -> dict:
    kind, relative, markdown, version = (body.get(key) for key in ("tipo", "rel", "markdown", "version"))
    path = destination(root, kind, relative)
    if not isinstance(markdown, str) or len(markdown) > MAX:
        raise MarkdownError(400, "Contenido no valido")
    before = read_text(path) if path.exists() else None
    if before is not None and version and version != digest(before):
        raise MarkdownError(409, "El fichero cambio mientras lo editabas: recargalo")
    if before is not None:
        backups = root / ".factory" / "engine-backups"
        backups.mkdir(parents=True, exist_ok=True)
        (backups / f"{int(time.time() * 1000)}-{kind}-{re.sub(r'[\\\\/]', '__', relative)}").write_bytes(
            before.encode("utf-8"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(markdown.encode("utf-8"))
    return dict(ok=True, version=digest(markdown),
                replica=("Plantilla guardada: usa «Replicar a proyectos» para llevarla a los existentes."
                         if kind == "plantilla" else "Aplica a todos los proyectos sin replicar."))


def manifest(home: Path) -> dict:
    try:
        return json.loads(read_text(home / MANIFEST))
    except (OSError, ValueError):
        return {}


def replica_state(root: Path, home: Path) -> list[dict]:
    """nuevo | igual | actualizable (el proyecto no lo toco desde la ultima replica) | personalizado."""
    template, vault, known = root / "template" / "vault", home / "vault", manifest(home)
    result = []
    for relative in walk_markdown(template):
        wanted, target = digest(read_text(template / relative)), vault / relative
        if not target.exists():
            result.append(dict(rel=relative, estado="nuevo"))
            continue
        current = digest(read_text(target))
        if current == wanted:
            result.append(dict(rel=relative, estado="igual"))
        else:
            result.append(dict(rel=relative,
                               estado="actualizable" if known.get(relative) and known[relative] == current
                               else "personalizado"))
    return result


def replicate(root: Path, home: Path, body: dict) -> dict:
    files, overwrite = body.get("ficheros"), body.get("sobrescribirPersonalizados")
    if body.get("confirmar") is not True:
        raise MarkdownError(400, "Falta la confirmacion")
    if not isinstance(files, list) or not files:
        raise MarkdownError(400, "No hay ficheros que replicar")
    template, vault, known = root / "template" / "vault", home / "vault", manifest(home)
    states = {item["rel"]: item["estado"] for item in replica_state(root, home)}
    done, skipped = [], []
    for relative in files:
        state = states.get(relative) if isinstance(relative, str) else None
        if not state or state == "igual" or (state == "personalizado" and not overwrite):
            skipped.append(relative)
            continue
        target = vault / relative
        if target.exists():
            backups = home / ".factory" / "md-backups"
            backups.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target, backups / f"{int(time.time() * 1000)}-replica-{re.sub(r'[\\\\/]', '__', relative)}")
        target.parent.mkdir(parents=True, exist_ok=True)
        text = read_text(template / relative)
        target.write_bytes(text.encode("utf-8"))
        known[relative] = digest(text)
        done.append(relative)
    (home / ".factory").mkdir(parents=True, exist_ok=True)
    (home / MANIFEST).write_text(json.dumps(known, indent=2), encoding="utf-8")
    return dict(replicados=done, omitidos=skipped)
