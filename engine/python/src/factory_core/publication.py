import json
import re
import subprocess

from .repository import Repository


class PublicationError(RuntimeError):
    pass


def publish_review(repo: Repository, task: str, base: str, remote: str, draft: bool,
                   approved_head: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", remote):
        raise PublicationError("Nombre de remoto no valido")
    branch = repo.task_branch(task)
    if not re.fullmatch(r"[a-f0-9]{40,64}", approved_head):
        raise PublicationError("Falta HEAD inmutable aprobado por la puerta de tests")
    url = repo.git("remote", "get-url", remote).strip()
    push_url = repo.git("remote", "get-url", "--push", remote).strip()
    if push_url != url:
        raise PublicationError("El destino de push difiere del remoto; requiere revision")
    match = re.fullmatch(
        r"(?:https://github\.com/|git@github\.com:)([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?",
        url,
    )
    if not match:
        raise PublicationError("Publicacion automatica solo admite un remoto GitHub reconocido")
    full_name = match[1]

    def gh(*args: str) -> str:
        try:
            result = subprocess.run(["gh", *args], cwd=repo.path, capture_output=True,
                                    timeout=120, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise PublicationError("gh no disponible o timeout; se conserva la rama") from None
        if result.returncode:
            raise PublicationError("gh fallo; se conserva la rama y no se certifica un PR")
        return result.stdout.decode("utf-8")

    # Fast-forward only; no ref/config/remote rewriting or automatic merge.
    repo.git("push", "--porcelain", remote, f"{approved_head}:refs/heads/{branch}")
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
                "--title", f"factory {task}", "--body",
                f"Tarea {task}. Riesgo alto: requiere revision humana. Tests del motor en verde. "
                "No fusionar sin revisar."]
        if draft:
            args.append("--draft")
        url = gh(*args).strip()
    else:
        raise PublicationError("Lista de PR ambigua; requiere revision")
    if not isinstance(url, str) or not re.fullmatch(re.escape(expected) + r"\d+", url):
        raise PublicationError("No se pudo verificar la URL del PR")
    return url
