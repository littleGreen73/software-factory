import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Callable, Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, TypeAdapter, ValidationError, field_validator, model_validator

from factory_p0.dpapi import unprotect
from .budget import BudgetExceeded, BudgetLedger
from .live import LiveLog
from .models import Amount, Configuration, CoreModel, CounterInt, Usage
from .prompts import Prompt
from .storage import append_text, confined
from .tools import READ_ROLES, WorkspaceTools

ProviderKind = Literal["claude", "copilot", "codex", "openai-api", "anthropic-api",
                       "gemini-api", "deepseek-api", "ollama"]
_TOKENS = TypeAdapter(CounterInt)
_COST = TypeAdapter(Amount | None)


class ProviderConfig(CoreModel):
    kind: ProviderKind
    model: str = Field(min_length=1, max_length=200)
    alias: str | None = Field(default=None, min_length=1, max_length=80)
    endpoint: str | None = None
    credential: dict | None = Field(default=None, exclude=True, repr=False)
    timeout: int = Field(default=900, ge=1, le=3600)
    executable: str | None = None
    environment: dict[str, dict] = Field(default_factory=dict, exclude=True, repr=False)

    @field_validator("environment")
    @classmethod
    def safe_environment(cls, value):
        for key in value:
            if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,80}_(?:KEY|TOKEN|BASE_URL|API_URL)", key):
                raise ValueError("Solo variables de credenciales/endpoint del proveedor")
        return value

    @field_validator("model")
    @classmethod
    def safe_model(cls, value):
        if value.startswith("-") or any(char in value for char in "\r\n\0"):
            raise ValueError("Modelo no valido")
        return value

    @model_validator(mode="after")
    def endpoint_policy(self):
        if self.endpoint:
            url = urlparse(self.endpoint)
            if not url.hostname or url.port == 0:
                raise ValueError("Endpoint sin host o con puerto no valido")
            if url.username or url.password or url.query or url.fragment:
                raise ValueError("Endpoint sin credenciales, query o fragmento")
            local = url.hostname in ("localhost", "127.0.0.1", "::1")
            if url.scheme != "https" and not (url.scheme == "http" and local):
                raise ValueError("Endpoint exige HTTPS salvo loopback")
            if self.kind == "ollama" and not local:
                raise ValueError("Ollama solo local")
        if self.executable and self.kind not in ("claude", "copilot", "codex"):
            raise ValueError("Ejecutable solo para CLI")
        return self

    def secret(self) -> SecretStr:
        if self.kind == "ollama":
            return SecretStr("ollama-local")
        if self.credential is None:
            raise ProviderPaused("auth", "Falta credencial DPAPI; no se ha llamado al proveedor")
        return SecretStr(unprotect(self.credential))

    def child_environment(self) -> dict[str, str]:
        values = dict(os.environ)
        for key, protected in self.environment.items():
            values[key] = unprotect(protected)
        return values


class ProviderPaused(RuntimeError):
    def __init__(self, reason: str, detail: str):
        self.reason = reason
        self.detail = detail
        super().__init__(detail)


class ProviderFailure(RuntimeError):
    pass


def issue(text: str, status: int | None = None) -> str | None:
    if status == 429 or re.search(
        r"usage limit|rate.?limit|quota|insufficient_quota|resource_exhausted|limit.*reset",
        text, re.I,
    ):
        return "cuota"
    if status in (401, 403) or re.search(r"not logged in|unauthorized|authentication|login required", text, re.I):
        return "auth"
    return None


@dataclass
class Invocation:
    ledger: BudgetLedger
    config: Configuration
    task: str
    role: str
    prompt: Prompt
    version: str
    usage_file: Path
    retry: bool = False
    cancelled: Callable[[], bool] | None = None
    live_file: Path | None = None

    @property
    def live(self) -> LiveLog:
        # Legacy writes live.jsonl next to usage.jsonl (.factory/).
        return LiveLog(self.live_file or self.usage_file.parent / "live.jsonl", self.role, self.task)

    def __post_init__(self):
        if self.role not in READ_ROLES:
            raise ValueError("Rol desconocido")

    def reserve(self) -> str:
        self.check_cancelled()
        try:
            return self.ledger.reserve(self.config, self.task)
        except BudgetExceeded as error:
            raise ProviderPaused("presupuesto", str(error)) from error

    def check_cancelled(self):
        if self.cancelled is not None and self.cancelled():
            raise ProviderPaused("cancelado", "Parada solicitada; se conserva la etapa para reanudar")

    def complete(self, reservation: str, provider: ProviderConfig, start: float,
                 *, cost: float | None = None, input_tokens: int = 0,
                 output_tokens: int = 0, premium_requests: int | None = None,
                 timed_out: bool = False, cache_read: int = 0, cache_write: int = 0,
                 turns: int | None = None, api_ms: int | None = None):
        self.ledger.complete(reservation, cost)
        usage = Usage(
            ts=datetime.now().isoformat(timespec="seconds"), engineVersion=self.version,
            task=self.task, agent=self.role, provider=provider.alias or provider.kind, model=provider.model,
            promptVersion=self.prompt.version, promptHash=self.prompt.hash,
            retry=self.retry,
            wallMs=round((time.monotonic() - start) * 1000), timedOut=timed_out,
            usdKnown=cost is not None, costUSD=cost,
            measured=(input_tokens > 0 or output_tokens > 0 or cost is not None
                      or premium_requests is not None or cache_read > 0 or cache_write > 0),
            input=input_tokens, output=output_tokens, cacheRead=cache_read, cacheWrite=cache_write,
            premiumRequests=premium_requests, turns=turns, apiMs=api_ms,
        )
        # Budget lock also serializes usage appends across tasks/chat.
        from .storage import file_lock
        with file_lock(confined(self.ledger.directory, "budget.lock")):
            append_text(self.usage_file, usage.model_dump_json() + "\n")


def stop_process(process: subprocess.Popen):
    if process.poll() is not None:
        return
    if os.name == "nt":
        stopped = subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                 capture_output=True, timeout=15, check=False)
        if stopped.returncode and process.poll() is None:
            process.kill()
    else:
        import signal
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=15)


def npm_native_binary(config: ProviderConfig, binary: str) -> str:
    """npm instala claude como claude.cmd; el ejecutable nativo va dentro del paquete."""
    if os.name != "nt" or config.kind != "claude" or Path(binary).suffix.lower() not in (".cmd", ".ps1"):
        return binary
    native = Path(binary).parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"
    return str(native) if native.is_file() else binary


def cli_arguments(config: ProviderConfig, prompt_file: Path, output_file: Path,
                  role: str, test_cmd: str = "") -> list[str]:
    binary = config.executable or shutil.which(config.kind)
    if not binary:
        raise ProviderPaused("auth", f"CLI {config.kind} no instalado")
    binary = npm_native_binary(config, binary)
    if os.name == "nt" and Path(binary).suffix.lower() in (".cmd", ".bat", ".ps1"):
        raise ProviderFailure("Configura un ejecutable nativo; no se ejecutan shims shell ambiguos")
    if config.kind == "claude":
        allowed = "Read,Glob,Grep"
        denied = "Bash,WebFetch,WebSearch,Agent,Task"
        if role in {"builder", "spec_writer"}:
            allowed += ",Write,Edit"
        if role == "builder":
            # Como en PowerShell, salvo git add/commit: aqui confirma el motor. Lo no permitido se deniega.
            allowed += ",Bash(git status:*),Bash(git diff:*)"
            # La lista va separada por comas: un TestCmd con estos signos podria colar otra regla.
            if test_cmd.strip() and not any(char in test_cmd for char in ",()\r\n"):
                allowed += f",Bash({test_cmd.strip()}:*)"
            denied = ",".join([*(f"Bash({name}:*)" for name in (
                "git add", "git commit", "git push", "git merge", "git checkout", "git switch",
                "git reset", "git branch", "git worktree", "curl", "wget", "powershell", "cmd")),
                "WebFetch", "WebSearch", "Agent", "Task"])
        return [binary, "-p", "--output-format", "stream-json", "--verbose",
                "--model", config.model, "--no-session-persistence", "--setting-sources", "",
                "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                "--allowedTools", allowed, "--disallowedTools", denied]
    if config.kind == "codex":
        sandbox = "workspace-write" if role in {"builder", "spec_writer"} else "read-only"
        return [binary, "exec", "--json", "--skip-git-repo-check", "-m", config.model,
                "-s", sandbox, "-o", str(output_file), "-"]
    if config.kind == "copilot":
        args = [binary, "-p", f"Lee las instrucciones del fichero {prompt_file}",
                "--output-format", "json", "--model", config.model, "--no-ask-user",
                "--no-auto-update", "--no-color", "--add-dir", str(prompt_file.parent),
                "--deny-tool", "shell", "--deny-tool", "web"]
        if role in {"builder", "spec_writer"}:
            args += ["--allow-tool", "write"]
        else:
            args += ["--deny-tool", "write"]
        return args
    raise ValueError("Adaptador no CLI")


def parse_cli(kind: str, raw: str, last: str | None = None
              ) -> tuple[str, float | None, int, int, int | None]:
    message = last or ""
    cost = None
    input_tokens = output_tokens = 0
    premium_requests = None
    completed = False

    def usage_counts(event):
        usage = event.get("usage", {})
        if not isinstance(usage, dict):
            raise ProviderFailure("CLI con metricas no validas")
        try:
            return (_TOKENS.validate_python(usage.get("input_tokens", 0)),
                    _TOKENS.validate_python(usage.get("output_tokens", 0)))
        except ValidationError:
            raise ProviderFailure("CLI con metricas no validas") from None

    for line in raw.splitlines():
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if kind == "claude" and event.get("type") == "result":
            if event.get("is_error"):
                reason = issue(str(event.get("result", "")))
                if reason:
                    raise ProviderPaused(reason, "CLI requiere cuota o autenticacion")
                raise ProviderFailure("CLI devolvio un resultado de error")
            message = event.get("result", "")
            try:
                cost = _COST.validate_python(event.get("total_cost_usd"))
            except ValidationError:
                raise ProviderFailure("CLI con coste no valido") from None
            input_tokens, output_tokens = usage_counts(event)
            completed = True
        elif kind == "copilot":
            if event.get("type") == "assistant.message":
                data = event.get("data", {})
                if not isinstance(data, dict):
                    raise ProviderFailure("Copilot con mensaje no valido")
                message = data.get("content", "")
            elif event.get("type") == "result":
                if event.get("exitCode") != 0:
                    raise ProviderFailure("Copilot no termino correctamente")
                usage = event.get("usage")
                if usage is not None:
                    if not isinstance(usage, dict):
                        raise ProviderFailure("Copilot con metricas no validas")
                    try:
                        premium_requests = _TOKENS.validate_python(usage["premiumRequests"])
                    except KeyError:
                        pass
                    except ValidationError:
                        raise ProviderFailure("Copilot con metricas no validas") from None
                completed = True
        elif kind == "codex":
            if event.get("type") == "item.completed":
                item = event.get("item", {})
                if not isinstance(item, dict):
                    raise ProviderFailure("Codex con mensaje no valido")
                if item.get("type") == "agent_message" and not last:
                    # Legacy prefers the -o final message file over streamed messages.
                    message = item.get("text", "")
            elif event.get("type") == "turn.completed":
                incoming, outgoing = usage_counts(event)
                input_tokens += incoming
                output_tokens += outgoing
                completed = True
    if not completed or not isinstance(message, str) or not message.strip():
        reason = issue(raw)
        if reason:
            raise ProviderPaused(reason, "CLI requiere cuota o autenticacion")
        raise ProviderFailure("CLI sin resultado final verificable")
    return message, cost, input_tokens, output_tokens, premium_requests


def claude_metrics(raw: str) -> dict | None:
    """Consumo detallado del evento final de Claude: modelUsage por modelo, cache y vueltas."""
    final = None
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            final = event
    if final is None:
        return None
    try:
        metrics = dict(turns=_TOKENS.validate_python(final["num_turns"]) if "num_turns" in final else None,
                       apiMs=_TOKENS.validate_python(final["duration_api_ms"])
                       if "duration_api_ms" in final else None)
        models = final.get("modelUsage")
        if isinstance(models, dict) and models:
            totals = dict(input=0, output=0, cacheRead=0, cacheWrite=0)
            for usage in models.values():
                if not isinstance(usage, dict):
                    raise ProviderFailure("CLI con metricas no validas")
                for key, source in (("input", "inputTokens"), ("output", "outputTokens"),
                                    ("cacheRead", "cacheReadInputTokens"),
                                    ("cacheWrite", "cacheCreationInputTokens")):
                    totals[key] += _TOKENS.validate_python(usage.get(source, 0))
            metrics.update(totals)
        else:
            usage = final.get("usage") if isinstance(final.get("usage"), dict) else {}
            metrics.update(cacheRead=_TOKENS.validate_python(usage.get("cache_read_input_tokens", 0)),
                           cacheWrite=_TOKENS.validate_python(usage.get("cache_creation_input_tokens", 0)))
    except ValidationError:
        raise ProviderFailure("CLI con metricas no validas") from None
    return metrics


def invoke_cli(config: ProviderConfig, tools: WorkspaceTools, prompt: str,
               invocation: Invocation) -> str:
    with tempfile.TemporaryDirectory(prefix="factory-py-call-") as directory:
        root = Path(directory)
        prompt_file, output_file = root / "prompt.txt", root / "result.txt"
        prompt_file.write_text(prompt, encoding="utf-8")
        args = cli_arguments(config, prompt_file, output_file, invocation.role,
                             invocation.config.TestCmd)
        environment = config.child_environment()
        reservation = invocation.reserve()
        start = time.monotonic()
        live = invocation.live
        live.reset()
        live.add(kind="start", provider=config.alias or config.kind, model=config.model)
        offset = 0

        def follow(final: bool = False):
            nonlocal offset
            try:
                with (root / "stdout").open("rb") as stream:
                    stream.seek(offset)
                    data = stream.read()
            except OSError:
                return
            offset += len(data)
            live.feed(config.kind, data, final)

        with (root / "stdout").open("wb") as stdout, (root / "stderr").open("wb") as stderr:
            try:
                with prompt_file.open("rb") as stdin:
                    process = subprocess.Popen(
                        args, cwd=tools.root, stdin=stdin, stdout=stdout, stderr=stderr,
                        start_new_session=os.name != "nt",
                        env=environment,
                    )
                    try:
                        deadline = start + config.timeout
                        while process.poll() is None:
                            invocation.check_cancelled()
                            if time.monotonic() >= deadline:
                                stop_process(process)
                                raise ProviderPaused("timeout", "CLI supero el tiempo maximo")
                            if sum(path.stat().st_size for path in
                                   (root / "stdout", root / "stderr", output_file) if path.exists()) > 8_000_000:
                                stop_process(process)
                                raise ProviderFailure("CLI supero el limite de salida")
                            follow()
                            time.sleep(0.05)
                    except BaseException:
                        stop_process(process)
                        raise
            except (OSError, ProviderPaused, ProviderFailure) as error:
                live.add(kind="end", ok=False, costUSD=0)
                invocation.complete(reservation, config, start,
                                    timed_out=isinstance(error, ProviderPaused) and error.reason == "timeout")
                if isinstance(error, OSError):
                    raise ProviderFailure("No se pudo ejecutar el CLI configurado") from error
                raise
        if sum(path.stat().st_size for path in
               (root / "stdout", root / "stderr", output_file) if path.exists()) > 8_000_000:
            live.add(kind="end", ok=False, costUSD=0)
            invocation.complete(reservation, config, start)
            raise ProviderFailure("CLI supero el limite de salida")
        follow(final=True)
        raw = (root / "stdout").read_text(encoding="utf-8", errors="replace")
        error_text = (root / "stderr").read_text(encoding="utf-8", errors="replace")
        try:
            if process.returncode:
                reason = issue(raw + error_text)
                if reason:
                    raise ProviderPaused(reason, "CLI requiere cuota o autenticacion")
                raise ProviderFailure("CLI termino con error; no se certifica resultado")
            last = output_file.read_text(encoding="utf-8") if output_file.exists() else None
            text, cost, incoming, outgoing, premium_requests = parse_cli(config.kind, raw, last)
            metrics = (claude_metrics(raw) if config.kind == "claude" else None) or {}
        except (ProviderPaused, ProviderFailure):
            live.add(kind="end", ok=False, costUSD=0)
            invocation.complete(reservation, config, start)
            raise
        live.add(kind="end", ok=True, costUSD=cost or 0)
        invocation.complete(reservation, config, start, cost=cost,
                            input_tokens=metrics.get("input", incoming),
                            output_tokens=metrics.get("output", outgoing),
                            premium_requests=premium_requests,
                            cache_read=metrics.get("cacheRead", 0), cache_write=metrics.get("cacheWrite", 0),
                            turns=metrics.get("turns"), api_ms=metrics.get("apiMs"))
        return text


class ProviderRouter:
    def __init__(self, providers: list[ProviderConfig], *, enabled: bool = False):
        if not providers:
            raise ValueError("Se necesita al menos un proveedor")
        self.providers = providers
        self.enabled = enabled

    def invoke(self, tools: WorkspaceTools, user_prompt: str, invocation: Invocation) -> str:
        invocation.check_cancelled()
        if not self.enabled:
            raise ProviderPaused("consentimiento", "Ejecucion de proveedores desactivada")
        if tools.role != invocation.role:
            raise ValueError("Rol de herramientas y llamada no coinciden")
        if len(user_prompt.encode("utf-8")) > 1_000_000:
            raise ValueError("Contexto de llamada demasiado grande")
        last = None
        for config in self.providers:
            try:
                if config.kind in ("claude", "codex", "copilot"):
                    return invoke_cli(config, tools, invocation.prompt.text + "\n\n" + user_prompt, invocation)
                return asyncio.run(invoke_api(config, tools, user_prompt, invocation))
            except ProviderPaused as error:
                last = error
                if error.reason not in ("cuota", "auth"):
                    raise
        raise last

    def invoke_validated(self, tools: WorkspaceTools, user_prompt: str,
                         invocation: Invocation, parser):
        for attempt in range(2):
            current = replace(invocation, retry=attempt > 0)
            text = self.invoke(tools, user_prompt, current)
            try:
                return parser(text)
            except ValueError as error:
                if attempt:
                    raise ProviderFailure("Contrato de agente invalido tras un reintento") from error
                user_prompt += "\nResponde de nuevo con todos los marcadores de formato exigidos."


def make_model(config: ProviderConfig):
    secret = config.secret().get_secret_value()
    if config.kind == "anthropic-api":
        from anthropic import AsyncAnthropic
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider

        client = AsyncAnthropic(api_key=secret, base_url=config.endpoint or "https://api.anthropic.com",
                                max_retries=0,
                                timeout=config.timeout)
        return AnthropicModel(config.model, provider=AnthropicProvider(anthropic_client=client))
    if config.kind == "gemini-api":
        from google.genai import Client, types
        from pydantic_ai.models.google import GoogleModel
        from pydantic_ai.providers.google import GoogleProvider

        client = Client(api_key=secret, vertexai=False, http_options=types.HttpOptions(
            base_url=config.endpoint or "https://generativelanguage.googleapis.com", api_version="v1beta",
            timeout=config.timeout * 1000, retry_options=types.HttpRetryOptions(attempts=1),
        ))
        return GoogleModel(config.model, provider=GoogleProvider(client=client))
    from openai import AsyncOpenAI
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    endpoint = config.endpoint
    if endpoint is None:
        endpoint = {"deepseek-api": "https://api.deepseek.com/v1",
                    "ollama": "http://127.0.0.1:11434/v1",
                    "openai-api": "https://api.openai.com/v1"}[config.kind]
    client = AsyncOpenAI(api_key=secret, base_url=endpoint, max_retries=0, timeout=config.timeout)
    # Like api-runner.mjs: ask OpenAI not to store the conversation; other compatible APIs get no flag.
    settings = {"openai_store": False} if config.kind == "openai-api" else None
    return OpenAIChatModel(config.model, provider=OpenAIProvider(openai_client=client), settings=settings)


async def invoke_api(config: ProviderConfig, tools: WorkspaceTools, prompt: str,
                     invocation: Invocation, *, model=None) -> str:
    invocation.check_cancelled()
    from anyio import ClosedResourceError
    from pydantic_ai import Agent
    from pydantic_ai.exceptions import ModelHTTPError
    from pydantic_ai.models.wrapper import WrapperModel
    from pydantic_ai.usage import UsageLimits

    deadline = asyncio.get_running_loop().time() + config.timeout

    class AccountedModel(WrapperModel):
        async def request(self, messages, model_settings, model_request_parameters):
            if asyncio.get_running_loop().time() >= deadline:
                raise ProviderPaused("timeout", "Agente API supero el tiempo maximo total")
            reservation = invocation.reserve()
            start = time.monotonic()
            try:
                response = await super().request(messages, model_settings, model_request_parameters)
            except Exception as error:
                invocation.complete(reservation, config, start, timed_out=isinstance(error, TimeoutError))
                if isinstance(error, TimeoutError):
                    raise ProviderPaused("timeout", "API supero el tiempo maximo") from error
                if isinstance(error, ModelHTTPError):
                    reason = issue("", error.status_code)
                    if reason:
                        raise ProviderPaused(reason, "API requiere cuota o autenticacion") from None
                raise ProviderFailure("Fallo de API; detalle remoto omitido para proteger credenciales") from None
            except asyncio.CancelledError:
                invocation.complete(reservation, config, start,
                                    timed_out=asyncio.get_running_loop().time() >= deadline)
                raise
            # One usage row per model request, so each row is exactly one turn.
            invocation.complete(reservation, config, start,
                                input_tokens=response.usage.input_tokens,
                                output_tokens=response.usage.output_tokens, turns=1)
            return response

    agent = Agent(
        AccountedModel(model if model is not None else make_model(config)),
        output_type=str, instructions=invocation.prompt.text,
        tools=tools.functions(), retries=1,
    )
    timeout = asyncio.timeout_at(deadline)
    owner = asyncio.current_task()
    cancellation_requested = False

    async def watch_cancellation():
        nonlocal cancellation_requested
        while True:
            if invocation.cancelled is not None and invocation.cancelled():
                cancellation_requested = True
                owner.cancel()
                return
            await asyncio.sleep(0.05)

    watcher = asyncio.create_task(watch_cancellation()) if invocation.cancelled is not None else None
    try:
        async with timeout:
            async with agent:
                result = await agent.run(prompt, usage_limits=UsageLimits(request_limit=24))
                invocation.check_cancelled()
                return result.output
    except (asyncio.CancelledError, TimeoutError, ClosedResourceError):
        if cancellation_requested:
            raise ProviderPaused("cancelado", "Parada solicitada; llamada interrumpida con coste conservador") from None
        # PydanticAI/AnyIO can close graph channels while unwinding our cancellation.
        if timeout.expired():
            raise ProviderPaused("timeout", "Agente API supero el tiempo maximo total") from None
        raise
    finally:
        if watcher is not None:
            watcher.cancel()
            try:
                await watcher
            except asyncio.CancelledError:
                pass
