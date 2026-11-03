from pathlib import Path

from .models import Configuration
from .storage import confined


def context_pack(vault: Path, config: Configuration) -> str:
    paths = ["03_Arquitectura_y_Codigo/CONVENCIONES.md",
             "02_Requisitos_y_Consultoria/PRINCIPIOS.md", "wiki/glosario.md"]
    architecture = confined(vault, "03_Arquitectura_y_Codigo")
    if architecture.is_dir():
        paths.extend(str(path.relative_to(vault)) for path in sorted(architecture.glob("DEC-*.md"))
                     if not path.name.startswith("DEC-00") and path.stem not in config.ContextExclude)
    parts, remaining = [], config.MaxContextChars
    for relative in paths:
        unresolved = vault / relative
        path = vault
        for component in unresolved.relative_to(vault).parts:
            path /= component
            if path.is_symlink() or path.is_junction():
                raise ValueError("El contexto no admite enlaces internos")
        path = confined(vault, relative)
        if not path.is_file():
            continue
        if path.stat().st_size > 1_600_000:
            raise ValueError("Nota de contexto demasiado grande")
        text = path.read_text(encoding="utf-8-sig")
        part = f"\n=== {relative} ===\n{text}"
        if len(part) > remaining:
            parts.append(part[:remaining] + "\n[contexto recortado]")
            break
        parts.append(part)
        remaining -= len(part)
    return "".join(parts)
