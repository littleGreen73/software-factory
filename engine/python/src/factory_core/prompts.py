import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from .storage import confined
from .tools import READ_ROLES


@dataclass(frozen=True)
class Prompt:
    text: str
    version: str
    hash: str


def load_prompt(engine: Path, vault: Path, role: str) -> Prompt:
    if role not in READ_ROLES:
        raise ValueError("Rol desconocido")
    file = confined(engine, f"prompts/{role}.md")
    text = file.read_text(encoding="utf-8-sig")
    marker = re.search(r"(?m)^<!--\s*prompt-version:\s*(\d+\.\d+\.\d+)\s*-->", text)
    if marker is None:
        marker = re.search(r"(?m)^version:\s*(\d+\.\d+\.\d+)\s*$", text)
    if marker is None:
        raise ValueError(f"Prompt sin version: {role}")
    version = marker[1]
    text = re.sub(r"(?m)^<!--\s*prompt-version:.*?-->\s*\n?", "", text)
    override = confined(vault, f"prompts/{role}.override.md")
    if override.exists():
        text += "\n\nAjuste adicional del proyecto (no sustituye reglas base):\n"
        text += override.read_text(encoding="utf-8-sig")
    return Prompt(text, version, hashlib.sha256(text.encode("utf-8")).hexdigest())
