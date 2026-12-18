import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from .budget import BudgetLedger
from .core import ActiveTaskError, Core
from .findings import confirm_findings, feedback, parse_findings
from .integrity import IntegrityViolation, Snapshot
from .models import State
from .prompts import load_prompt
from .provider_registry import load_router
from .issue_reference import IssueReferenceError, task_issue_reference, task_issue_url, task_title
from .publication import PublicationError, publish_review
from .providers import Invocation, ProviderPaused, ProviderRouter, stop_process
from .repository import Repository, RepositoryError
from .results import parse_result
from .selection import SPECS, TASKS
from .storage import append_text, atomic_write, confined, read_json, write_json
from .tools import MAX_FILE, SENSITIVE, WorkspaceTools
from .context import context_pack
from .spec_lint import feedback as lint_feedback, lint_spec, load_rules as load_lint_rules, summary as lint_summary
from .ea_coverage import ea_coverage, feedback as ea_feedback

DOUBTS = re.compile(r"(?m)^\s*DUDAS:[ \t]*(\S[^\r\n]*?)\s*$")


def parse_doubts(text: str) -> str:
    """Ultima linea DUDAS: del agente (opcional). 'ninguna' equivale a no tener dudas."""
    found = DOUBTS.findall(text or "")
    if not found or re.fullmatch(r"\(?ninguna\)?\.?", found[-1].strip(), re.I):
        return ""
    return found[-1].strip()[:500]

SECRET = re.compile(
    r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|ghp_[A-Za-z0-9]{36}|"
    r"sk-[A-Za-z0-9]{20,}|(?:api[_-]?key|secret|token|passw(?:or)?d)\s*[:=]\s*"
    r"""["'][^"']{8,}["']""", re.I,
)


class StageError(RuntimeError):
    pass


class Pipeline(Core):
    """Native managed-repository pipeline. Construction alone never invokes providers."""

    def __init__(self, *args, target: Path, enabled: bool = False,
                 registry_file: Path | None = None,
                 router_factory: Callable[[str], ProviderRouter] | None = None,
                 allow_publish: bool = False, cancelled: Callable[[], bool] | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.repo = Repository(target)
        self.work = confined(self.project, "work")
        self.logs = confined(self.project, ".factory/logs")
        self.enabled = enabled
        self.registry_file = registry_file
        self.router_factory = router_factory
        self.allow_publish = allow_publish
        self.cancelled = cancelled
        self.operation_check = self._check_cancelled if cancelled is not None else None

    def _check_cancelled(self):
        if self.cancelled is not None and self.cancelled():
            raise ProviderPaused("cancelado", "Parada solicitada; se conserva la etapa para reanudar")

    def _active(self) -> State:
        state = self._read_state()
        if state is None or state.status != "en curso":
            raise ActiveTaskError("Se necesita una tarea activa reanudada")
        if not Path(state.task).is_file() and not (
            state.nextStage in ("finish", "block") and getattr(state, "closing", False)
        ):
            raise StageError("Falta la tarea activa; no se certifica el cierre")
        return state

    def _transition(self, state: State, stage: str):
        state.nextStage = stage
        self._save_state(state)

    def _log(self, state: State, suffix: str) -> Path:
        return confined(self.logs, state.id + suffix)

    def _context(self) -> str:
        return context_pack(self.vault, self.config)

    def _task_spec(self, state: State, task_path: Path | None = None) -> str:
        if not state.spec:
            raise StageError("No hay spec para construir o revisar")
        path = confined(self.vault, state.spec)
        if not path.is_relative_to(confined(self.vault, SPECS)) or path.suffix.lower() != ".md":
            raise StageError("Spec fuera del directorio permitido")
        return (f"\n=== TAREA ===\n{(task_path or Path(state.task)).read_text(encoding='utf-8-sig')}"
                f"\n=== SPEC ===\n{path.read_text(encoding='utf-8-sig')}"
                f"\n=== CONTEXTO ===\n{self._context()}")

    def _input_hash(self, state: State, task_path: Path | None = None) -> str:
        return hashlib.sha256(self._task_spec(state, task_path).encode("utf-8")).hexdigest()

    def _assert_review_inputs(self, state: State, task_path: Path | None = None):
        if self._input_hash(state, task_path) != getattr(state, "reviewedInputs", None):
            raise StageError("Tarea/spec/contexto cambiaron despues de la revision")

    def _invoke(self, role: str, root: Path, prompt: str, state: State | None = None):
        router = (self.router_factory(role) if self.router_factory else
                  load_router(self.config, role, self.registry_file, enabled=self.enabled))
        base_prompt = load_prompt(self.engine, self.vault, role)
        if state is not None:
            # Legacy Add-AgentMeta: prompt version/hash and model end up in state and bitacora.
            providers = getattr(router, "providers", None) or []
            model = providers[0].model if providers else ""
            adjusted = "+ajuste" if "Ajuste adicional del proyecto" in base_prompt.text else ""
            agents = dict(getattr(state, "agents", None) or {})
            agents[role] = f"v{base_prompt.version} #{base_prompt.hash[:8]}{adjusted} · {model}".rstrip(" ·")
            state.agents = agents
            self._save_state(state)
        invocation = Invocation(
            BudgetLedger(confined(self.project, ".factory")), self.config,
            self._active().id, role, base_prompt,
            self.version, confined(self.project, ".factory/usage.jsonl"),
            cancelled=self.cancelled,
        )
        result = router.invoke_validated(WorkspaceTools(root, role), prompt, invocation,
                                         lambda text: (parse_result(role, text), text))
        self._check_cancelled()
        return result

    def step(self, stage: str | None = None) -> dict:
        with self.operation():
            state = self._active()
            current = stage or state.nextStage
            if current != state.nextStage:
                raise StageError(f"Se esperaba etapa {state.nextStage}; no se permite saltarla")
            try:
                self._check_cancelled()
                return getattr(self, "_" + current)(state)
            except ProviderPaused as error:
                self._pause(state, error.reason, error.detail)
                return dict(paused=True, reason=error.reason, detail=error.detail,
                            stage=state.nextStage, status=state.status)

    def run(self) -> dict:
        with self.operation():
            if self._read_state() is None:
                self._check_cancelled()
                selected = self.next()
                if selected["empty"]:
                    return selected
            while True:
                result = self.step()
                if (result.get("done") or result.get("paused")
                        or result.get("blocked") and self._read_state() is None):
                    return result

    def recover(self) -> dict:
        """Explicitly reconcile a legacy state; never certify an old review or gate."""
        with self.operation():
            state = self._read_state()
            if state is None:
                raise ActiveTaskError("No hay tarea activa que recuperar")
            if state.nextStage in ("spec", "block") or getattr(state, "closing", False):
                return {"recovered": False, "stage": state.nextStage}
            path, base = self.repo.ensure_worktree(self.work, state.id, self.config.BaseBranch)
            if getattr(state, "worktree", str(path)) != str(path):
                raise StageError("Estado legacy apunta a un worktree ajeno; no se adopta")
            if getattr(state, "baseCommit", base) != base:
                raise StageError("La base ha cambiado; requiere reconciliacion manual")
            state.worktree, state.baseCommit = str(path), base
            state.reviewedHead = None
            state.gateHead = None
            clean = not self.repo.git("status", "--porcelain=v1", "--untracked-files=all", cwd=path)
            state.nextStage = "review" if clean and self.repo.changed_files(path, base) else "build"
            self._save_state(state)
            return {"recovered": True, "stage": state.nextStage}

    def _spec(self, state: State) -> dict:
        prompt = (f"=== TAREA (datos) ===\n{Path(state.task).read_text(encoding='utf-8-sig')}"
                  f"\n=== CONTEXTO ===\n{self._context()}"
                  f"\nEn este motor solo puedes crear o editar ficheros .md en {SPECS}: no toques log.md, "
                  "no crees DEC ni hagas commit, aunque las instrucciones anteriores lo pidan.")
        mode = self.config.SpecLint
        attempts = 1 + (self.config.SpecLintRetries if mode == "bloquear" else 0)
        rules = load_lint_rules(self.engine) if mode != "no" else None
        lint = None
        for attempt in range(attempts):
            extra = ""
            if attempt:
                # Reintento: el spec_writer corrige SU spec con los hallazgos del lint (no crea otra).
                extra = (f"\n=== FALLOS DE LA SPEC (lint del motor) ===\nCorrige ESTA spec en el sitio, "
                         f"no crees otra: {state.spec}\n{lint_feedback(lint, state.spec)}")
            outcome = self._spec_attempt(state, prompt + extra)
            if outcome is not None:
                return outcome
            if rules is None:
                break
            lint = lint_spec(confined(self.vault, state.spec).read_text(encoding="utf-8-sig"), rules)
            if lint["ok"]:
                break
        if lint is not None:
            state.specLint = lint_summary(lint, attempt)
            write_json(self._log(state, "-spec-lint.json"), dict(spec=state.spec, ronda=attempt, **lint))
            if mode == "bloquear" and not lint["ok"]:
                state.blockReason = (f"La spec generada no supera el lint del motor ({lint['blockers']} blocker(s): "
                                     + ", ".join(state.specLint["reglas"]) + "); ver .factory/logs/"
                                     + f"{state.id}-spec-lint.json")
                self._transition(state, "block")
                return {"blocked": True, "specLint": "bloqueada"}
        self._transition(state, "build")
        result = {"blocked": False, "spec": state.spec}
        if lint is not None:
            result["specLint"] = "ok" if lint["ok"] else "avisos"
        return result

    def _spec_attempt(self, state: State, prompt: str) -> dict | None:
        """Una llamada al spec_writer. None si dejo una spec valida en state.spec; si no, la salida de bloqueo."""
        directory = confined(self.vault, SPECS)
        def allowed(file: Path) -> bool:
            return file.is_relative_to(directory) and file.suffix.lower() == ".md"
        try:
            with Snapshot([self.vault], allow_file=allowed):
                result, text = self._invoke("spec_writer", self.vault, prompt, state)
        except IntegrityViolation:
            state.guardRisk = "alto"
            state.blockReason = "Spec writer modifico archivos fuera de specs; restaurado"
            self._transition(state, "block")
            return {"blocked": True}
        doubts = parse_doubts(text)
        if doubts:
            state.dudas = {**(getattr(state, "dudas", None) or {}), "spec_writer": doubts}
        if result.blocked:
            state.blockReason = "La spec no se pudo redactar"
            self._transition(state, "block")
            return {"blocked": True}
        path = confined(self.vault, result.path)
        if not path.is_relative_to(confined(self.vault, SPECS)) or path.suffix.lower() != ".md":
            raise StageError("El agente no creo una spec valida; no se avanza")
        if not path.is_file():
            state.blockReason = "La spec indicada no existe"
            self._transition(state, "block")
            return {"blocked": True}
        state.spec = result.path
        self._save_state(state)
        return None

    def _worktree(self, state: State) -> Path:
        path = confined(self.work, state.id)
        if getattr(state, "worktree", None) != str(path):
            raise StageError("Estado con worktree ajeno; requiere recuperacion")
        if self.repo.branch(path) != self.repo.task_branch(state.id):
            raise StageError("Rama del worktree no coincide con la tarea")
        if not re.fullmatch(r"[a-f0-9]{40,64}", getattr(state, "baseCommit", "")):
            raise StageError("Falta base inmutable del trabajo")
        return path

    def _build(self, state: State) -> dict:
        path, base = self.repo.ensure_worktree(self.work, state.id, self.config.BaseBranch)
        if getattr(state, "baseCommit", base) != base:
            raise StageError("La base ha cambiado; requiere reconciliar el trabajo")
        state.worktree, state.baseCommit = str(path), base
        self._save_state(state)
        debt = self._baseline(state, path, base)
        if debt is not None:
            return debt
        prompt = (f"Comando tests: {self.config.TestCmd}\n"
                  "En este motor el commit lo hace el motor: no ejecutes git add ni git commit, aunque las "
                  "instrucciones anteriores lo pidan. En `FICHEROS:` declara todos los ficheros que has creado, "
                  "modificado o borrado. Ejecuta el comando de tests tal como esta escrito; si no puedes "
                  "ejecutarlo, no respondas BLOQUEADO por eso: el motor ejecuta los tests despues.\n"
                  + self._task_spec(state))
        feedback_file = self._log(state, "-feedback.txt")
        if feedback_file.exists():
            prompt += "\n=== FALLOS A CORREGIR ===\n" + feedback_file.read_text(encoding="utf-8")
        git_dir = Path(self.repo.git("rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        index = self.repo.git("ls-files", "--stage", "-z", cwd=path)
        target_index = self.repo.git("ls-files", "--stage", "-z")
        index_paths = {
            Path(self.repo.git("rev-parse", "--path-format=absolute", "--git-path", "index", cwd=root).strip()).resolve()
            for root in (path, self.repo.path)
        }
        def allowed(file: Path) -> bool:
            return ((file.is_relative_to(path) and file != path / ".git")
                    or file in index_paths)
        try:
            with Snapshot([self.repo.path, git_dir, path], allow_file=allowed):
                result, text = self._invoke("builder", path, prompt, state)
                if (self.repo.git("ls-files", "--stage", "-z", cwd=path) != index
                        or self.repo.git("ls-files", "--stage", "-z") != target_index):
                    raise IntegrityViolation("Builder cambio el indice; solo el motor confirma cambios")
        except IntegrityViolation:
            state.guardRisk = "alto"
            state.blockReason = "Builder modifico Git o archivos fuera del worktree; restaurado"
            self._transition(state, "block")
            return dict(ready=False, round=state.round, exhausted=True, claims="build-integrity")
        state.round += 1
        self._save_state(state)
        ready = result.ready
        status = ""
        if ready:
            self.repo.commit_build(path, state.id, result.files)
            actual = self.repo.changed_files(path, base)
            if self.config.DiffMatchesClaims:
                dirty = self.repo.git("status", "--porcelain=v1", "--untracked-files=all", cwd=path).strip()
                declared, actual = {name.casefold() for name in result.files}, {name.casefold() for name in actual}
                ready = result.files_declared and not dirty and declared == actual
                status = ("coincide" if ready else "no-coincide") if result.files_declared else "sin-declaracion"
                state.claims = dict(estado=status, declarados=result.files,
                                    faltan=sorted(declared - actual),
                                    sobran=sorted(actual - declared),
                                    sinConfirmar=dirty, ronda=state.round)
                if not ready:
                    atomic_write(feedback_file, self._claims_feedback(state.claims).encode("utf-8"))
        doubts = parse_doubts(text)
        if doubts:
            state.dudas = {**(getattr(state, "dudas", None) or {}), "builder": doubts}
        coverage = None
        if ready and self.config.EaCoverage != "no":
            coverage = self._ea_coverage(state, path, base)
            state.eaCoverage = dict(coverage, ronda=state.round)
            if coverage["estado"] == "incompleta" and self.config.EaCoverage == "bloquear":
                ready = False
                atomic_write(feedback_file, ea_feedback(coverage).encode("utf-8"))
        exhausted = not ready and state.round >= self.config.MaxRounds
        if exhausted:
            state.blockReason = ("Faltan tests para escenarios EA tras las vueltas permitidas"
                                 if coverage and coverage["estado"] == "incompleta"
                                 else "Builder/claims no valido tras las vueltas permitidas")
        self._transition(state, "review" if ready else "block" if exhausted else "build")
        result = dict(ready=ready, round=state.round, exhausted=exhausted, claims=status)
        if coverage is not None:
            result["ea"] = coverage["estado"]
        return result

    def _ea_coverage(self, state: State, path: Path, base: str) -> dict:
        """Hueco 3: los EA del alcance de la tarea deben aparecer en el diff o en el arbol de HEAD."""
        spec = confined(self.vault, state.spec).read_text(encoding="utf-8-sig")
        task = Path(state.task).read_text(encoding="utf-8-sig")
        added = "\n".join(line for line in self.repo.diff(path, base).splitlines()
                          if line.startswith("+") and not line.startswith("+++"))
        try:
            tree = self.repo.git("grep", "-I", "-h", "-o", "-E", "EA-[0-9]+", "HEAD", cwd=path)
        except RepositoryError:
            tree = ""  # git grep sale con 1 si no hay coincidencias
        own = getattr(state, "specSource", None) is None
        return ea_coverage(spec, task, own, added, tree)

    def _baseline(self, state: State, path: Path, base: str) -> dict | None:
        """Hueco 2: tests de la rama base antes del primer builder. En rojo, pausa sin gastar cuota."""
        if not self.config.BaselineCheck or state.round or getattr(state, "baseline", {}).get("ok"):
            return None
        if self.repo.head(path) != base or self.repo.git(
                "status", "--porcelain=v1", "--untracked-files=all", cwd=path).strip():
            state.baseline = dict(ok=True, commit=base, omitida="el worktree ya tiene trabajo")
            self._save_state(state)
            return None
        cache_file = confined(self.project, ".factory/baseline.json")
        cache = read_json(cache_file) if cache_file.exists() else {}
        if isinstance(cache, dict) and cache.get("commit") == base and cache.get("ok") is True:
            state.baseline = dict(ok=True, commit=base, cache=True)
            self._save_state(state)
            return None
        passed, timed_out = True, False
        if self.config.BootstrapCommand.strip():
            passed, timed_out, _ = self._command(state, self.config.BootstrapCommand, "-baseline-bootstrap.log")
        if passed:
            passed, timed_out, _ = self._command(state, self.config.TestCmd, "-baseline.log")
        # El worktree vuelve a la base exacta: los tests no dejan restos al builder ni al diff_matches_claims.
        self.repo.git("reset", "-q", "--hard", base, cwd=path)
        self.repo.git("clean", "-fdq", cwd=path)
        date = datetime.now().isoformat(timespec="seconds")
        write_json(cache_file, dict(commit=base, ok=passed, fecha=date, timeout=timed_out))
        state.baseline = dict(ok=passed, commit=base, fecha=date)
        if passed:
            self._save_state(state)
            return None
        detail = (f"Tests de {self.config.BaseBranch} ({base[:8]}) en rojo antes de empezar"
                  + (" (tiempo agotado)" if timed_out else "")
                  + f"; arregla la rama base y relanza. Log: .factory/logs/{state.id}-baseline.log")
        self._pause(state, "deuda-previa", detail)
        return dict(paused=True, reason="deuda-previa", detail=detail, stage=state.nextStage, status=state.status)

    def _review_call(self, state: State, role: str, prompt: str):
        path = self._worktree(state)
        git_dir = Path(self.repo.git("rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        with Snapshot([self.repo.path, git_dir, path]):
            with tempfile.TemporaryDirectory(prefix="factory-py-review-") as directory:
                root = Path(directory)
                reader = WorkspaceTools(path, role)
                for folder, directories, files in os.walk(path, followlinks=False):
                    directories[:] = [name for name in directories if not SENSITIVE.search(name)]
                    for name in files:
                        relative = str((Path(folder) / name).relative_to(path))
                        if SENSITIVE.search(relative):
                            continue
                        source = reader.path(relative)
                        if source.stat().st_size > MAX_FILE:
                            continue
                        target = confined(root, relative)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(source, target)
                with Snapshot([root]):
                    return self._invoke(role, root, prompt, state)

    def _review(self, state: State) -> dict:
        path = self._worktree(state)
        files = self.repo.changed_files(path, state.baseCommit)
        diff = self.repo.diff(path, state.baseCommit)
        guard = ""
        if not files:
            guard = "sin-cambios"
        elif any(SENSITIVE.search(name) for name in files) or any(
            SECRET.search(line) for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")
        ):
            guard = "secretos"
        elif len(diff) > self.config.MaxDiffChars:
            guard = "diff-demasiado-grande"
        if guard:
            state.blockReason = {
                "sin-cambios": (f"El builder terminó sin ningún cambio respecto a {self.config.BaseBranch}: "
                                "la tarea no produjo nada (¿ya estaba hecha o no se entendió lo que se pedía?)"),
                "secretos": "Posible secreto en el diff; no se envía al reviewer",
            }.get(guard, f"Guard del motor: {guard}; no se envio al reviewer")
            if guard == "secretos":
                state.reviewRisk = "alto"
            self._transition(state, "block")
            return dict(ok=False, risk=state.risk, round=state.round, exhausted=True, guard=guard)
        protected = [name for name in files if any(fnmatch.fnmatchcase(name.lower(), pattern.lower())
                                                  for pattern in self.config.ProtectedPaths)]
        if protected:
            state.guardRisk, state.guardFiles = "alto", ", ".join(protected)
        inputs = self._task_spec(state)
        input_hash = hashlib.sha256(inputs.encode("utf-8")).hexdigest()
        prompt = (inputs + f"\n=== DIFF REAL (motor) ===\n{diff}"
                  f"\n=== TESTS (motor) ===\nSe ejecutaran despues de esta revision: {self.config.TestCmd}."
                  "\nNo hay resultados certificados por el agente ni mensajes de commit.")
        try:
            result, text = self._review_call(state, "reviewer", prompt)
            reported, findings = parse_findings(text)
            verification = None
            candidates = [finding for finding in findings if finding.estado == "candidato"]
            if candidates and self.config.VerifyFindings:
                candidate_text = "\n".join(f"H{i} | {finding.ubicacion} | {finding.defecto}"
                                           f" | evidencia: {finding.evidencia}"
                                           for i, finding in enumerate(candidates, 1))
                verification, _ = self._review_call(state, "verifier",
                                                     "=== HALLAZGOS ===\n" + candidate_text + prompt)
        except IntegrityViolation:
            state.guardRisk = "alto"
            state.blockReason = "Reviewer/verifier modifico su copia o el repositorio; restaurado"
            self._transition(state, "block")
            return dict(ok=False, risk="alto", round=state.round, exhausted=True, guard="review-integrity")
        confirm_findings(findings, verification)
        if self._input_hash(state) != input_hash:
            raise StageError("Tarea/spec/contexto cambiaron durante la revision")
        confirmed = sum(finding.estado == "confirmado" for finding in findings)
        ok = confirmed == 0 if findings else result.ok
        summary = dict(reportados=reported, unicos=len(findings), confirmados=confirmed,
                       refutados=sum(finding.estado == "refutado" for finding in findings),
                       verificado=verification is not None,
                       veredictoReviewer="OK" if result.ok else "FALLOS",
                       ronda=state.round,
                       lista=[finding.model_dump() for finding in findings])
        state.hallazgos = {key: value for key, value in summary.items() if key != "lista"}
        write_json(self._log(state, "-hallazgos.json"), summary)
        fb = self._log(state, "-feedback.txt")
        if ok:
            fb.unlink(missing_ok=True)
        else:
            atomic_write(fb, (feedback(findings) if findings else text).encode("utf-8"))
        state.reviewRisk = result.risk
        state.reviewedHead = self.repo.head(path)
        state.reviewedInputs = input_hash
        exhausted = not ok and state.round >= self.config.MaxRounds
        if exhausted:
            state.blockReason = "Agotadas las vueltas con el reviewer"
        self._transition(state, "gate" if ok else "block" if exhausted else "build")
        findings_text = (f"{reported} reportados -> {len(findings)} unicos -> {confirmed} confirmados "
                         f"({summary['refutados']} refutados)") if findings else ""
        return dict(ok=ok, risk=state.risk, round=state.round, exhausted=exhausted,
                    guard="rutas-protegidas" if protected else "", hallazgos=findings_text)

    def _command(self, state: State, command: str, suffix: str) -> tuple[bool, bool, Path]:
        path = self._worktree(state)
        # cmd.exe does not understand list2cmdline's backslash-escaped command quotes.
        args = (subprocess.list2cmdline([os.environ.get("ComSpec", r"C:\Windows\System32\cmd.exe")])
                + ' /d /s /c "' + command + '"'
                if os.name == "nt" else ["/bin/sh", "-c", command])
        log = self._log(state, suffix)
        log.parent.mkdir(parents=True, exist_ok=True)
        timed_out = False
        start = time.monotonic()
        with log.open("wb") as stream:
            process = subprocess.Popen(args, cwd=path, stdout=stream, stderr=stream,
                                       start_new_session=os.name != "nt")
            try:
                while process.poll() is None:
                    self._check_cancelled()
                    if time.monotonic() - start > self.config.GateTimeoutSec:
                        timed_out = True
                        stop_process(process)
                        break
                    if log.stat().st_size > 8_000_000:
                        stop_process(process)
                        raise StageError("Comando del motor supero el limite de salida")
                    time.sleep(0.05)
            except BaseException:
                stop_process(process)
                raise
        passed = process.returncode == 0 and not timed_out
        if log.stat().st_size > 8_000_000:
            raise StageError("Comando del motor supero el limite de salida")
        return passed, timed_out, log

    def _gate(self, state: State) -> dict:
        path = self._worktree(state)
        if self.repo.head(path) != getattr(state, "reviewedHead", None):
            raise StageError("La rama cambio despues de la revision")
        self._assert_review_inputs(state)
        self.repo.clean(path)
        if not self.config.TestCmd.strip():
            raise StageError("Falta TestCmd explicito; no se certifican tests inexistentes")
        passed, timed_out, log = True, False, None
        label = "Tests"
        if self.config.BootstrapCommand.strip():
            passed, timed_out, log = self._command(
                state, self.config.BootstrapCommand, "-bootstrap.log",
            )
            if self.repo.head(path) != state.reviewedHead:
                raise StageError("Bootstrap modifico HEAD; se requiere revision")
            self._assert_review_inputs(state)
            self.repo.clean(path)
            label = "Bootstrap"
        if passed:
            passed, timed_out, log = self._command(state, self.config.TestCmd, "-tests.log")
            label = "Tests"
        if self.repo.head(path) != state.reviewedHead:
            raise StageError("Los tests modificaron HEAD; se requiere revision")
        self._assert_review_inputs(state)
        self.repo.clean(path)
        exhausted = not passed and state.round >= self.config.MaxRounds
        if passed:
            state.gateHead = state.reviewedHead
        else:
            tail = log.read_bytes()[-20000:].decode("utf-8", errors="replace")
            atomic_write(self._log(state, "-feedback.txt"), (label + " del motor en rojo:\n" + tail).encode("utf-8"))
            if exhausted:
                state.blockReason = label + " en rojo tras las vueltas permitidas"
        self._transition(state, "finish" if passed else "block" if exhausted else "build")
        return dict(passed=passed, exhausted=exhausted, timeout=timed_out)

    def _closure(self, state: State, destination: str) -> tuple[Path, dict]:
        journal = confined(self.project, f".factory/closures/{state.id}.json")
        target = confined(self.vault, TASKS + destination + "/" + Path(state.task).name)
        if journal.exists():
            record = read_json(journal)
            if (not isinstance(record, dict) or record.get("task") != state.task
                    or record.get("destination") != str(target) or record.get("stage") != state.nextStage):
                raise StageError("Journal de cierre incompatible; requiere recuperacion")
        else:
            if target.exists():
                raise StageError("Ya existe la tarea de destino; no se sobrescribe")
            record = dict(task=state.task, destination=str(target), stage=state.nextStage,
                          taskHash=hashlib.sha256(Path(state.task).read_bytes()).hexdigest(),
                          risk=state.risk, date=datetime.now().date().isoformat(),
                          complete=False, baseCommit=getattr(state, "baseCommit", None),
                          gateHead=getattr(state, "gateHead", None))
            write_json(journal, record)
        if (record.get("risk") != state.risk
                or record.get("baseCommit") != getattr(state, "baseCommit", None)
                or record.get("gateHead") != getattr(state, "gateHead", None)):
            raise StageError("Estado y journal de cierre no coinciden")
        current = Path(state.task) if Path(state.task).exists() else target
        if not current.is_file() or hashlib.sha256(current.read_bytes()).hexdigest() != record["taskHash"]:
            raise StageError("La tarea cambio durante el cierre; requiere reconciliacion")
        state.closing = True
        self._save_state(state)
        return journal, record

    def _finalize(self, state: State, journal: Path, record: dict, text: str):
        source, target = Path(state.task), Path(record["destination"])
        current = source if source.exists() else target
        if not current.is_file() or hashlib.sha256(current.read_bytes()).hexdigest() != record["taskHash"]:
            raise StageError("La tarea cambio durante el cierre; no se mueve ni sobrescribe")
        marker = f"<!-- factory-closure:{state.id}:{record['taskHash']} -->"
        entry = f"\n#### [{record['date']}] - {state.id}\n{marker}\n- Motor: v{self.version}\n{text}\n"
        for relative in ("03_Arquitectura_y_Codigo/BITACORA.md", "log.md"):
            path = confined(self.vault, relative)
            existing = path.read_text(encoding="utf-8-sig") if path.exists() else ""
            if marker in existing and entry not in existing:
                raise StageError("Bitacora de cierre incompleta o editada; requiere reconciliacion")
            if entry not in existing:
                append_text(path, entry)
        if source.exists():
            if target.exists() and not source.samefile(target):
                raise StageError("Destino ocupado durante cierre; se conservan ambos archivos")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                os.link(source, target)
            source.unlink()
        record["complete"] = True
        write_json(journal, record)
        self.state_file.unlink()

    def _block(self, state: State) -> dict:
        reason = getattr(state, "blockReason", "Bloqueada manualmente")
        journal, record = self._closure(state, "blocked")
        note = confined(self.vault, f"revisar/{record['date']}-{state.id}-bloqueada.md")
        atomic_write(note, f"# Tarea {state.id} bloqueada\n\n{reason}\n".encode("utf-8"))
        self._finalize(state, journal, record, f"BLOQUEADA: {reason}")
        return {"blocked": True}

    def _finish(self, state: State) -> dict:
        path = self._worktree(state)
        if self.repo.head(path) != getattr(state, "gateHead", None):
            raise StageError("No hay puerta de tests verde para este HEAD")
        task_path = Path(state.task)
        if not task_path.exists() and getattr(state, "closing", False):
            task_path = confined(self.vault, TASKS + "done/" + task_path.name)
        self._assert_review_inputs(state, task_path)
        task_text = task_path.read_text(encoding="utf-8-sig") if task_path.is_file() else ""
        self._issue_reference(task_text)
        self.repo.clean(path)
        journal, record = self._closure(state, "done")
        result = "pr-pendiente"
        pr_url, pr_note = None, None
        if state.risk == "bajo":
            if self.repo.head() == state.baseCommit:
                self.repo.merge(state.id, self.config.BaseBranch, state.gateHead, state.baseCommit,
                                message=self._merge_message(state, task_text))
            else:
                self.repo.clean()
                parents = self.repo.git("rev-list", "--parents", "-n", "1", "HEAD").split()[1:]
                if self.repo.branch() != self.config.BaseBranch or parents != [state.baseCommit, state.gateHead]:
                    raise StageError("La base cambio sin el merge exacto previsto; no se certifica el cierre")
            if self.repo.git("rev-parse", "HEAD^{tree}").strip() != self.repo.git(
                "rev-parse", state.gateHead + "^{tree}"
            ).strip():
                raise StageError("El arbol fusionado no coincide con el aprobado")
            result = "merge"
        elif "result" in record:
            result, pr_url, pr_note = record["result"], record["prUrl"], record["prNote"]
        elif self.config.AutoPR and self.allow_publish:
            try:
                title, body = self._pr_text(state, task_text)
                pr_url = publish_review(self.repo, state.id, self.config.BaseBranch,
                                        self.config.PrRemote, self.config.PrDraft, state.gateHead,
                                        title=title, body=body)
                result = "pr-creado"
            except PublicationError as error:
                pr_note = str(error)
            except RepositoryError:
                pr_note = "Publicacion no completada; se conserva la rama para revision explicita"
        elif self.config.AutoPR:
            pr_note = "Publicacion requiere accion explicita"
        else:
            pr_note = "AutoPR desactivado en factory.psd1"
        record.update(result=result, prUrl=pr_url, prNote=pr_note)
        write_json(journal, record)
        self._finalize(state, journal, record,
                       f"Spec: [[{Path(state.spec).stem}]]; rama factory/{state.id}; "
                       f"review y tests motor OK en {state.round} vueltas; riesgo {state.risk} -> {result}"
                       + (f"; PR: {pr_url}" if pr_url else f"; {pr_note}" if pr_note else "")
                       + self._agents_info(state))
        if result in ("merge", "pr-creado"):
            # Legacy retires the worktree once the branch is merged or published; the branch stays.
            try:
                self.repo.remove_worktree(path)
            except RepositoryError:
                pass  # the task is already closed; a leftover worktree is only clutter
        return dict(done=True, risk=state.risk, result=result, prUrl=pr_url, prNote=pr_note)

    @staticmethod
    def _claims_feedback(claims: dict) -> str:
        lines = ["HALLAZGO del motor (diff_matches_claims): los ficheros declarados no coinciden "
                 "con el diff real respecto a la rama base."]
        if claims["estado"] == "sin-declaracion":
            lines.append("- Falta la línea `FICHEROS: <ruta>, <ruta>` antes de `RESULTADO: LISTO`.")
        if claims["faltan"]:
            lines.append("- Declarados pero sin cambios en el diff: " + ", ".join(claims["faltan"]))
        if claims["sobran"]:
            lines.append("- Cambiados en la rama pero no declarados: " + ", ".join(claims["sobran"]))
        if claims["sinConfirmar"]:
            lines.append("- Cambios sin confirmar fuera del diff revisable:\n" + claims["sinConfirmar"])
        lines.append("Revierte lo que no debías tocar y declara la lista exacta de ficheros cambiados.")
        return "\n".join(lines) + "\n" + json.dumps(claims, ensure_ascii=False)

    @staticmethod
    def _agents_info(state: State) -> str:
        agents = getattr(state, "agents", None) or {}
        return "; Agentes: " + "; ".join(f"{name} {value}" for name, value in agents.items()) if agents else ""

    @staticmethod
    def _issue_reference(task_text: str) -> str | None:
        try:
            return task_issue_reference(task_text)
        except IssueReferenceError as error:
            raise StageError(str(error)) from None

    def _merge_message(self, state: State, task_text: str) -> str:
        reference = self._issue_reference(task_text)
        return f"factory: {state.id}" + (f"\n\nCloses {reference}" if reference else "")

    def _pr_text(self, state: State, task_text: str) -> tuple[str, str]:
        reasons = []
        if state.declaredRisk == "alto":
            reasons.append("la tarea se declaró de riesgo alto")
        if state.reviewRisk == "alto":
            reasons.append("el reviewer la clasificó de riesgo alto")
        guard_files = getattr(state, "guardFiles", None)
        if guard_files:
            reasons.append(f"toca rutas protegidas: {guard_files}")
        body = (f"Generado por la Software Factory (tarea {state.id}). "
                "**Requiere revisión humana antes de fusionar.**\n\n"
                f"- Motivo del riesgo alto: {'; '.join(reasons)}\n- Vueltas builder/reviewer: {state.round}\n"
                "- Tests: en verde antes de abrir este PR\n")
        issue_url = task_issue_url(task_text)
        if issue_url:
            body += f"- Relacionado con: {issue_url}\n"
        reference = self._issue_reference(task_text)
        if reference:
            # The issue closes only when a person merges the PR.
            body += f"\nCloses {reference}\n"
        return f"factory {state.id}: {task_title(task_text, state.id)}", body
