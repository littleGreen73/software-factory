import hashlib
import logging
import platform
import re
import shutil
import sys
from pathlib import Path

from fastapi import APIRouter, Request

from .markdown import MarkdownError, linked

router = APIRouter()
logger = logging.getLogger(__name__)
TOOL_NAMES = ("git", "powershell", "claude", "copilot", "codex", "gh")


def diagnostics(engine: Path, version: str, *, discover=None):
    discover = shutil.which if discover is None else discover
    tools = [dict(name=name, available=discover(name) is not None) for name in TOOL_NAMES]
    prompts = []
    directory = engine / "prompts"
    if linked(directory):
        raise ValueError("Los prompts de diagnostico no pueden ser enlaces")
    for role in ("spec_writer", "builder", "reviewer"):
        path = directory / (role + ".md")
        if linked(path) or path.stat().st_size > 1_000_000:
            raise ValueError("Prompt de diagnostico no valido")
        raw = path.read_bytes()
        match = re.search(r"^<!--\s*prompt-version:\s*([\d.]+)\s*-->", raw.decode("utf-8"), re.M)
        prompts.append(dict(name=role, version=match[1] if match else None,
                            sha256=hashlib.sha256(raw).hexdigest()))
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64", "i386": "ia32",
            "i686": "ia32", "x86": "ia32"}.get(machine, machine)
    return dict(application=dict(version=version, indexSchema=2), platform=sys.platform + " " + arch,
                python=platform.python_version(), node=None, tools=tools, prompts=prompts,
                authChecked=False, quotaChecked=False)


@router.get("/api/diagnostics")
def read_diagnostics(request: Request):
    try:
        return diagnostics(request.app.state.engine, request.app.state.version)
    except (OSError, UnicodeError, ValueError) as error:
        logger.error("Diagnostico local no disponible (%s)", type(error).__name__)
        raise MarkdownError(503, "No se pudo completar el diagnostico local; revisa permisos y prompts del motor") from None
