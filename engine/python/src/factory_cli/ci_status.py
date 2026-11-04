import json
import re
import subprocess


_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_IN_PROGRESS = {"EXPECTED", "PENDING", "QUEUED", "IN_PROGRESS", "REQUESTED"}
_SUCCESS = {"SUCCESS", "SUCCEEDED", "SKIPPED", "NEUTRAL"}


class CIStatusError(ValueError):
    pass


def read_ci_status(repository: str, pull_request: int) -> dict:
    if not _REPO.fullmatch(repository) or any(part in {".", ".."} for part in repository.split("/")) \
            or pull_request < 1:
        raise CIStatusError("Repositorio o numero de PR no valido")
    try:
        result = subprocess.run(
            ["gh", "pr", "view", str(pull_request), "--repo", repository,
             "--json", "statusCheckRollup"],
            capture_output=True, timeout=30, check=False,
        )
    except FileNotFoundError:
        raise CIStatusError("GitHub CLI 'gh' no esta instalado") from None
    except subprocess.TimeoutExpired:
        raise CIStatusError("La consulta de checks supero 30 segundos") from None
    if result.returncode:
        raise CIStatusError("No se pudo consultar el estado del PR con GitHub CLI")
    if len(result.stdout) > 1_000_000:
        raise CIStatusError("La respuesta de checks es demasiado grande")
    try:
        response = json.loads(result.stdout)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise CIStatusError("GitHub CLI devolvio JSON no valido") from None
    if not isinstance(response, dict) or "statusCheckRollup" not in response:
        raise CIStatusError("GitHub CLI devolvio un resumen de checks incompleto")
    raw_checks = response["statusCheckRollup"]
    raw_checks = [] if raw_checks is None else raw_checks
    if not isinstance(raw_checks, list) or len(raw_checks) > 500:
        raise CIStatusError("GitHub CLI devolvio un resumen de checks no valido")
    checks = []
    for item in raw_checks:
        if not isinstance(item, dict):
            raise CIStatusError("GitHub CLI devolvio un check no valido")
        name = item.get("name") or item.get("context")
        status = item.get("status") or item.get("state") or ""
        conclusion = item.get("conclusion") or item.get("state") or ""
        if (not isinstance(name, str) or not name.strip() or not isinstance(status, str)
                or not isinstance(conclusion, str) or len(status) > 80 or len(conclusion) > 80):
            raise CIStatusError("GitHub CLI devolvio campos de check no validos")
        checks.append({"name": name[:200], "status": status, "conclusion": conclusion})
    normalized = [str(check["conclusion"] or check["status"]).upper() for check in checks]
    if not checks:
        summary = "sin_checks"
    elif any(value in _IN_PROGRESS for value in normalized):
        summary = "en_curso"
    elif all(value in _SUCCESS for value in normalized):
        summary = "correcto"
    else:
        summary = "fallido"
    return {"repository": repository, "pullRequest": pull_request,
            "status": summary, "checks": checks}
