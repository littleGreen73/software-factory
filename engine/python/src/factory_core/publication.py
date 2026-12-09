import json
import os
import re
import subprocess

from .repository import Repository, RepositoryError


class PublicationError(RuntimeError):
    pass


GITHUB_REMOTE = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?"
)
DEFAULT_BODY = ("Tarea {task}. Riesgo alto: requiere revision humana. Tests del motor en verde. "
                "No fusionar sin revisar.")


def gh_executable() -> str:
    # FACTORY_GH_BIN mirrors the legacy test hook; production resolves gh from PATH.
    return os.environ.get("FACTORY_GH_BIN") or "gh"


def run_gh(args: list[str], cwd, timeout: int = 120) -> subprocess.CompletedProcess:
    try:
        return subprocess.run([gh_executable(), *args], cwd=cwd, capture_output=True,
                              timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise PublicationError("gh no disponible o timeout; se conserva la rama") from None


def gh_output(result: subprocess.CompletedProcess) -> str:
    text = b"".join(part or b"" for part in (result.stdout, result.stderr))
    return text.decode("utf-8", "replace").strip()[:2000]


def github_slug(url: str) -> str | None:
    match = GITHUB_REMOTE.fullmatch(url or "")
    return match[1] if match else None


def remote_url(repo: Repository, remote: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", remote):
        raise PublicationError("Nombre de remoto no valido")
    try:
        url = repo.git("remote", "get-url", remote).strip()
        push_url = repo.git("remote", "get-url", "--push", remote).strip()
    except RepositoryError:
        raise PublicationError(f"El repo no tiene el remoto '{remote}'") from None
    if not url:
        raise PublicationError(f"El repo no tiene el remoto '{remote}'")
    if push_url != url:
        raise PublicationError("El destino de push difiere del remoto; requiere revision")
    return url


def publish_review(repo: Repository, task: str, base: str, remote: str, draft: bool,
                   approved_head: str, title: str | None = None, body: str | None = None) -> str:
    branch = repo.task_branch(task)
    if not re.fullmatch(r"[a-f0-9]{40,64}", approved_head):
        raise PublicationError("Falta HEAD inmutable aprobado por la puerta de tests")
    url = remote_url(repo, remote)
    full_name = github_slug(url)
    if not full_name:
        raise PublicationError("Publicacion automatica solo admite un remoto GitHub reconocido")

    def gh(*args: str) -> str:
        result = run_gh(list(args), repo.path)
        if result.returncode:
            raise PublicationError(f"La rama se empujó, pero gh pr {args[1]} falló: {gh_output(result)}")
        return result.stdout.decode("utf-8")

    # Fast-forward only; no ref/config/remote rewriting or automatic merge.
    try:
        repo.git("push", "--porcelain", remote, f"{approved_head}:refs/heads/{branch}")
    except RepositoryError as error:
        raise PublicationError(f"No se pudo empujar la rama: {error}") from None
    try:
        existing = json.loads(gh("pr", "list", "--repo", full_name, "--head", branch,
                                 "--base", base, "--state", "open", "--json", "url"))
    except json.JSONDecodeError:
        raise PublicationError("gh no devolvio una lista verificable") from None
    expected = f"https://github.com/{full_name}/pull/"
    if isinstance(existing, list) and len(existing) == 1 and isinstance(existing[0], dict):
        url = existing[0].get("url", "")
    elif existing == []:
        args = ["pr", "create", "--repo", full_name, "--base", base, "--head", branch,
                "--title", title or f"factory {task}", "--body", body or DEFAULT_BODY.format(task=task)]
        if draft:
            args.append("--draft")
        lines = [line.strip() for line in gh(*args).splitlines() if line.strip().startswith("https://")]
        url = lines[-1] if lines else ""
    else:
        raise PublicationError("Lista de PR ambigua; requiere revision")
    if not isinstance(url, str) or not re.fullmatch(re.escape(expected) + r"\d+", url):
        raise PublicationError("No se pudo verificar la URL del PR")
    return url
