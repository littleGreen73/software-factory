import codecs
import json
import logging
import math
import os
import subprocess
import sys
import threading
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from factory_core.storage import append_text, exclusive_write
from .document_views import truncate
from .markdown import MarkdownError, linked, local_factory

logger = logging.getLogger(__name__)
MAX_LINES, MAX_LINE, MAX_OUTPUT = 2000, 500, 4_000_000


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass
class Job:
    id: str
    project: str
    action: str
    label: str
    home: Path
    started: str = field(default_factory=now)
    status: str = "running"
    exit: int | None = None
    ended: str | None = None
    total: int = 0
    lines: deque = field(default_factory=lambda: deque(maxlen=MAX_LINES))
    process: subprocess.Popen | None = None
    stopped: bool = False
    timed_out: bool = False
    output_exceeded: bool = False
    timeout: float = 60
    cancel_file: Path | None = None
    done: threading.Event = field(default_factory=threading.Event)


class ConsoleJobs:
    def __init__(self, *, timeout: float = 60):
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Timeout de consola no valido")
        self.timeout, self.lock = timeout, threading.RLock()
        self.jobs: OrderedDict[str, Job] = OrderedDict()
        self.running: Job | None = None
        self.closed = False

    def _log(self, job: Job, message: str):
        path = local_factory(job.home) / "console.log"
        if linked(path):
            raise MarkdownError(409, "El registro de consola no puede ser un enlace")
        append_text(path, f"{now()} · {message}\n")

    def _line(self, job: Job, text: str):
        if text:
            with self.lock:
                job.lines.append(truncate(text, MAX_LINE))
                job.total += 1

    @staticmethod
    def _terminate(job: Job):
        if job.action == "run":
            if job.cancel_file is None:
                raise RuntimeError("Trabajo de pipeline sin canal de parada")
            if linked(job.cancel_file.parent) or linked(job.cancel_file):
                raise MarkdownError(409, "El canal de parada no puede ser un enlace")
            if not job.cancel_file.exists():
                try:
                    exclusive_write(job.cancel_file, b"stop\n")
                except FileExistsError:
                    if linked(job.cancel_file):
                        raise MarkdownError(409, "El canal de parada no puede ser un enlace") from None
            return
        if job.process is not None:
            from factory_core.providers import stop_process
            stop_process(job.process)

    def _expire(self, job: Job):
        with self.lock:
            if job.status != "running" or job.process is None or job.process.poll() is not None:
                return
            job.timed_out = True
        self._line(job, "Consulta cancelada por tiempo agotado")
        self._terminate(job)

    def start(self, payload: dict, label: str) -> str:
        with self.lock:
            if self.closed:
                raise MarkdownError(503, "La consola se esta cerrando")
            if self.running is not None:
                raise MarkdownError(409, "Ya hay un trabajo en marcha; espera o paralo")
            job = Job(uuid.uuid4().hex, payload["project"], payload["action"], label, Path(payload["home"]))
            if job.action == "run":
                directory = local_factory(job.home) / "console-cancel"
                if linked(directory):
                    raise MarkdownError(409, "El canal de parada no puede ser un enlace")
                job.cancel_file = directory / job.id
                payload = payload | dict(cancelFile=str(job.cancel_file))
            raw = json.dumps(payload, ensure_ascii=True).encode("ascii")
            if len(raw) > 32768:
                raise MarkdownError(413, "Solicitud de consola demasiado grande")
            job.timeout = payload.get("timeout", self.timeout) if job.action in ("chat", "tests", "run", "ask", "gendoc", "vault-prompt", "publicar") else self.timeout
            maximum = 3615 if job.action == "tests" else 3600
            if not isinstance(job.timeout, (float, int)) or not math.isfinite(job.timeout) or not 0 < job.timeout <= maximum:
                raise MarkdownError(400, "Timeout de trabajo no valido")
            self._log(job, f"INICIO {job.action} · {job.id}")
            try:
                job.process = subprocess.Popen(
                    [sys.executable, "-m", "factory_api.console_worker"],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    start_new_session=os.name != "nt",
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
                )
                job.process.stdin.write(raw)
                job.process.stdin.close()
            except OSError as error:
                if job.process is not None:
                    self._terminate(job)
                    job.process.stdout.close()
                    if not job.process.stdin.closed:
                        job.process.stdin.close()
                self._log(job, f"FIN {job.action} · error de lanzamiento")
                logger.error("No se pudo iniciar worker nativo (%s)", type(error).__name__)
                raise MarkdownError(503, "No se pudo iniciar el worker nativo; revisa el diagnostico") from None
            self.jobs[job.id], self.running = job, job
            while len(self.jobs) > 20:
                self.jobs.popitem(last=False)
            threading.Thread(target=self._monitor, args=(job,), daemon=True).start()
            return job.id

    def _monitor(self, job: Job):
        process = job.process
        if process is None:
            raise RuntimeError("Worker no inicializado")
        timer = threading.Timer(job.timeout, self._expire, args=(job,))
        timer.daemon = True
        timer.start()
        failed = False
        try:
            decoder, pending, received = codecs.getincrementaldecoder("utf-8")("replace"), "", 0
            while chunk := process.stdout.read1(4096):
                received += len(chunk)
                if received > MAX_OUTPUT:
                    if not job.output_exceeded:
                        job.output_exceeded = True
                        self._line(job, "Consulta cancelada: salida demasiado grande")
                        self._terminate(job)
                    if job.action == "run":
                        continue
                    break
                text = decoder.decode(chunk)
                pieces = (pending + text).split("\n")
                pending = pieces.pop()
                for line in pieces:
                    self._line(job, line.rstrip("\r"))
                pending = truncate(pending, MAX_LINE)
            self._line(job, pending + decoder.decode(b"", final=True))
            code = process.wait(timeout=15)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            failed = True
            self._line(job, f"Fallo al recoger salida nativa ({type(error).__name__})")
            self._terminate(job)
            code = process.wait() if job.action == "run" else process.returncode
        finally:
            timer.cancel()
            process.stdout.close()
        with self.lock:
            job.status = ("parado" if job.stopped else "ok" if code == 0 and not (
                failed or job.timed_out or job.output_exceeded) else "error")
            job.exit, job.ended = code, now()
            try:
                self._log(job, f"FIN {job.action} · {job.status} · {job.id}")
            except (OSError, MarkdownError) as error:
                logger.error("Fallo de registro consola (%s)", type(error).__name__)
                self._line(job, "No se pudo guardar el registro de consola")
                job.status = "error"
            if self.running is job:
                self.running = None
            if job.cancel_file is not None and not linked(job.cancel_file) and not linked(job.cancel_file.parent):
                try:
                    job.cancel_file.unlink(missing_ok=True)
                except OSError as error:
                    logger.error("Fallo al limpiar canal de parada (%s)", type(error).__name__)
                    self._line(job, "No se pudo limpiar el canal de parada")
                    job.status = "error"
            job.done.set()

    def poll(self, identifier: str, offset: str = "0") -> dict:
        if not isinstance(offset, str) or not offset.isascii() or not offset.isdecimal() or len(offset) > 20:
            raise MarkdownError(400, "Posicion de salida no valida")
        with self.lock:
            job = self.jobs.get(identifier)
            if job is None:
                raise MarkdownError(404, "Trabajo desconocido; el servidor pudo reiniciarse")
            base = job.total - len(job.lines)
            start = max(int(offset), base)
            return dict(id=job.id, project=job.project, action=job.action, label=job.label,
                        status=job.status, exit=job.exit, startedAt=job.started, endedAt=job.ended,
                        desde=start, total=job.total, lineas=list(job.lines)[start - base:])

    def current(self):
        with self.lock:
            job = self.running
            return dict(id=job.id, label=job.label, project=job.project) if job else None

    def stop(self):
        with self.lock:
            job = self.running
            if job is None:
                return dict(parado=False)
            job.stopped = True
        self._terminate(job)
        return dict(parado=True, id=job.id)

    def close(self):
        with self.lock:
            self.closed = True
            job = self.running
        self.stop()
        if job is not None and job.action == "run":
            job.done.wait()
        elif job is not None and not job.done.wait(20):
            raise RuntimeError("No se pudo cerrar el worker propio de consola")
