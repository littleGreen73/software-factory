"""Referencias de cierre de issues de GitHub (port de issue-reference.ps1)."""
import re

_FIELD = re.compile(r"(?m)^issue:[ \t]*(\S+)[ \t]*\r?$", re.I)
_URL = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/issues/([1-9]\d*)", re.I)


class IssueReferenceError(ValueError):
    pass


def task_issue_reference(text: str, repository: str = "") -> str | None:
    """Devuelve '#N' si la issue es del repositorio dado y 'owner/repo#N' en otro caso."""
    match = _FIELD.search(text or "")
    if not match:
        return None
    url = _URL.fullmatch(match[1])
    if not url:
        raise IssueReferenceError(
            "El campo issue debe ser una URL completa de una issue de GitHub; "
            "revisa el enlace antes de publicar."
        )
    slug, number = f"{url[1]}/{url[2]}", url[3]
    if repository and slug.casefold() == repository.casefold():
        return f"#{number}"
    return f"{slug}#{number}"


def task_issue_url(text: str) -> str | None:
    match = re.search(r"(?m)^issue:[ \t]*(https://github\.com/\S+)", text or "", re.I)
    return match[1] if match else None


def task_title(text: str, default: str) -> str:
    match = re.search(r'(?m)^titulo:[ \t]*"?(.+?)"?[ \t]*\r?$', text or "", re.I)
    return re.sub(r"[\r\n]+", " ", match[1]).strip() if match else default
