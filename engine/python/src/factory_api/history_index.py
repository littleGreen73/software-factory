import hashlib
import json
import logging
import math
import re
import sqlite3
import stat
from pathlib import Path

from .markdown import MarkdownError, linked, local_factory

MAX_LINE = 4 * 1024 * 1024
logger = logging.getLogger(__name__)


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _slice(stream, start: int, length: int) -> bytes:
    stream.seek(start)
    return stream.read(length)


def _constant(value):
    raise ValueError("Numero JSON no finito")


def _float(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Numero JSON no finito")
    return result


def _pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise ValueError("Clave JSON duplicada")
        result[key] = value
    return result


class HistoryIndex:
    def __init__(self, db: sqlite3.Connection, home: Path):
        self.db, self.home = db, home
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS history_sources(
                source TEXT PRIMARY KEY, position INTEGER NOT NULL, ordinal INTEGER NOT NULL,
                size INTEGER NOT NULL, mtime REAL NOT NULL, header_length INTEGER NOT NULL,
                header_hash TEXT NOT NULL, tail_hash TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS history_events(
                source TEXT NOT NULL, ordinal INTEGER NOT NULL, kind TEXT, ts TEXT, body TEXT NOT NULL,
                msg INTEGER, proposal INTEGER, PRIMARY KEY(source,ordinal));
            CREATE INDEX IF NOT EXISTS history_kind ON history_events(source,kind,ordinal);
            CREATE INDEX IF NOT EXISTS history_task ON history_events(source,json_extract(body,'$.task'),ordinal);
            CREATE INDEX IF NOT EXISTS history_applied ON history_events(source,kind,msg,proposal);
            CREATE TABLE IF NOT EXISTS python_history_stamps(
                source TEXT PRIMARY KEY, change_time REAL NOT NULL);
        """)

    def _insert(self, source: str, ordinal: int, text: str, record: dict):
        if not isinstance(record, dict):
            raise MarkdownError(503, "Registro de historial no valido; no se avanzo el indice")
        for key in ("rol", "kind", "ts"):
            if record.get(key) is not None and not isinstance(record[key], str):
                raise MarkdownError(503, "Cabecera de historial no valida; no se avanzo el indice")
        kind, timestamp = record.get("rol") or record.get("kind") or "", record.get("ts") or ""
        if not isinstance(kind, str) or not isinstance(timestamp, str):
            raise MarkdownError(503, "Cabecera de historial no valida; no se avanzo el indice")
        if source.startswith("chat/"):
            if kind in ("usuario", "asistente", "error") and not isinstance(record.get("texto"), str):
                raise MarkdownError(503, "Mensaje de historial no valido; conserva su fuente")
            if kind == "aplicado" and any(type(record.get(key)) is not int or not 0 <= record[key] <= 2**53 - 1
                                          for key in ("msg", "i")):
                raise MarkdownError(503, "Referencia de cambio aplicado no valida; conserva su fuente")
        integers = []
        for key in ("msg", "i"):
            value = record.get(key)
            if type(value) is int and not -(2**63) <= value < 2**63:
                raise MarkdownError(503, "Referencia de historial fuera de rango")
            integers.append(value if type(value) is int else None)
        self.db.execute("INSERT INTO history_events VALUES(?,?,?,?,?,?,?)",
                        (source, ordinal, kind, timestamp, text, *integers))

    @staticmethod
    def _decode(raw: bytes):
        record = json.loads(raw.decode("utf-8-sig").strip(), object_pairs_hook=_pairs,
                            parse_constant=_constant, parse_float=_float)
        json.dumps(record, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return record

    def ingest(self, source: str) -> dict:
        if not isinstance(source, str) or not re.fullmatch(
                r"(?:chat/[a-z0-9]{6,32}\.jsonl|usage\.jsonl|live\.jsonl)", source):
            raise MarkdownError(400, "Origen de historial no valido")
        directory = local_factory(self.home)
        if source.startswith("chat/") and linked(directory / "chat"):
            raise MarkdownError(403, "El historial no puede estar enlazado fuera del proyecto")
        path = directory.joinpath(*source.split("/"))
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                stamp = path.lstat()
            except FileNotFoundError:
                self.db.execute("DELETE FROM history_events WHERE source=?", (source,))
                self.db.execute("DELETE FROM history_sources WHERE source=?", (source,))
                self.db.execute("DELETE FROM python_history_stamps WHERE source=?", (source,))
                return dict(pendingBytes=0, inserted=0)
            if linked(path) or not stat.S_ISREG(stamp.st_mode):
                raise MarkdownError(403, "El historial debe ser un archivo local normal")
            previous = self.db.execute("SELECT * FROM history_sources WHERE source=?", (source,)).fetchone()
            from .document_index import change_time
            changed = change_time(path, stamp)
            prior_stamp = self.db.execute("SELECT change_time FROM python_history_stamps WHERE source=?",
                                         (source,)).fetchone()
            modified = stamp.st_mtime_ns / 1_000_000
            if previous and (previous["size"], previous["mtime"], previous["position"]) == (
                    stamp.st_size, modified, stamp.st_size) and prior_stamp and prior_stamp[0] == changed:
                return dict(pendingBytes=0, inserted=0)
            with path.open("rb") as stream:
                reset = (previous is None or stamp.st_size < previous["position"]
                         or _digest(_slice(stream, 0, previous["header_length"])) != previous["header_hash"]
                         or _digest(_slice(stream, max(0, previous["position"] - 256),
                                           min(previous["position"], 256))) != previous["tail_hash"]
                         or stamp.st_size == previous["size"] and (
                             modified != previous["mtime"] or prior_stamp is None or prior_stamp[0] != changed))
                position, ordinal = (0, 0) if reset else (previous["position"], previous["ordinal"])
                committed, start_ordinal, pending = position, ordinal, b""
                if reset:
                    self.db.execute("DELETE FROM history_events WHERE source=?", (source,))
                while position < stamp.st_size:
                    chunk = _slice(stream, position, min(65536, stamp.st_size - position))
                    if not chunk:
                        raise MarkdownError(503, "El historial cambio durante la lectura; reintenta")
                    position += len(chunk)
                    pending += chunk
                    while b"\n" in pending:
                        raw, pending = pending.split(b"\n", 1)
                        if len(raw) > MAX_LINE:
                            raise MarkdownError(413, "Una linea del historial supera 4 MiB")
                        committed += len(raw) + 1
                        try:
                            text = raw.decode("utf-8-sig").strip()
                            if not text:
                                continue
                            record = self._decode(raw)
                        except (ValueError, UnicodeError):
                            raise MarkdownError(503, "Linea de historial no valida; no se avanzo el indice") from None
                        self._insert(source, ordinal, text, record)
                        ordinal += 1
                    if len(pending) > MAX_LINE:
                        raise MarkdownError(413, "Una linea pendiente del historial supera 4 MiB")
                if pending.strip():
                    try:
                        record = self._decode(pending)
                    except json.JSONDecodeError:
                        if not pending.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"{"):
                            raise MarkdownError(503, "Registro final de historial no valido; no se avanzo el indice") from None
                        logger.warning("Historial %s: %d bytes pendientes de un registro completo", source, len(pending))
                    except (ValueError, UnicodeError):
                        raise MarkdownError(503, "Registro final de historial no valido; no se avanzo el indice") from None
                    else:
                        self._insert(source, ordinal, json.dumps(record, ensure_ascii=False, allow_nan=False), record)
                        ordinal += 1
                        committed += len(pending)
                header_length = min(committed, 4096)
                self.db.execute("INSERT OR REPLACE INTO history_sources VALUES(?,?,?,?,?,?,?,?)", (
                    source, committed, ordinal, stamp.st_size, modified, header_length,
                    _digest(_slice(stream, 0, header_length)),
                    _digest(_slice(stream, max(0, committed - 256), min(committed, 256))),
                ))
                self.db.execute("INSERT OR REPLACE INTO python_history_stamps VALUES(?,?)", (source, changed))
                return dict(pendingBytes=stamp.st_size - committed, inserted=ordinal - start_ordinal)

    def usage(self, *, refresh: bool = True) -> dict:
        if refresh:
            self.ingest("usage.jsonl")
        def number(field):
            return f"coalesce(json_extract(body,'$.{field}'),0)"
        known = """coalesce(json_extract(body,'$.measured'),1)<>0
            AND json_type(body,'$.costUSD') IN ('real','integer') AND json_extract(body,'$.costUSD')>=0
            AND (json_extract(body,'$.usdKnown')=1 OR (json_extract(body,'$.usdKnown') IS NULL
            AND coalesce(nullif(json_extract(body,'$.provider'),''),'claude')='claude'))"""
        summary = f"""count(*) AS llamadas,
            sum({number('input')}) AS input, sum({number('output')}) AS output,
            sum({number('cacheRead')}) AS cacheRead, sum({number('cacheWrite')}) AS cacheWrite,
            round(sum(CASE WHEN {known} THEN {number('costUSD')} ELSE 0 END),4) AS costUSD,
            sum({number('wallMs')}) AS wallMs, sum({number('turns')}) AS turnos,
            sum({number('retry')}) AS reintentos,
            sum(CASE WHEN json_extract(body,'$.measured')=0 THEN 1 ELSE 0 END) AS sinMedir,
            sum(CASE WHEN {known} THEN 0 ELSE 1 END) AS sinCosteUSD,
            sum({number('timedOut')}) AS timeouts"""
        base = " FROM history_events WHERE source='usage.jsonl'"
        def grouped(columns, group, order="min(ordinal)"):
            return [dict(row) for row in self.db.execute(
                f"SELECT {columns},{summary}{base} GROUP BY {group} ORDER BY {order}")]
        total = {key: value if value is not None else 0
                 for key, value in dict(self.db.execute(f"SELECT {summary}{base}").fetchone()).items()}
        return dict(total=total, hayDatos=total["llamadas"] > 0,
                    porTarea=grouped("coalesce(nullif(json_extract(body,'$.task'),''),'(sin tarea)') AS task", "task"),
                    porAgente=grouped("json_extract(body,'$.agent') AS agent,json_extract(body,'$.model') AS model",
                                      "agent,model", "costUSD DESC"),
                    porModelo=grouped("coalesce(nullif(json_extract(body,'$.model'),''),'?') AS model", "model", "costUSD DESC"),
                    porProveedor=grouped(f"coalesce(nullif(json_extract(body,'$.provider'),''),'claude') AS proveedor,"
                                         f"sum({number('premiumRequests')}) AS premium", "proveedor", "llamadas DESC"))

    def live(self) -> list[dict]:
        self.ingest("live.jsonl")
        rows = self.db.execute("""SELECT body FROM history_events WHERE source='live.jsonl'
            ORDER BY ordinal DESC LIMIT 600""").fetchall()
        return [json.loads(row[0]) for row in reversed(rows)]

    def task_runs(self, identifier: str, *, refresh: bool = True) -> dict:
        if not isinstance(identifier, str) or not re.fullmatch(r"T-[0-9]+", identifier):
            raise MarkdownError(400, "Tarea no valida")
        if refresh:
            self.ingest("usage.jsonl")
        where = "source='usage.jsonl' AND json_extract(body,'$.task')=?"
        total = self.db.execute(f"SELECT count(*) FROM history_events WHERE {where}", (identifier,)).fetchone()[0]
        rows = self.db.execute(f"SELECT body FROM history_events WHERE {where} ORDER BY ordinal DESC LIMIT 100",
                               (identifier,)).fetchall()
        return dict(rows=[json.loads(row[0]) for row in reversed(rows)], total=total)

    @staticmethod
    def chat_page(offset, limit):
        from .document_index import DocumentIndex
        offset, limit = DocumentIndex.pagination(offset, limit)
        if limit > 100:
            raise MarkdownError(400, "El historial admite hasta 100 registros por pagina")
        return offset, limit

    @staticmethod
    def chat_source(identifier: str) -> str:
        if not isinstance(identifier, str) or not re.fullmatch(r"[a-z0-9]{6,32}", identifier):
            raise MarkdownError(400, "Conversacion no valida")
        return f"chat/{identifier}.jsonl"

    def conversations(self, offset="0", limit="30") -> dict:
        offset, limit = self.chat_page(offset, limit)
        directory = local_factory(self.home) / "chat"
        if linked(directory):
            raise MarkdownError(403, "El historial debe permanecer dentro del proyecto sin enlaces")
        sources = {row[0] for row in self.db.execute(
            "SELECT source FROM history_sources WHERE source LIKE 'chat/%'")}
        if directory.exists():
            sources.update(f"chat/{path.name}" for path in directory.iterdir()
                           if re.fullmatch(r"[a-z0-9]{6,32}\.jsonl", path.name))
        pending = sum(self.ingest(source)["pendingBytes"] for source in sorted(sources))
        with self.db:
            self.db.execute("BEGIN")
            total = self.db.execute("SELECT count(*) FROM history_sources WHERE source LIKE 'chat/%'").fetchone()[0]
            rows = self.db.execute("""SELECT s.source,
                (SELECT body FROM history_events e WHERE e.source=s.source AND kind='usuario'
                 ORDER BY ordinal LIMIT 1) AS first,
                (SELECT ts FROM history_events e WHERE e.source=s.source ORDER BY ordinal DESC LIMIT 1) AS ts
                FROM history_sources s WHERE s.source LIKE 'chat/%'
                ORDER BY ts DESC,s.source LIMIT ? OFFSET ?""", (limit, offset)).fetchall()
        from .document_views import truncate
        conversations = []
        for row in rows:
            title = "(vacía)"
            if row["first"]:
                title = json.loads(row["first"]).get("texto")
                if not isinstance(title, str):
                    raise MarkdownError(503, "Mensaje de historial no valido; conserva su fuente")
                title = truncate(title, 60)
            conversations.append(dict(id=row["source"][5:-6], titulo=title, ts=row["ts"] or ""))
        result = dict(conversaciones=conversations, total=total,
                      nextOffset=offset + len(rows) if offset + len(rows) < total else None)
        if pending:
            result["pendingBytes"] = pending
        return result

    def conversation(self, identifier: str, before=None, limit="40") -> dict:
        source = self.chat_source(identifier)
        bound, limit = self.chat_page(str(2**53 - 1) if before is None else before, limit)
        pending = self.ingest(source)["pendingBytes"]
        with self.db:
            self.db.execute("BEGIN")
            rows = self.db.execute("""SELECT ordinal,body FROM history_events WHERE source=?
                AND kind IN ('usuario','asistente','error') AND ordinal<? ORDER BY ordinal DESC LIMIT ?""",
                                   (source, bound, limit + 1)).fetchall()
            more = len(rows) > limit
            records = [dict(idx=row["ordinal"], record=json.loads(row["body"])) for row in reversed(rows[:limit])]
            first = records[0]["idx"] if records else bound
            applied = [f"{row[0]}:{row[1]}" for row in self.db.execute("""SELECT msg,proposal FROM history_events
                WHERE source=? AND kind='aplicado' AND msg>=? AND msg<?""", (source, first, bound))]
        result = dict(id=identifier, records=records, applied=applied,
                      before=first if more else None, historyVersion=self.history_version(source))
        if pending:
            result["pendingBytes"] = pending
        return result

    def history_version(self, source: str) -> str:
        digest = hashlib.sha256()
        rows = self.db.execute(
            "SELECT ordinal,body FROM history_events WHERE source=? ORDER BY ordinal", (source,))
        for row in rows:
            digest.update(f"{row['ordinal']}\0{row['body']}\n".encode("utf-8"))
        return digest.hexdigest()
