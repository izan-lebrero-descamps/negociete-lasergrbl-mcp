"""Private, operator-chosen workspace. No arbitrary paths in tool inputs."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import stat
import tempfile

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", re.ASCII)
JOBID = re.compile(r"[0-9a-f]{24}", re.ASCII)
MAX_BYTES = 16_000_000

def sha(data):
    return hashlib.sha256(data).hexdigest()

def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)+"\n").encode()

def regular(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Solo se admiten archivos regulares; no enlaces ni dispositivos")
    return info

class Workspace:
    def __init__(self, path):
        self.root = Path(path).expanduser().resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        for label in ("inbox", "outbox", "jobs", "logs"):
            directory = self.root / label
            directory.mkdir(mode=0o700, exist_ok=True)
            self.directory(label)

    def directory(self, label):
        d = self.root / label
        info = d.lstat()
        if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("Carpeta de trabajo inválida")
        return d

    def read(self, name, suffixes, max_bytes=MAX_BYTES):
        if not NAME.fullmatch(name) or name.endswith(".") or Path(name).suffix.lower() not in suffixes:
            raise ValueError("Nombre simple en inbox y extensión admitida requeridos")
        # Reject Windows device aliases even on Unix to keep bundles portable.
        if name.split(".")[0].upper() in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(10)),*(f"LPT{i}" for i in range(10))}:
            raise ValueError("Nombre reservado")
        path = self.directory("inbox") / name
        before = regular(path)
        if before.st_size > max_bytes:
            raise ValueError("Archivo demasiado grande")
        fd = os.open(path, os.O_RDONLY | getattr(os,"O_NOFOLLOW",0) | getattr(os,"O_NONBLOCK",0) | getattr(os,"O_BINARY",0))
        with os.fdopen(fd,"rb") as f:
            after = os.fstat(f.fileno())
            if not stat.S_ISREG(after.st_mode) or not os.path.samestat(before,after):
                raise ValueError("El archivo cambió al abrirlo")
            data = f.read(max_bytes + 1)
        if len(data) > max_bytes: raise ValueError("Archivo demasiado grande")
        return data

    def output(self, label, extension, data):
        filename = f"{label}-{sha(data)[:24]}{extension}"
        dest = self.directory("outbox") / filename
        if not dest.exists() and not dest.is_symlink():
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
                temp = Path(f.name)
                try:
                    f.write(data)
                    f.close()
                    try: os.link(temp, dest)
                    except FileExistsError: pass
                finally: temp.unlink(missing_ok=True)
        if regular(dest).st_size != len(data) or dest.read_bytes() != data:
            raise ValueError("Conflicto en archivo de salida; no se sobrescribe")
        return {"file":"outbox/"+filename, "sha256":sha(data), "bytes":len(data)}

    def log(self, tool, ok, reason=None):
        d = self.directory("logs")
        path = d/"actions.jsonl"
        if path.exists() or path.is_symlink():
            if regular(path).st_size > 5_000_000:
                raise ValueError("Registro lleno; archívalo antes de seguir")
        row = dict(time=datetime.now(timezone.utc).isoformat(), tool=tool, ok=ok, reason=reason)
        with path.open("ab") as f:
            f.write(json_bytes_compact(row))

def json_bytes_compact(value):
    return (json.dumps(value,ensure_ascii=False,separators=(",",":"))+"\n").encode()
