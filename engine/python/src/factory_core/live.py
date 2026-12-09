"""Actividad en vivo de los agentes CLI (port de Add-Live en agent-runner.ps1).

Una linea compacta en .factory/live.jsonl por cada cosa que hace el agente, para que el panel
muestre que pasa mientras trabaja. Nunca copia resultados de herramientas y nunca rompe la tarea.
"""
import json
import re
from datetime import datetime
from pathlib import Path

TARGET_KEYS = ("file_path", "path", "notebook_path", "pattern", "command", "url", "query", "description")


def cut(value, limit: int = 140) -> str:
    text = re.sub(r"\s+", " ", "" if value is None else str(value)).strip()
    return text[:limit] + "…" if len(text) > limit else text


def tool_target(arguments) -> str:
    if not isinstance(arguments, dict):
        return ""
    for key in TARGET_KEYS:
        if arguments.get(key):
            return cut(arguments[key], 120)
    return ""


def translate(kind: str, event: dict) -> list[dict]:
    """Eventos live de una linea JSON del CLI; tool_result y similares se descartan."""
    if not isinstance(event, dict):
        return []
    out = []
    if kind == "claude":
        if event.get("type") == "assistant":
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    out.append(dict(kind="tool", name=str(block.get("name") or ""),
                                    target=tool_target(block.get("input"))))
                elif block.get("type") == "text" and str(block.get("text") or "").strip():
                    out.append(dict(kind="text", text=cut(block["text"], 160)))
        elif event.get("type") == "system":
            if event.get("subtype") == "task_summary" and event.get("detail"):
                out.append(dict(kind="detail", text=cut(event["detail"], 140)))
        elif event.get("type") == "rate_limit_event":
            info = event.get("rate_limit_info")
            if isinstance(info, dict):
                out.append(dict(kind="quota", limit=str(info.get("rateLimitType") or ""),
                                status=str(info.get("status") or ""),
                                utilization=info.get("utilization"), resetsAt=info.get("resetsAt")))
    elif kind == "codex" and event.get("type") == "item.completed":
        item = event.get("item")
        if isinstance(item, dict):
            if item.get("type") == "agent_message" and str(item.get("text") or "").strip():
                out.append(dict(kind="text", text=cut(item["text"], 160)))
            elif item.get("type") == "command_execution":
                out.append(dict(kind="tool", name="Bash", target=cut(item.get("command"), 120)))
            elif item.get("type") == "file_change":
                changes = item.get("changes") if isinstance(item.get("changes"), list) else []
                paths = ", ".join(str(change.get("path")) for change in changes if isinstance(change, dict))
                out.append(dict(kind="tool", name="Edit", target=cut(paths, 120)))
    elif kind == "copilot":
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        if event.get("type") == "assistant.message" and str(data.get("content") or ""):
            out.append(dict(kind="text", text=cut(data["content"], 160)))
        elif event.get("type") == "tool.execution_start":
            out.append(dict(kind="tool", name=str(data.get("toolName") or ""),
                            target=tool_target(data.get("arguments"))))
    return out


class LiveLog:
    def __init__(self, path: Path | None, agent: str, task: str):
        self.path, self.agent, self.task = path, agent, task
        self._buffer = b""

    def reset(self):
        self._write(b"", "wb")

    def add(self, **event):
        event.update(ts=datetime.now().isoformat(timespec="seconds"), agent=self.agent, task=self.task)
        self._write((json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"), "ab")

    def feed(self, kind: str, data: bytes, final: bool = False):
        """Consume salida nueva del CLI y anota solo las lineas completas (todas si es el final)."""
        self._buffer += data
        *lines, self._buffer = self._buffer.split(b"\n")
        if final:
            lines.append(self._buffer)
            self._buffer = b""
        for line in lines:
            text = line.decode("utf-8", "replace").strip()
            if not text.startswith("{"):
                continue
            try:
                event = json.loads(text)
            except json.JSONDecodeError:
                continue
            for item in translate(kind, event):
                self.add(**item)

    def _write(self, data: bytes, mode: str):
        if self.path is None:
            return
        try:
            with self.path.open(mode) as stream:
                stream.write(data)
        except OSError:
            pass  # the panel must never break a task
