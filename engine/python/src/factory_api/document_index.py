import os
import json
import re
import sqlite3
import stat as file_stat
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from .markdown import MAX_MD, WIKILINK, MarkdownError, MarkdownStore, linked, local_factory
from .records import ProjectSource, metadata, record_kind


def fold(value: str) -> str:
    return unicodedata.normalize("NFC", value).lower()


def stem(value: str) -> str:
    return Path(value).stem


@lru_cache(maxsize=1)
def windows_file_info():
    import ctypes
    from ctypes import wintypes

    class BasicInfo(ctypes.Structure):
        _fields_ = [(name, ctypes.c_longlong) for name in
                    ("creation", "access", "write", "change")] + [("attributes", wintypes.DWORD)]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    ]
    kernel.GetFileInformationByHandleEx.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return kernel, BasicInfo


def change_time(path: Path, stat: os.stat_result) -> float:
    if os.name != "nt":
        return stat.st_ctime_ns / 1_000_000
    import ctypes

    # Windows os.stat().st_ctime is historically creation time, not change time.
    kernel, basic_info = windows_file_info()
    # FILE_FLAG_BACKUP_SEMANTICS is required to read directory metadata on Windows.
    flags = 0x80 | (0x02000000 if file_stat.S_ISDIR(stat.st_mode) else 0)
    handle = kernel.CreateFileW(str(path), 0x80, 7, None, 3, flags, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        info = basic_info()
        if not kernel.GetFileInformationByHandleEx(handle, 0, ctypes.byref(info), ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        return (info.change - 116444736000000000) / 10000
    finally:
        if not kernel.CloseHandle(handle):
            raise ctypes.WinError(ctypes.get_last_error())


class DocumentIndex:
    """Same derived schema as Node; Markdown remains authoritative on rollback."""

    def __init__(self, store: MarkdownStore):
        self.store = store
        path = local_factory(store.home) / "documents.sqlite"
        if linked(path):
            raise MarkdownError(409, "El indice no puede ser un enlace")
        self.db = sqlite3.connect(path, timeout=5)
        self.db.row_factory = sqlite3.Row
        try:
            current = self.db.execute("PRAGMA user_version").fetchone()[0]
            if current > 2:
                raise MarkdownError(409, "Indice mas reciente; actualiza la aplicacion")
            self.db.executescript("""
                PRAGMA busy_timeout=5000;
                PRAGMA journal_mode=DELETE;
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS documents(
                    ruta TEXT PRIMARY KEY, mtime REAL NOT NULL, ctime REAL NOT NULL,
                    bytes INTEGER NOT NULL, body TEXT NOT NULL, path_fold TEXT NOT NULL,
                    body_fold TEXT NOT NULL, excluded INTEGER NOT NULL DEFAULT 0);
                CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING
                    fts5(id UNINDEXED,ruta,body,tokenize='trigram');
                CREATE TABLE IF NOT EXISTS links(
                    source TEXT NOT NULL,target TEXT NOT NULL,PRIMARY KEY(source,target));
                CREATE INDEX IF NOT EXISTS links_target ON links(target);
                CREATE TABLE IF NOT EXISTS document_records(
                    ruta TEXT PRIMARY KEY,kind TEXT NOT NULL,id TEXT NOT NULL,
                    project TEXT NOT NULL,metadata TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS document_records_kind ON document_records(kind,id);
                CREATE INDEX IF NOT EXISTS document_records_project ON document_records(project,kind);
                PRAGMA user_version=2;
                COMMIT;
            """)
        except BaseException:
            self.db.close()
            raise
        self.last_sync = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    def sync(self) -> dict:
        old = {row["ruta"]: row for row in self.db.execute(
            "SELECT ruta,mtime,ctime,bytes FROM documents")}
        records = {row[0] for row in self.db.execute("SELECT ruta FROM document_records")}
        files = self.store.files()
        updated, deleted = 0, 0
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            for relative in files:
                path, _ = self.store.path(relative)
                stat = path.stat()
                stamp, modified = change_time(path, stat), stat.st_mtime_ns / 1_000_000
                before = old.get(relative)
                if before and (before["mtime"], before["ctime"], before["bytes"]) == (
                    modified, stamp, stat.st_size,
                ):
                    if record_kind(relative) and relative not in records:
                        text = self.db.execute("SELECT body FROM documents WHERE ruta=?", (relative,)).fetchone()[0]
                        self._record(relative, text)
                    continue
                excluded = stat.st_size > MAX_MD * 4
                if excluded:
                    text = ""
                else:
                    try:
                        text = self.store.read(relative)["markdown"]
                    except MarkdownError as error:
                        if error.status != 413:
                            raise
                        text, excluded = "", True
                self.db.execute("INSERT OR REPLACE INTO documents VALUES(?,?,?,?,?,?,?,?)",
                                (relative, modified, stamp, stat.st_size, text,
                                 fold(relative), fold(text), int(excluded)))
                self.db.execute("DELETE FROM documents_fts WHERE id=?", (relative,))
                self.db.execute("INSERT INTO documents_fts VALUES(?,?,?)",
                                (relative, fold(relative), fold(text)))
                self.db.execute("DELETE FROM links WHERE source=?", (relative,))
                for match in WIKILINK.finditer(text):
                    target = match[1].strip()
                    if target.lower().endswith(".md"):
                        target = target[:-3]
                    self.db.execute("INSERT OR IGNORE INTO links VALUES(?,?)",
                                    (relative, fold(target)))
                self.db.execute("DELETE FROM document_records WHERE ruta=?", (relative,))
                self._record(relative, text)
                updated += 1
            for relative in old.keys() - set(files):
                for table, field in (("documents", "ruta"), ("documents_fts", "id"),
                                     ("links", "source"), ("document_records", "ruta")):
                    self.db.execute(f"DELETE FROM {table} WHERE {field}=?", (relative,))
                deleted += 1
        self.last_sync = datetime.now(timezone.utc).isoformat()
        excluded = self.db.execute("SELECT count(*) FROM documents WHERE excluded=1").fetchone()[0]
        return dict(updated=updated, deleted=deleted, total=len(files),
                    lastSync=self.last_sync, excluded=excluded)

    def _record(self, relative: str, text: str):
        value = metadata(relative, text)
        if value is not None:
            self.db.execute("INSERT OR REPLACE INTO document_records VALUES(?,?,?,?,?)",
                            (relative, record_kind(relative), value["id"], value.get("proyecto", ""),
                             json.dumps(value, ensure_ascii=False)))

    @contextmanager
    def snapshot(self):
        if self.db.in_transaction:
            yield self
            return
        with self.db:
            self.db.execute("BEGIN")
            yield self

    def cached_text(self, relative: str) -> str:
        _, relative = self.store.path(relative)
        row = self.db.execute("SELECT body,excluded FROM documents WHERE ruta=?", (relative,)).fetchone()
        if row is None:
            return ""
        if row["excluded"] or not isinstance(row["body"], str):
            raise MarkdownError(503, "Documento de ficha no disponible; conserva el indice y revisa la nota")
        return row["body"].removeprefix("\ufeff")

    def project_source(self, *, shared: bool = False, project: str = "", include_parts: bool = False) -> ProjectSource:
        with self.snapshot():
            return self._project_source(shared=shared, project=project, include_parts=include_parts)

    def _project_source(self, *, shared: bool, project: str, include_parts: bool) -> ProjectSource:
        documents = {}
        for row in self.db.execute("""SELECT ruta,body,excluded FROM documents
            WHERE ruta='00_STATUS_CLIENTE.md'
                OR ruta GLOB '02_Requisitos_y_Consultoria/REQ-*.md'
                OR ruta GLOB '03_Arquitectura_y_Codigo/TEC-*.md'
                OR (? AND ruta GLOB '03_Arquitectura_y_Codigo/partes/*-parte*.md')
            ORDER BY ruta COLLATE BINARY""", (include_parts,)):
            if not (row["ruta"] == "00_STATUS_CLIENTE.md" or re.fullmatch(
                    r"(?:(?:02_Requisitos_y_Consultoria/REQ-|03_Arquitectura_y_Codigo/TEC-)[^/]*"
                    r"|03_Arquitectura_y_Codigo/partes/[0-9]{4}-[0-9]{2}-[0-9]{2}-parte[^/]*)\.md",
                    row["ruta"])):
                continue
            if row["excluded"]:
                raise MarkdownError(503, "Documento estructurado demasiado grande; no se puede calcular el modelo")
            documents[row["ruta"]] = row["body"].removeprefix("\ufeff")
        records = self._record_source(shared=shared, project=project, include_specs=True)
        return ProjectSource(documents, records.tasks, records.specs, records.excluded_task_ids, records.task_times)

    def task_source(self, *, shared: bool = False, project: str = "") -> ProjectSource:
        with self.snapshot():
            return self._record_source(shared=shared, project=project, include_specs=False)

    def _record_source(self, *, shared: bool, project: str, include_specs: bool) -> ProjectSource:
        tasks, specs, times = [], [], {}
        rows = self.db.execute("""SELECT r.ruta,r.kind,r.metadata,d.excluded,d.mtime FROM document_records r
            JOIN documents d ON d.ruta=r.ruta
            WHERE r.kind='task' OR (? AND r.kind='spec')
            ORDER BY CASE json_extract(r.metadata,'$.k') WHEN 'pending' THEN 0
                WHEN 'done' THEN 1 WHEN 'blocked' THEN 2 WHEN 'discarded' THEN 3 ELSE 4 END,
                r.ruta COLLATE BINARY""", (include_specs,))
        for row in rows:
            if row["excluded"]:
                raise MarkdownError(503, "Documento estructurado demasiado grande; no se puede calcular el modelo")
            try:
                record = json.loads(row["metadata"])
                if not isinstance(record, dict) or not isinstance(record.get("id"), str):
                    raise ValueError
            except ValueError:
                raise MarkdownError(503, "Metadata del indice no valida; conserva la base para diagnostico") from None
            if row["kind"] == "task":
                if record.get("k") not in ("pending", "done", "blocked", "discarded", "waiting") or not isinstance(
                    record.get("archivo"), str
                ):
                    raise MarkdownError(503, "Metadata de tarea no valida; conserva la base para diagnostico")
                tasks.append(record)
                times[f"{record['k']}/{record['archivo']}"] = row["mtime"]
            elif row["kind"] == "spec":
                specs.append((row["ruta"], record))
        excluded = frozenset(record["id"] for record in tasks
                             if shared and project and record.get("proyecto")
                             and record["proyecto"] != project)
        return ProjectSource({}, [record for record in tasks if record["id"] not in excluded],
                             [record for _, record in sorted(specs)], excluded, times)

    @staticmethod
    def pagination(offset=0, limit=200) -> tuple[int, int]:
        for value in (offset, limit):
            if (isinstance(value, bool) or len(str(value)) > 16
                    or not str(value).isascii() or not str(value).isdigit()):
                raise MarkdownError(400, "Paginacion no valida")
        offset, limit = int(offset), int(limit)
        if offset > 2**53 - 1 or not 1 <= limit <= 500:
            raise MarkdownError(400, "Paginacion no valida")
        return offset, limit

    def _page(self, rows, key: str, offset: int, total: int, **extra) -> dict:
        return {key: rows, "total": total,
                "nextOffset": offset + len(rows) if offset + len(rows) < total else None,
                "lastSync": self.last_sync, **extra}

    def files(self) -> list[str]:
        return [row[0] for row in self.db.execute("SELECT ruta FROM documents ORDER BY ruta COLLATE BINARY")]

    def list(self, offset=0, limit=200) -> dict:
        offset, limit = self.pagination(offset, limit)
        total = self.db.execute("SELECT count(*) FROM documents").fetchone()[0]
        rows = [row[0] for row in self.db.execute(
            "SELECT ruta FROM documents ORDER BY ruta COLLATE BINARY LIMIT ? OFFSET ?", (limit, offset),
        )]
        return self._page(rows, "ficheros", offset, total)

    def search(self, query: str, offset=0, limit=200) -> dict:
        offset, limit = self.pagination(offset, limit)
        text = fold(str(query or "").strip()[:200])
        if len(text) < 2:
            return dict(resultados=[], total=0, nextOffset=None)
        use_fts = len(text) >= 3 and not any(ord(char) < 32 for char in text)
        source = "documents d JOIN documents_fts f ON f.id=d.ruta" if use_fts else "documents d"
        where = ("documents_fts MATCH ? AND " if use_fts else "") + (
            "(instr(d.path_fold,?)>0 OR instr(d.body_fold,?)>0)"
        )
        args = ['"' + text.replace('"', '""') + '"', text, text] if use_fts else [text, text]
        total = self.db.execute(f"SELECT count(*) FROM {source} WHERE {where}", args).fetchone()[0]
        rows = self.db.execute(
            f"SELECT d.ruta,d.body FROM {source} WHERE {where} ORDER BY d.ruta COLLATE BINARY LIMIT ? OFFSET ?",
            [*args, limit, offset],
        )
        matches = [dict(ruta=row["ruta"], linea=next(
            (line.strip()[:160] for line in row["body"].split("\n") if text in fold(line)), "",
        )) for row in rows]
        return self._page(matches, "resultados", offset, total)

    def resolve(self, name: str) -> dict:
        name = fold(str(name or "").strip())
        if name.endswith(".md"):
            name = name[:-3]
        files = self.files()
        exact = [path for path in files if fold(path[:-3]) == name]
        matches = exact or [path for path in files if fold(stem(path)) == name]
        return dict(ruta=matches[0] if len(matches) == 1 else None, candidatos=matches)

    def backlinks(self, ruta: str, offset=0, limit=200) -> dict:
        offset, limit = self.pagination(offset, limit)
        _, relative = self.store.path(ruta)
        short, full = fold(stem(relative)), fold(relative[:-3])
        ambiguous = sum(fold(stem(path)) == short for path in self.files()) > 1
        args = (full, full if ambiguous else short, relative)
        where = "target IN (?,?) AND source<>?"
        total = self.db.execute(f"SELECT count(DISTINCT source) FROM links WHERE {where}", args).fetchone()[0]
        rows = [row[0] for row in self.db.execute(
            f"SELECT DISTINCT source FROM links WHERE {where} ORDER BY source COLLATE BINARY LIMIT ? OFFSET ?",
            (*args, limit, offset),
        )]
        return self._page(rows, "ficheros", offset, total, ambiguo=ambiguous)
