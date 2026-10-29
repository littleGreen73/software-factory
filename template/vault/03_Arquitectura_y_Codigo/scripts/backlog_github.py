"""Vuelca el backlog de un TEC-01 a GitHub: etiquetas, milestones e issues.

Lee las tablas de tareas del TEC-01 (formato de la plantilla, ver DEC-01-Backlog-en-GitHub.md):

    ### F1 · Nombre de la fase (42 h · deadline 31/01/2027)      ← o «deadline sin fecha»
    | ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
    | T-101 | Título | backend, infra | 2.5 | T-003 | SPEC-001/FR-001, FR-002 | 🪟 | Criterio |

Si la columna RF es `SPEC-NNN/FR-xxx, …`, la issue lleva la etiqueta `spec:NNN` y copia esos FR
y todos los SC de la spec (`02_Requisitos_y_Consultoria/specs/SPEC-NNN-*.md`, o `--specs`),
porque la IA que programa ve el repo y las issues, no la bóveda. Una spec que no esté
«Aprobada» bloquea la creación de issues (principio «spec antes que código»).

Uso:
    python -I -X utf8 backlog_github.py TEC-01.md owner/repo plan
    python -I -X utf8 backlog_github.py TEC-01.md owner/repo labels
    python -I -X utf8 backlog_github.py TEC-01.md owner/repo milestones
    python -I -X utf8 backlog_github.py TEC-01.md owner/repo issues --cerradas T-001,T-003

Requisitos: GitHub CLI (`gh`) con sesión iniciada y ámbito `repo`. El repo debe estar
recién creado y sin issues, para que T-xxx coincida con #N en orden.
"""
import argparse
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

# Descripción de las etiquetas conocidas; las que no estén aquí se crean sin descripción.
LABEL_INFO = {
    "backend": ("1d76db", "Backend"),
    "frontend": ("5319e7", "Interfaz"),
    "mac-bridge": ("000000", "Integración con macOS / Apple Fotos"),
    "google": ("fbca04", "Integraciones con Google"),
    "engine": ("0e8a16", "Motor de análisis"),
    "ai": ("d93f0b", "IA local"),
    "infra": ("c5def5", "Entorno, repositorio, empaquetado"),
    "docs": ("0075ca", "Documentación y bóveda"),
    "test": ("bfd4f2", "Pruebas y validación de criterios de aceptación"),
    "env:windows": ("7fdbff", "Se puede hacer desde Windows"),
    "env:mac": ("aaaaaa", "Necesita el Mac"),
}
DEFAULT_COLOR = "ededed"
SPEC_COLOR = "fef2c0"

PHASE_RE = re.compile(r"### (F\d+) · (.+?) \((.+?) · deadline (\d{2}/\d{2}/\d{4}|sin fecha)\)")
TASK_RE = re.compile(r"\| (T-\d{3}) \|")
SPEC_REF_RE = re.compile(r"SPEC-(\d{3})/(.+)")
SPEC_LINE_RE = re.compile(r"^- \*\*((?:FR|SC)-\d{3})\*\*: (.+)$")


def gh(args, payload=None):
    cmd = ["gh", "api", *args] + (["--input", "-"] if payload is not None else [])
    r = subprocess.run(cmd, input=json.dumps(payload) if payload is not None else None,
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise SystemExit(f"gh api {' '.join(args)} falló: {r.stderr}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def parse(tec_path):
    phases, tasks, current = {}, [], None
    for line in open(tec_path, encoding="utf-8"):
        m = PHASE_RE.match(line)
        if m:
            key, name, hours, due = m.groups()
            current = key
            phases[key] = dict(title=f"{key} · {name}", hours=hours,
                               due=None if due == "sin fecha"
                               else datetime.strptime(due, "%d/%m/%Y").strftime("%Y-%m-%d"))
            continue
        if current and TASK_RE.match(line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) != 8:
                raise SystemExit(f"Fila con {len(cells)} columnas (se esperan 8): {line.strip()}")
            tid, title, labels, hours, deps, rf, env, done = cells
            tasks.append(dict(id=tid, phase=current, title=title, hours=hours, deps=deps,
                              rf=rf, env=env, done=done,
                              labels=[l.strip() for l in labels.split(",") if l.strip()]))
    if not tasks:
        raise SystemExit("No se encontró ninguna tarea. ¿El TEC-01 sigue el formato de la plantilla?")
    return phases, tasks


def env_label(t):
    return "env:mac" if "🍎" in t["env"] else "env:windows"


def load_spec(specs_dir: Path, num: str) -> dict:
    files = sorted(specs_dir.glob(f"SPEC-{num}-*.md"))
    if not files:
        raise SystemExit(f"No se encuentra SPEC-{num} en {specs_dir}")
    text = files[0].read_text(encoding="utf-8")
    title = next((l[2:].strip() for l in text.splitlines() if l.startswith(f"# SPEC-{num}")), f"SPEC-{num}")
    state = next((l for l in text.splitlines() if l.startswith("**Estado**")), "")
    lines = {}
    for line in text.splitlines():
        m = SPEC_LINE_RE.match(line.strip())
        if m:
            lines[m.group(1)] = m.group(2)
    return dict(num=num, title=title, approved="Aprobada" in state or "Implementada" in state,
                state=state, lines=lines)


def spec_of(t, specs_dir: Path, cache: dict) -> tuple[dict, list[str]] | None:
    m = SPEC_REF_RE.match(t["rf"])
    if not m:
        return None
    num = m.group(1)
    if num not in cache:
        cache[num] = load_spec(specs_dir, num)
    frs = re.findall(r"FR-\d{3}", m.group(2))
    missing = [f for f in frs if f not in cache[num]["lines"]]
    if missing:
        raise SystemExit(f"{t['id']}: {', '.join(missing)} no existen en SPEC-{num}")
    return cache[num], frs


def labels_of(t, specs_dir, cache):
    s = spec_of(t, specs_dir, cache)
    return t["labels"] + [env_label(t)] + ([f"spec:{s[0]['num']}"] if s else [])


def body(t, number_of, tec_name, specs_dir, cache):
    def link(m):
        tid = m.group(0)
        return f"{tid} (#{number_of[tid]})" if tid in number_of else tid
    deps = re.sub(r"T-\d{3}", link, t["deps"])
    env = "🍎 Necesita el Mac" if "🍎" in t["env"] else "🪟 Se puede hacer desde Windows"
    text = (f"**Tarea:** {t['id']} · **Fase:** {t['phase']} · **Estimación:** {t['hours']} h\n\n"
            f"**Requisito:** {t['rf']}\n**Depende de:** {deps}\n**Entorno:** {env}\n\n"
            f"### Hecho cuando…\n{t['done']}\n\n")
    s = spec_of(t, specs_dir, cache)
    if s:
        spec, frs = s
        text += f"### {spec['title']} (aprobada en la bóveda)\n**Requisitos de esta tarea:**\n"
        text += "".join(f"- **{f}**: {spec['lines'][f]}\n" for f in frs)
        scs = sorted(k for k in spec["lines"] if k.startswith("SC-"))
        if scs:
            text += "\n**Criterios de éxito de la spec:**\n" + "".join(f"- **{k}**: {spec['lines'][k]}\n" for k in scs)
        text += "\n"
    return (text + f"---\nOrigen: `{tec_name}` (bóveda del proyecto).\n"
            f"Rama: `feat/{t['id']}-…` · Commits: `feat({t['id']}): …` · Cerrar con `Closes #{number_of[t['id']]}`")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tec")
    ap.add_argument("repo", help="owner/repo")
    ap.add_argument("stage", choices=["plan", "labels", "milestones", "issues"])
    ap.add_argument("--cerradas", default="", help="Tareas ya hechas, separadas por comas (p. ej. T-001,T-003)")
    ap.add_argument("--specs", default=None, help="Carpeta de specs (por defecto, la de la bóveda junto al TEC-01)")
    a = ap.parse_args()

    phases, tasks = parse(a.tec)
    number_of = {t["id"]: i + 1 for i, t in enumerate(tasks)}
    closed = {x.strip() for x in a.cerradas.split(",") if x.strip()}
    tec_name = a.tec.replace("\\", "/").split("/")[-1]
    specs_dir = Path(a.specs) if a.specs else Path(a.tec).resolve().parent.parent / "02_Requisitos_y_Consultoria" / "specs"
    cache: dict = {}
    labels = sorted({l for t in tasks for l in labels_of(t, specs_dir, cache)})
    unapproved = sorted(f"SPEC-{n} ({s['state'] or 'sin estado'})" for n, s in cache.items() if not s["approved"])

    if a.stage == "plan":
        print(f"{len(phases)} milestones · {len(labels)} etiquetas · {len(tasks)} issues · {len(cache)} specs")
        for k, p in phases.items():
            n = sum(1 for t in tasks if t["phase"] == k)
            print(f"  {p['title']} · vence {p['due'] or 'sin fecha'} · {n} tareas")
        print("  Etiquetas:", ", ".join(labels))
        if unapproved:
            print("  ⚠️ Specs sin aprobar (bloquean las issues):", ", ".join(unapproved))
        unknown = closed - set(number_of)
        if unknown:
            print("  ⚠️ --cerradas con tareas que no existen:", ", ".join(sorted(unknown)))
        print("\nEjemplo de issue:\n")
        t = next((t for t in tasks if spec_of(t, specs_dir, cache)), tasks[0])
        print(f"[{t['id']}] {t['title']}  {labels_of(t, specs_dir, cache)}\n{body(t, number_of, tec_name, specs_dir, cache)}")

    elif a.stage == "labels":
        existing = {l["name"] for l in gh([f"repos/{a.repo}/labels?per_page=100"])}
        for name in labels:
            if name in existing:
                continue
            if name.startswith("spec:"):
                color, desc = SPEC_COLOR, f"Tarea de la SPEC-{name[5:]} (bóveda)"
            else:
                color, desc = LABEL_INFO.get(name, (DEFAULT_COLOR, ""))
            gh([f"repos/{a.repo}/labels", "-X", "POST"], {"name": name, "color": color, "description": desc})
        print("Etiquetas listas:", len(labels))

    elif a.stage == "milestones":
        existing = {m["title"] for m in gh([f"repos/{a.repo}/milestones?state=all&per_page=100"])}
        for p in phases.values():
            if p["title"] in existing:
                continue
            payload = {"title": p["title"], "description": p["hours"]}
            if p["due"]:
                payload["due_on"] = f"{p['due']}T12:00:00Z"
            gh([f"repos/{a.repo}/milestones", "-X", "POST"], payload)
        print("Milestones listos:", len(phases))

    elif a.stage == "issues":
        if unapproved:
            raise SystemExit("Hay specs sin aprobar: " + ", ".join(unapproved) + ". Apruébalas con spec_revision.md.")
        if gh([f"repos/{a.repo}/issues?state=all&per_page=1"]):
            raise SystemExit("El repo ya tiene issues: T-xxx dejaría de coincidir con #N. Usa un repo nuevo.")
        ms = {m["title"]: m["number"] for m in gh([f"repos/{a.repo}/milestones?state=all&per_page=100"])}
        for t in tasks:
            issue = gh([f"repos/{a.repo}/issues", "-X", "POST"], {
                "title": f"[{t['id']}] {t['title']}",
                "body": body(t, number_of, tec_name, specs_dir, cache),
                "labels": labels_of(t, specs_dir, cache),
                "milestone": ms[phases[t["phase"]]["title"]],
            })
            if issue["number"] != number_of[t["id"]]:
                raise SystemExit(f"{t['id']} quedó como #{issue['number']} (se esperaba #{number_of[t['id']]})")
            if t["id"] in closed:
                gh([f"repos/{a.repo}/issues/{issue['number']}", "-X", "PATCH"],
                   {"state": "closed", "state_reason": "completed"})
            print(f"#{issue['number']} {t['id']}" + (" (cerrada)" if t["id"] in closed else ""))


if __name__ == "__main__":
    main()
