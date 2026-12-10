"""Offline project backups (port of engine/dashboard/project-backup.js).

The caller must stop the dashboard and every project writer first. The manifest
format (version 1) is shared with the Node tool, so a copy made by either engine
can be restored by the other.
"""
import errno
import hashlib
import json
import os
import re
import shutil
import sys
import time
import uuid
from datetime import datetime, timezone

ROOTS = ("vault", ".factory", "target", "work", "factory.psd1")
RETRY_CODES = {errno.EPERM, errno.EBUSY, errno.EACCES}


class BackupError(ValueError):
    pass


def sha256(file: str) -> str:
    digest = hashlib.sha256()
    with open(file, "rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def inside(parent: str, child: str) -> bool:
    parent, child = _norm(parent), _norm(child)
    try:
        return os.path.commonpath([parent, child]) == parent
    except ValueError:  # different drives on Windows
        return False


def same(left: str, right: str) -> bool:
    return _norm(left) == _norm(right)


def native(path: str) -> str:
    """Canonical path: resolves links, junctions and Windows 8.3 short names."""
    return os.path.realpath(path, strict=True)


def is_link(path: str) -> bool:
    return os.path.islink(path) or (hasattr(os.path, "isjunction") and os.path.isjunction(path))


def copy_file(source: str, target: str):
    shutil.copyfile(source, target)


def rename_with_retry(source, target, *, attempts=8, delay=0.25, rename=os.rename, sleep=time.sleep):
    """Antivirus/indexers briefly lock fresh copies on Windows; retry the final rename."""
    attempt = 1
    while True:
        try:
            return rename(source, target)
        except OSError as error:
            if (attempt >= attempts or error.errno not in RETRY_CODES
                    or os.path.exists(target)):
                raise
            sleep(delay * attempt)
            attempt += 1


def _cache(rel: str) -> bool:
    return bool(re.fullmatch(r"\.factory/documents\.sqlite(?:-journal|-wal|-shm)?", rel)) \
        or rel == ".factory/budget.lock"


def _rewrite(file: str, text: str):
    # Windows denies "w" on hidden Git pointer files; update the existing handle instead.
    data = text.encode("utf-8")
    with open(file, "r+b") as handle:
        handle.write(data)
        handle.truncate(len(data))


def _files(root: str, allow_symlinks=False) -> list[dict]:
    out = []

    def walk(directory, rel):
        with os.scandir(directory) as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                name = f"{rel}/{entry.name}" if rel else entry.name
                if is_link(entry.path):
                    if not allow_symlinks:
                        raise BackupError(f"No se puede copiar el enlace {name}; usa un proyecto sin enlaces internos")
                    out.append(dict(rel=name, abs=entry.path, symlink=True))
                    continue
                if _cache(name):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    walk(entry.path, name)
                elif entry.is_file(follow_symlinks=False):
                    out.append(dict(rel=name, abs=entry.path))
                else:
                    raise BackupError(f"Tipo de archivo no soportado: {name}")

    walk(root, "")
    return out


def _read_state(file: str) -> dict:
    with open(file, encoding="utf-8-sig") as handle:
        return json.load(handle)


def _assert_offline(home: str, offline: bool):
    if offline is not True:
        raise BackupError("Detén el dashboard y todos los escritores del proyecto; confirma con --offline")
    file = os.path.join(home, ".factory", "state.json")
    if os.path.exists(file) and _read_state(file).get("status") not in ("pausada", "interrumpida"):
        raise BackupError("El proyecto tiene estado de ejecución activo. Páusalo antes de copiar")


def _project_sources(home: str, allow_symlinks=False) -> dict:
    members, directories, roots = [], [], []
    for name in ROOTS:
        source = os.path.join(home, name)
        if not os.path.exists(source):
            continue
        if is_link(source) and name != "vault":
            raise BackupError(f"Raíz enlazada no soportada: {name}")
        real = native(source)
        directory = os.path.isdir(real)
        roots.append(dict(name=name, real=real, directory=directory))
        if directory:
            directories.append(name)
        for member in _files(real, allow_symlinks) if directory else [dict(rel="", abs=real)]:
            rel = f"{name}/{member['rel']}" if member["rel"] else name
            if not _cache(rel):
                members.append(dict(member, rel=rel))
    members.sort(key=lambda m: m["rel"])
    return dict(members=members, directories=directories, roots=roots)


def _new_destination(source: str, destination: str) -> str:
    src = native(source)
    requested = os.path.abspath(destination)
    dest = os.path.join(native(os.path.dirname(requested)), os.path.basename(requested))
    if inside(src, dest):
        raise BackupError("El destino no puede estar dentro del origen")
    if os.path.lexists(dest):
        raise BackupError("El destino ya existe; nunca se sobrescribe")
    return dest


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _git_links(home: str, entries: list[dict]) -> list[dict]:
    links, ids, git = [], set(), os.path.join(home, "target", ".git")
    paths = {e["ruta"] for e in entries}
    if paths & {"target/.git", "target/.git/objects/info/alternates", "target/.git/commondir"}:
        raise BackupError("El repositorio usa un almacén Git externo; requiere recuperación específica")
    local = lambda rel: os.path.join(home, *rel.split("/"))
    for entry in entries:
        ruta = entry["ruta"]
        if (re.search(r"/\.git/(?:config|worktrees/[^/]+/config\.worktree)$", ruta)
                and re.search(r"(?mi)^\s*worktree\s*=", _read(local(ruta)))):
            raise BackupError("core.worktree explícito requiere recuperación específica")
        if (re.search(r"/\.git/(?:objects/info/alternates|commondir)$", ruta)
                or ("/.git/worktrees/" in ruta and not ruta.startswith("target/.git/worktrees/"))):
            raise BackupError("Almacén Git externo o secundario no soportado; requiere recuperación específica")
    for entry in entries:
        ruta = entry["ruta"]
        if not re.fullmatch(r"work/[^/]+/\.git", ruta):
            continue
        pointer = re.fullmatch(r"gitdir:\s*(.+)", _read(local(ruta)).strip())
        if not pointer:
            raise BackupError("Puntero de worktree Git no válido")
        metadata = native(os.path.join(os.path.dirname(local(ruta)), pointer[1]))
        identifier = os.path.basename(metadata)
        expected = os.path.join(git, "worktrees", identifier)
        if (not os.path.exists(expected) or not same(native(expected), metadata)
                or f"target/.git/worktrees/{identifier}/gitdir" not in paths
                or f"target/.git/worktrees/{identifier}/commondir" not in paths):
            raise BackupError("El worktree apunta fuera del repositorio copiado; requiere recuperación específica")
        back = _read(os.path.join(metadata, "gitdir")).strip()
        common = _read(os.path.join(metadata, "commondir")).strip()
        if (not same(native(os.path.join(metadata, back)), local(ruta))
                or not same(native(os.path.join(metadata, common)), git) or identifier in ids):
            raise BackupError("Los enlaces Git no son coherentes; no se crea una copia incompleta")
        ids.add(identifier)
        relative = f"target/.git/worktrees/{identifier}"
        links += [dict(file=ruta, target=relative, prefix="gitdir: "),
                  dict(file=f"{relative}/gitdir", target=ruta, prefix=""),
                  dict(file=f"{relative}/commondir", target="target/.git", prefix="")]
    for entry in entries:
        ruta = entry["ruta"]
        match = re.match(r"target/\.git/worktrees/([^/]+)/", ruta)
        if match and match[1] not in ids:
            raise BackupError("Hay worktrees externos o ausentes; requieren recuperación específica")
        if ruta.endswith("/.git") and not any(link["file"] == ruta for link in links):
            raise BackupError("Submódulo o worktree anidado/externo no soportado")
    return links


def _finding(code, severity, ruta, message, action) -> dict:
    return dict(code=code, severity=severity, ruta=ruta, message=message, action=action)


def _inspect_sources(home: str, sources: dict) -> dict:
    findings, entries = [], [dict(ruta=m["rel"]) for m in sources["members"]]
    symlinks = {m["rel"] for m in sources["members"] if m.get("symlink")}
    target_root = next((r for r in sources["roots"] if r["name"] == "target"), None)
    git_dir = os.path.join(home, "target", ".git")
    branch, remotes = None, []
    if target_root and not target_root["directory"]:
        findings.append(_finding(
            "target-not-directory", "blocker", "target", "target existe, pero no es una carpeta de trabajo.",
            "Revisa la configuración del proyecto y conserva el destino actual; no se sustituirá automáticamente."))
    elif target_root:
        if not os.path.lexists(git_dir):
            findings.append(_finding(
                "git-metadata-missing", "warning", "target",
                "target no contiene metadata .git; se copiarán sus archivos, pero no se podrá reanudar como repositorio.",
                "Conserva el repositorio original y revisa manualmente si target debía ser un clon."))
        elif is_link(git_dir):
            findings.append(_finding(
                "linked-git-metadata", "blocker", "target/.git",
                "La metadata Git es un enlace y queda fuera del inventario portable.",
                "No copies ni repares el puntero automáticamente. Respalda primero el almacén Git real y verifica la relación con target."))
        elif os.path.isfile(git_dir):
            pointer = re.fullmatch(r"(?i)gitdir:\s*(.+)", _read(git_dir).strip())
            findings.append(_finding(
                "external-gitdir", "blocker", "target/.git",
                "target/.git es un puntero a un gitdir; esta herramienta no sigue ni copia almacenes externos."
                if pointer else "target/.git no es un directorio Git ni un puntero válido.",
                "Identifica y respalda por separado el gitdir y su worktree; verifica ambos antes de intentar una restauración. No ejecutes git worktree repair automáticamente."))
        elif os.path.isdir(git_dir):
            config_file, head_file = os.path.join(git_dir, "config"), os.path.join(git_dir, "HEAD")
            config = _read(config_file) if os.path.exists(config_file) else ""
            head = _read(head_file).strip() if os.path.exists(head_file) else ""
            match = re.fullmatch(r"(?i)ref:\s*refs/heads/(.+)", head)
            branch = match[1] if match else None
            if not head or (not branch and not re.fullmatch(r"(?i)[0-9a-f]{40,64}", head)):
                findings.append(_finding(
                    "invalid-head", "blocker", "target/.git/HEAD",
                    "HEAD está ausente o no tiene un formato de referencia Git reconocible.",
                    "Conserva el repositorio original y recupera su referencia con una persona antes de restaurar."))
            elif not branch:
                findings.append(_finding(
                    "detached-head", "warning", "target/.git/HEAD",
                    "El repo objetivo está en detached HEAD; el backup conserva ese commit sin crear ni cambiar ramas.",
                    "Antes de ejecutar tareas tras restaurar, revisa el commit y crea manualmente una rama si corresponde."))
            remotes = re.findall(r'(?mi)^\[remote\s+"([^"]+)"\]\s*$', config)
            if remotes:
                findings.append(_finding(
                    "remotes-preserved", "warning", "target/.git/config",
                    f"Se conservarán los remotos configurados ({', '.join(remotes)}); las URL no se muestran.",
                    "Comprueba manualmente los destinos antes de publicar desde la copia restaurada."))
            if re.search(r"(?mi)^\s*url\s*=\s*\S+://[^/\s@]+@", config):
                findings.append(_finding(
                    "remote-credentials", "blocker", "target/.git/config",
                    "Una URL de remoto parece contener credenciales; el backup no las copiará ni mostrará.",
                    "Retira manualmente las credenciales embebidas y configúralas mediante el gestor de credenciales antes del backup."))
            if re.search(r"(?mi)^\s*worktree\s*=", config):
                findings.append(_finding(
                    "explicit-core-worktree", "blocker", "target/.git/config",
                    "El repositorio declara core.worktree explícito y puede depender de una ruta externa.",
                    "Respalda conjuntamente la metadata y el worktree real; no cambies core.worktree automáticamente."))
            if re.search(r"(?mi)^\s*bare\s*=\s*true\s*$", config):
                findings.append(_finding(
                    "bare-repository", "blocker", "target/.git/config",
                    "target apunta a un repositorio bare; el motor espera un worktree utilizable.",
                    "Conserva el bare repo y consulta a una persona antes de crear o enlazar otro worktree."))
    for entry in entries:
        ruta = entry["ruta"]
        if ruta in symlinks and not ruta.endswith("/.git"):
            findings.append(_finding(
                "linked-path", "blocker", ruta, "La ruta es un enlace y no forma parte de una copia portable segura.",
                "Revisa el destino del enlace y prepara una copia independiente; no se seguirá automáticamente."))
        if re.match(r"target/.+/\.git(?:/|$)", ruta):
            findings.append(_finding(
                "nested-git-repository", "blocker", ruta,
                "Se detectó un repositorio anidado o submódulo fuera del layout Git soportado.",
                "Respalda por separado cada repositorio y confirma manualmente cómo deben enlazarse tras restaurar."))
            break
        if ruta == "target/.git/objects/info/alternates":
            findings.append(_finding(
                "git-alternates", "blocker", ruta, "El almacén Git depende de objetos externos mediante alternates.",
                "Respalda también el almacén alternativo y verifica todos los objetos antes de restaurar."))
        if ruta == "target/.git/commondir":
            findings.append(_finding(
                "git-commondir", "blocker", ruta, "El repositorio comparte metadata Git fuera de su carpeta .git.",
                "Respalda conjuntamente el directorio común y cada worktree; no se reescribirá el puntero."))
    links = []
    try:
        links = _git_links(home, entries)
    except (BackupError, OSError) as error:
        known = {f["code"] for f in findings}
        if "external-worktree" not in known and re.search(r"(?i)worktree", str(error)):
            findings.append(_finding(
                "external-worktree", "blocker", "work", "Hay referencias de worktree ausentes, externas o incoherentes.",
                "Conserva juntos el worktree y la metadata común; revisa las rutas antes de restaurar."))
        elif not any(f["severity"] == "blocker" for f in findings):
            findings.append(_finding(
                "unsupported-git-layout", "blocker", "target/.git",
                "El layout Git no coincide con los formatos portables admitidos.",
                "No se ha escrito nada. Usa una copia Git-aware validada por una persona; no se ejecuta git repair ni se cambian remotos."))
    return dict(compatible=not any(f["severity"] == "blocker" for f in findings),
                branch=branch, remotes=remotes, findings=findings, links=links)


def inspect_project_git(project_home) -> dict:
    """Read-only report of the Git layout; never shows remote URLs."""
    home = native(str(project_home))
    for name in ROOTS:
        source = os.path.join(home, name)
        if os.path.exists(source) and is_link(source) and name != "vault":
            return dict(compatible=False, branch=None, remotes=[], links=[], findings=[_finding(
                "linked-project-root", "blocker", name,
                f"La raíz {name} es un enlace y no se puede describir como copia independiente.",
                "Revisa su destino y prepara una copia independiente de los datos; no se seguirá ni alterará el enlace.")])
    try:
        return _inspect_sources(home, _project_sources(home, allow_symlinks=True))
    except (BackupError, OSError, ValueError) as error:
        return dict(compatible=False, branch=None, remotes=[], links=[], findings=[_finding(
            "unreadable-project-layout", "blocker", ".", str(error),
            "No se modificó el proyecto. Revisa manualmente el layout y los permisos antes de preparar una copia.")])


def _assert_portable(report: dict):
    blockers = [f for f in report["findings"] if f["severity"] == "blocker"]
    if blockers:
        raise BackupError("Disposición Git no recuperable automáticamente; no se escribió la copia:\n" + "\n".join(
            f"- {f['ruta']}: {f['message']} Acción segura: {f['action']}" for f in blockers))


def _changed():
    return BackupError("El proyecto cambió durante la copia; detén todos sus escritores y repite")


def _staging(dest: str) -> str:
    staging = f"{dest}.partial-{uuid.uuid4()}"
    os.mkdir(staging)
    return staging


def backup_project(home, destination, *, offline=False) -> dict:
    requested_home = os.path.abspath(str(home))
    home = native(str(home))
    _assert_offline(home, offline)
    dest = _new_destination(home, str(destination))
    sources = _project_sources(home)
    for root in sources["roots"]:
        if inside(root["real"], dest):
            raise BackupError("El destino no puede estar dentro de una raíz del proyecto")
    inspection = _inspect_sources(home, sources)
    _assert_portable(inspection)
    staging, success = _staging(dest), False
    try:
        entries = []
        for member in sources["members"]:
            target = os.path.join(staging, *member["rel"].split("/"))
            before = os.stat(member["abs"])
            os.makedirs(os.path.dirname(target), exist_ok=True)
            copy_file(member["abs"], target)
            digest, after = sha256(target), os.stat(member["abs"])
            if (before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns
                    or digest != sha256(member["abs"])):
                raise _changed()
            entries.append(dict(ruta=member["rel"], bytes=after.st_size, sha256=digest))
        if not any(e["ruta"] == "factory.psd1" for e in entries):
            raise BackupError("No se ha encontrado factory.psd1")
        vault = os.path.join(home, "vault")
        manifest = dict(
            version=1,
            createdAt=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            sourceHome=home, sourceHomeAlias=requested_home,
            sourceVault=native(vault) if os.path.exists(vault) else None,
            derivedIndexIncluded=False, directories=sources["directories"], gitLinks=inspection["links"],
            gitInspection=dict(branch=inspection["branch"], remotes=inspection["remotes"],
                               findings=[f for f in inspection["findings"] if f["severity"] == "warning"]),
            entries=entries)
        with open(os.path.join(staging, "backup-manifest.json"), "w", encoding="utf-8", newline="") as handle:
            handle.write(json.dumps(manifest, indent=2, ensure_ascii=False))
        _assert_offline(home, offline)
        final = _project_sources(home)
        if final != sources:
            raise _changed()
        for member, entry in zip(final["members"], entries):
            if os.stat(member["abs"]).st_size != entry["bytes"] or sha256(member["abs"]) != entry["sha256"]:
                raise _changed()
        rename_with_retry(staging, dest)
        success = True
        return dict(destination=dest, files=len(entries),
                    warnings=[f for f in inspection["findings"] if f["severity"] == "warning"])
    finally:
        if not success:
            shutil.rmtree(staging, ignore_errors=True)


LINK_FILE = re.compile(r"work/[^/]+/\.git|target/\.git/worktrees/[^/]+/(?:gitdir|commondir)")
LINK_TARGET = re.compile(r"work/[^/]+/\.git|target/\.git(?:/worktrees/[^/]+)?")


def _valid_entry(ruta, allowed, seen) -> bool:
    return (isinstance(ruta, str) and "\\" not in ruta
            and all(p not in ("", ".", "..") for p in ruta.split("/"))
            and bool(re.match(r"(?:vault/|\.factory/|target/|work/|factory\.psd1$)", ruta))
            and ruta in allowed and ruta not in seen)


def _valid_link(link, seen) -> bool:
    return (isinstance(link, dict) and link.get("file") in seen
            and isinstance(link["file"], str) and LINK_FILE.fullmatch(link["file"]) is not None
            and isinstance(link.get("target"), str) and not re.search(r"[\\:]", link["target"])
            and LINK_TARGET.fullmatch(link["target"]) is not None
            and all(p not in (".", "..") for p in link["target"].split("/"))
            and link.get("prefix") in ("", "gitdir: "))


def restore_project(backup, destination, *, offline=False) -> dict:
    if offline is not True:
        raise BackupError("Confirma que los escritores están detenidos con --offline")
    backup = native(str(backup))
    dest = _new_destination(backup, str(destination))
    manifest_file = os.path.join(backup, "backup-manifest.json")
    if is_link(manifest_file) or not os.path.isfile(manifest_file):
        raise BackupError("El manifiesto debe ser un archivo normal, no un enlace")
    with open(manifest_file, encoding="utf-8") as handle:
        manifest = json.load(handle)
    if manifest.get("version") != 1 or not isinstance(manifest.get("entries"), list):
        raise BackupError("Manifiesto no soportado")
    allowed, seen = {f["rel"] for f in _files(backup)}, set()
    for entry in manifest["entries"]:
        if not isinstance(entry, dict) or not _valid_entry(entry.get("ruta"), allowed, seen):
            raise BackupError("Ruta inválida o duplicada en la copia")
        seen.add(entry["ruta"])
        source = os.path.join(backup, *entry["ruta"].split("/"))
        if os.stat(source).st_size != entry.get("bytes") or sha256(source) != entry.get("sha256"):
            raise BackupError(f"La copia no supera la verificación: {entry['ruta']}")
    if "factory.psd1" not in seen:
        raise BackupError("La copia no contiene la configuración del proyecto")
    directories = manifest.get("directories")
    directories = ["vault", ".factory"] if directories is None else directories
    if not isinstance(directories, list) or any(d not in ("vault", ".factory", "target", "work") for d in directories):
        raise BackupError("Directorios no válidos en la copia")
    links = manifest.get("gitLinks")
    links = [] if links is None else links
    if not isinstance(links, list) or not all(_valid_link(link, seen) for link in links):
        raise BackupError("Enlaces Git no válidos en la copia")
    described = {link["file"] for link in links}
    if (seen & {"target/.git", "target/.git/objects/info/alternates", "target/.git/commondir"}
            or any(LINK_FILE.fullmatch(f) and f not in described for f in seen)):
        raise BackupError("La copia no describe todos sus enlaces Git")
    staging, success = _staging(dest), False
    try:
        for directory in directories:
            os.makedirs(os.path.join(staging, directory), exist_ok=True)
        for entry in manifest["entries"]:
            target = os.path.join(staging, *entry["ruta"].split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            copy_file(os.path.join(backup, *entry["ruta"].split("/")), target)
            if sha256(target) != entry["sha256"]:
                raise BackupError("La copia cambió durante la restauración")
        for link in links:
            if not os.path.exists(os.path.join(staging, *link["target"].split("/"))):
                raise BackupError("Falta el destino de un enlace Git")
            _rewrite(os.path.join(staging, *link["file"].split("/")),
                     f"{link['prefix']}{os.path.join(dest, *link['target'].split('/'))}\n")
        state_file = os.path.join(staging, ".factory", "state.json")
        if os.path.exists(state_file):
            state = _read_state(state_file)
            vault, home, alias = (manifest.get("sourceVault"), manifest.get("sourceHome"),
                                  manifest.get("sourceHomeAlias"))
            for key in ("task", "worktree"):
                value = state.get(key)
                if not isinstance(value, str) or not os.path.isabs(value):
                    continue
                if vault and inside(vault, value):
                    state[key] = os.path.join(dest, "vault", os.path.relpath(value, vault))
                elif home and inside(home, value):
                    state[key] = os.path.join(dest, os.path.relpath(value, home))
                elif isinstance(alias, str) and os.path.isabs(alias) and inside(alias, value):
                    state[key] = os.path.join(dest, os.path.relpath(value, alias))
                else:
                    raise BackupError(f"El estado contiene una ruta externa no recuperable: {key}")
                state[key] = os.path.normpath(state[key])
            _rewrite(state_file, json.dumps(state, indent=2, ensure_ascii=False))
        rename_with_retry(staging, dest)
        success = True
        return dict(destination=dest, files=len(manifest["entries"]), registerManually=True)
    finally:
        if not success:
            shutil.rmtree(staging, ignore_errors=True)


USAGE = "Uso: python -m factory_core.project_backup inspect PROYECTO | backup|restore ORIGEN DESTINO --offline"


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(args) == 2 and args[0] == "inspect":
            report = inspect_project_git(args[1])
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 0 if report["compatible"] else 2
        if len(args) != 4 or args[0] not in ("backup", "restore") or args[3] != "--offline":
            raise BackupError(USAGE)
        action = backup_project if args[0] == "backup" else restore_project
        print(json.dumps(action(args[1], args[2], offline=True), indent=2, ensure_ascii=False))
        return 0
    except (BackupError, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
