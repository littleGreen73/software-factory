"""Generate a versioned, exhaustive inventory without executing the engine."""

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CONTRACTS = ROOT / "engine" / "python" / "contracts"


def digest(path: Path) -> str:
    # Stable across Git's LF/CRLF conversion on Windows.
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def node_test_names(source: str) -> list[str]:
    pattern = re.compile(
        r"\b(?:test|it)\b(?:\.(?:only|skip|todo|concurrent))?\s*\(\s*"
        r"(?:'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"|`((?:[^`\\]|\\.)*)`)",
        re.DOTALL,
    )
    names = []
    for match in pattern.finditer(source):
        value = next(group for group in match.groups() if group is not None)
        names.append(value.replace("\\'", "'").replace('\\"', '"').replace("\\`", "`"))
    return names


def inventory(root: Path = ROOT) -> dict:
    parity_path = root / "engine" / "python" / "contracts" / "python-parity.json"
    parity = json.loads(parity_path.read_text(encoding="utf-8"))
    parity_status = {suite["path"]: suite["status"] for suite in parity["suites"]}
    suites = []
    for path in sorted((root / "engine" / "tests").iterdir()):
        name = path.name
        if name.endswith(".tests.ps1"):
            kind = "powershell"
            assertions = re.findall(
                r"(?im)^\s*check\s+['\"]([^'\"]+)",
                path.read_text(encoding="utf-8-sig"),
            )
            command = ["powershell", "-NoProfile", "-NonInteractive", "-File", str(path)]
        elif name.endswith(".test.js"):
            kind = "node"
            assertions = node_test_names(path.read_text(encoding="utf-8-sig"))
            command = ["node", "--test", "--test-timeout=120000", str(path)]
        else:
            continue
        suites.append({
            "path": path.relative_to(root).as_posix(),
            "kind": kind,
            "sha256": digest(path),
            "assertions": assertions,
            "command": [str(part).replace(str(root), "{repo}") for part in command],
            "python_parity": parity_status.get(path.relative_to(root).as_posix(), "pending"),
        })
    factory = root / "engine" / "scripts" / "factory.ps1"
    stages = re.search(r"\[ValidateSet\(([^)]*)\)\]\[string\]\$Stage", factory.read_text(encoding="utf-8-sig"))
    if not stages:
        raise ValueError("Cannot discover the production stage list")
    return {
        "schema": 1,
        "stage_names": re.findall(r"'([^']+)'", stages[1]),
        "counts": {kind: sum(s["kind"] == kind for s in suites) for kind in ("powershell", "node")},
        "suites": suites,
        "production": "ps",
        "python_engine_implemented": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = inventory()
    if args.write:
        CONTRACTS.mkdir(parents=True, exist_ok=True)
        (CONTRACTS / "legacy-suites.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
