"""Publicacion de tareas hechas por la factory (port de publish.ps1).

Empuja las ramas factory/T-xxx de las tareas hechas y abre un PR por tarea, apilado sobre el
anterior cuando depende de el. Sin ``publish=True`` solo simula. Nunca fusiona, nunca fuerza el
push y nunca toca la rama principal; con AutoMergeBajo solo pide el auto-merge de GitHub.
"""
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .issue_reference import task_issue_reference, task_title
from .publication import PublicationError, github_slug, gh_output, remote_url, run_gh
from .repository import Repository, RepositoryError
from .selection import TASKS


@dataclass
class Candidate:
    id: str
    branch: str
    ahead: int
    text: str


@dataclass
class PublishReport:
    lines: list[str] = field(default_factory=list)
    published: list[str] = field(default_factory=list)
    prs: dict[str, str] = field(default_factory=dict)

    def say(self, line: str):
        self.lines.append(line)

    @property
    def output(self) -> str:
        return "\n".join(self.lines) + "\n"


def _risk_from_log(log_text: str, task: str) -> str:
    """Riesgo con el que la factory cerro la tarea (ultima entrada); sin dato se trata como alto."""
    risk = "alto"
    header = re.compile(r"(?m)^#### \[[^\]]*\] - " + re.escape(task) + r"(?!\d)[^\r\n]*$")
    for match in header.finditer(log_text):
        following = log_text[match.end():]
        end = re.search(r"(?m)^#### ", following)
        block = following[:end.start()] if end else following
        found = re.search(r"(?i)riesgo:?\s+(\w+)", block)
        if found:
            risk = found[1].lower()
    return risk


def publish_tasks(target: Path, vault: Path, factory_dir: Path, config, publish: bool = False,
                  repository: Repository | None = None) -> PublishReport:
    repo = repository or Repository(target)
    remote = getattr(config, "PrRemote", "origin") or "origin"
    base_branch = getattr(config, "BaseBranch", "main") or "main"
    auto_low = bool(getattr(config, "AutoMergeBajo", False))
    report = PublishReport()

    url = remote_url(repo, remote)
    slug = github_slug(url)
    if not slug:
        raise PublicationError(
            f"El remoto '{remote}' apunta a {url}, que no es GitHub. Cámbialo con: "
            f'git -C "{target}" remote set-url {remote} https://github.com/<dueño>/<repo>.git'
        )
    repo_arg = ["--repo", slug]
    os.environ.setdefault("GIT_TERMINAL_PROMPT", "0")
    repo.git("fetch", remote)
    report.say(f"{'PUBLICANDO' if publish else 'SIMULACIÓN (no se escribe nada)'} · remoto {remote} = {url}"
               f" · base {base_branch}")

    def git_ok(*args: str) -> bool:
        try:
            repo.git(*args)
            return True
        except RepositoryError:
            return False

    def ahead(branch: str) -> int:
        return int(repo.git("rev-list", "--count", f"{remote}/{base_branch}..{branch}").strip())

    candidates = []
    done = vault / TASKS / "done"
    for path in sorted(done.glob("T-*.md")) if done.is_dir() else []:
        text = path.read_text(encoding="utf-8-sig")
        if re.search(r"(?im)^cierre:\s*manual", text) or re.search(r"(?im)^stub:\s*true", text):
            continue
        found = re.search(r"(?im)^id:\s*(T-\d+)", text)
        task = found[1] if found else re.sub(r"^(T-\d+).*", r"\1", path.stem)
        branch = f"factory/{task}"
        if not git_ok("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"):
            report.say(f"Omitida {task}: no hay rama {branch} en el repo de trabajo")
            continue
        count = ahead(branch)
        if count == 0:
            report.say(f"Omitida {task}: la rama no añade nada a {base_branch}")
            continue
        candidates.append(Candidate(task, branch, count, text))
    candidates.sort(key=lambda candidate: candidate.ahead)
    if not candidates:
        report.say("No hay tareas hechas por la factory pendientes de publicar.")
        return report

    def gh_json(*args: str):
        result = run_gh(list(args), target)
        if result.returncode or not result.stdout.strip():
            return None
        try:
            return json.loads(result.stdout.decode("utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

    listed = gh_json("pr", "list", *repo_arg, "--state", "open", "--json", "headRefName") or []
    open_heads = [item.get("headRefName") for item in listed if isinstance(item, dict)]
    usage = factory_dir / "usage.jsonl"
    log_path = vault / "03_Arquitectura_y_Codigo" / "BITACORA.md"
    log_text = log_path.read_text(encoding="utf-8-sig") if log_path.is_file() else ""

    for candidate in candidates:
        task = candidate.id
        existing = gh_json("pr", "list", *repo_arg, "--state", "all", "--head", candidate.branch,
                           "--json", "number,url,state") or []
        if isinstance(existing, list) and existing and isinstance(existing[0], dict):
            pr = existing[0]
            report.say(f"Omitida {task}: ya tiene el PR #{pr.get('number')} "
                       f"({str(pr.get('state', '')).lower()}) {pr.get('url')}")
            continue

        # Stacked base: the closest published branch that is an ancestor of this one.
        base, best = base_branch, 0
        for other in [*open_heads, *report.published]:
            if not other or other == candidate.branch:
                continue
            if not git_ok("rev-parse", "--verify", "--quiet", f"refs/heads/{other}"):
                continue
            if not git_ok("merge-base", "--is-ancestor", other, candidate.branch):
                continue
            count = ahead(other)
            if best < count < candidate.ahead:
                base, best = other, count

        risk = _risk_from_log(log_text, task)
        auto = auto_low and risk == "bajo"
        mode = "listo, auto-merge" if auto else "borrador"
        title = task_title(candidate.text, task)
        found = re.search(r"(?im)^spec:\s*(SPEC-\d+)", candidate.text)
        spec = found[1] if found else "escrita por la factory"
        issue = task_issue_reference(candidate.text, slug)
        if not issue:
            issues = gh_json("issue", "list", *repo_arg, "--state", "all", "--search", f"{task} in:title",
                             "--json", "number,title") or []
            match = next((item for item in issues if isinstance(item, dict)
                          and re.match(r"^\[" + re.escape(task) + r"\]", str(item.get("title", "")))), None)
            if match:
                issue = f"#{match['number']}"
        cost, calls = 0.0, 0
        if usage.is_file():
            for line in usage.read_text(encoding="utf-8-sig").splitlines():
                if f'"task":"{task}"' in line:
                    try:
                        cost += float(json.loads(line.lstrip("﻿")).get("costUSD") or 0)
                        calls += 1
                    except (ValueError, AttributeError):
                        pass
        closes = f" (Closes {issue})" if issue else ""

        if not publish:
            report.say(f"Se publicaría {task}: rama {candidate.branch} → PR "
                       f"{'listo con auto-merge' if auto else 'en borrador'} sobre {base}{closes}")
            report.published.append(candidate.branch)
            continue

        try:
            repo.git("push", remote, candidate.branch)
        except RepositoryError as error:
            report.say(f"ERROR {task}: no se pudo empujar {candidate.branch}: {error}")
            continue
        report.say(f"Rama {candidate.branch} empujada")
        body = (f"Generado por la Software Factory (tarea **{task}**). "
                "**Requiere revisión humana antes de fusionar.**\n\n"
                f"- **Tarea:** {title}\n- **Spec:** {spec}\n"
                f"- **Riesgo:** {risk} · revisión del reviewer OK · tests en verde antes de cerrar\n"
                f"- **Coste de agentes:** {calls} llamada(s) · ${cost:,.2f} de lista "
                "(con suscripción es una medida relativa)\n"
                f"- **Rama:** `{candidate.branch}`, construida en un worktree aislado por el builder "
                "y revisada por el reviewer.\n")
        if base != base_branch:
            body += (f"\n**Apilado:** este PR se basa en `{base}`; fusiona primero el anterior "
                     f"(al borrar su rama GitHub reapunta este a `{base_branch}`).\n")
        if issue:
            body += f"\nCloses {issue}\n"
        handle, body_file = tempfile.mkstemp(prefix=f"factory-pr-{task}-", suffix=".md")
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
                stream.write(body)
            args = ["pr", "create", *repo_arg, *([] if auto else ["--draft"]), "--base", base,
                    "--head", candidate.branch, "--title", f"factory {task}: {title}", "--body-file", body_file]
            result = run_gh(args, target)
            if result.returncode:
                report.say(f"ERROR {task}: la rama se empujó pero gh pr create falló: {gh_output(result)}")
                continue
            urls = [line.strip() for line in result.stdout.decode("utf-8", "replace").splitlines()
                    if re.match(r"^https://\S+", line.strip())]
            pr_url = urls[-1] if urls else ""
            extra = f", Closes {issue}" if issue else ""
            report.say(f"PR {task} → {pr_url} ({mode}, base {base}{extra})")
            report.prs[task] = pr_url
            if auto:
                merged = run_gh(["pr", "merge", pr_url, "--auto", "--squash"], target)
                if merged.returncode == 0:
                    report.say(f"Auto-merge activado en {task}: GitHub lo fusionará cuando pasen "
                               "los checks obligatorios")
                else:
                    report.say(f"Aviso {task}: el PR queda abierto sin auto-merge ({gh_output(merged)}). "
                               "Activa la protección de la rama (check obligatorio) o fusiónalo a mano")
            report.published.append(candidate.branch)
        finally:
            Path(body_file).unlink(missing_ok=True)
    report.say(f"Fin: {len(report.published)} tarea(s) {'publicadas' if publish else 'para publicar'}.")
    return report
