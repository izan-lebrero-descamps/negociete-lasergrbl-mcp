"""Offline operator handoff. No driver, GUI launch, or physical approval."""
import argparse
import json
from pathlib import Path
import re
import sys
import tempfile
import os

from .gcode import Envelope
from .simulator import run, preview as render_preview
from .workspace import Workspace, JOBID, regular, sha

MANIFEST = re.compile(r"handoff-([a-f0-9]{24})-([a-f0-9]{24})\.json")
TRAIL = re.compile(r"toolpath-([a-f0-9]{24})\.gcode\.review\.txt")
PREVIEW = re.compile(r"preview-([a-f0-9]{24})\.svg")

def bounded(path, limit):
    if regular(path).st_size > limit:
        raise ValueError("Archivo de revisión demasiado grande")
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    if len(raw) > limit:
        raise ValueError("Archivo de revisión demasiado grande")
    return raw

def asset(ws, ref, pattern, limit):
    match = re.fullmatch(r"outbox/([^/\\]+)", ref["file"])
    if not match or not (filename := pattern.fullmatch(match[1])):
        raise ValueError("Referencia de paquete fuera de outbox o nombre inesperado")
    p = ws.directory("outbox")/match[1]
    raw = bounded(p, limit)
    digest = sha(raw)
    if ref["sha256"] != digest or ref["bytes"] != len(raw) or filename[1] != digest[:24]:
        raise ValueError("Tamaño o huella del archivo no coinciden con el manifiesto")
    return raw, p

def inspect_manifest(ws, name, limits, origin):
    match = MANIFEST.fullmatch(name)
    if not match:
        raise ValueError("Indica solamente el nombre handoff-… .json, no una ruta")
    raw = bounded(ws.directory("outbox")/name, 128_000)
    if sha(raw)[:24] != match[2]:
        raise ValueError("Manifiesto alterado o renombrado")
    manifest = json.loads(raw)
    if manifest["job_id"] != match[1] or manifest["status"] != "offline_review_only":
        raise ValueError("No es un manifiesto de revisión de Negociete")
    if manifest["operator_approval"] is not False or manifest["physical_execution"] is not False:
        raise ValueError("El manifiesto no puede conceder aprobación ni registrar ejecución")
    original_limits = Envelope(**manifest["limits"])
    if tuple(manifest["summary"]["simulated_origin_mm"]) != origin:
        raise ValueError("La posición inicial de revisión no coincide. Regenera la vista con la posición de trabajo correcta.")
    if not (limits.min_x >= original_limits.min_x and limits.min_y >= original_limits.min_y
            and limits.max_x <= original_limits.max_x and limits.max_y <= original_limits.max_y
            and limits.max_feed <= original_limits.max_feed and limits.max_s <= original_limits.max_s
            and limits.max_passes <= original_limits.max_passes):
        raise ValueError("Los límites locales deben ser iguales o más restrictivos que los del borrador")
    gcode, _ = asset(ws,manifest["gcode_review"],TRAIL,5_000_000)
    preview_bytes, preview = asset(ws,manifest["preview"],PREVIEW,8_000_000)
    if preview_bytes != render_preview(run(gcode.decode("ascii"),original_limits,origin),original_limits):
        raise ValueError("La vista SVG no corresponde a la trayectoria del borrador")
    result = run(gcode.decode("ascii"),limits,origin)
    # Recompile from trusted parser output; do not copy any original comments.
    nc = ("; OFFLINE REVIEW - NOT PHYSICALLY VERIFIED\n"+result["normalized"]).encode("ascii")
    return match[1], preview, result, nc

def config(path):
    doc=json.loads(bounded(path,20_000))
    if set(doc) != {"limits","initial_position_mm"}:
        raise ValueError("El archivo local debe contener limits e initial_position_mm")
    origin=doc["initial_position_mm"]
    if not isinstance(origin,list) or len(origin)!=2 or not all(type(v) in (float,int) for v in origin):
        raise ValueError("initial_position_mm debe ser una pareja numérica XY")
    return Envelope(**doc["limits"]),tuple(origin)

def write_once(folder, job, data):
    folder.mkdir(mode=0o700,exist_ok=True)
    if folder.is_symlink() or getattr(folder.lstat(),"st_file_attributes",0) & 0x400:
        raise ValueError("La carpeta operator no puede ser un enlace")
    dest = folder/f"operator-{job}.nc"
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
        tmp_path=Path(tmp.name)
        try:
            tmp.write(data)
            tmp.close()
            try:
                os.link(tmp_path,dest)
            except FileExistsError:
                if bounded(dest,5_000_000) != data:
                    raise ValueError("Ya existe una salida distinta; no se sobrescribe")
                return dest,False
        finally:
            tmp_path.unlink(missing_ok=True)
    return dest,True

def main(argv=None):
    cli=argparse.ArgumentParser(description="Revisa un paquete Negociete de forma offline. No inicia una máquina.")
    cli.add_argument("--workspace",required=True,type=Path,help="Carpeta raíz de Negociete")
    cli.add_argument("--manifest",required=True,help="Nombre del handoff JSON que devolvió MCP")
    cli.add_argument("--config",required=True,type=Path,help="Archivo local de límites y posición inicial de revisión")
    cli.add_argument("--export",action="store_true",help="Solicita exportar .nc en una terminal interactiva; nunca ejecuta")
    args=cli.parse_args(argv)
    try:
        # A non-interactive caller cannot use this command's export flow.
        # This is a UX check, not an authentication mechanism or physical safety interlock.
        if args.export and not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise ValueError("La exportación requiere una terminal interactiva")
        ws=Workspace(args.workspace)
        limits,origin=config(args.config)
        job,preview,result,nc=inspect_manifest(ws,args.manifest,limits,origin)
        print(f"Trabajo: {job}\nVista revisada por hash: {preview}")
        print(f"XY inicial declarado: {origin} | Extremos XY: {result['bounds_mm']}")
        print(f"Recorrido: {result['distance_mm']} mm | Tramos con S > 0: {result['powered_distance_mm']} mm")
        print(f"Tiempo ideal: {result['ideal_seconds']} s | SHA-256 de salida: {sha(nc)}")
        print("Sin verificación del origen, potencia real, máquina o material. Nada se ha enviado por USB.")
        if not args.export: return 0
        print("Abre el SVG y comprueba dimensiones, fijaciones, origen y parámetros antes de exportar.")
        token=f"EXPORTAR {job[-6:]}"
        if input(f"Para guardar solo el archivo .nc, escribe {token}: ").strip()!=token:
            print("Cancelado. No se ha escrito ningún .nc.")
            return 1
        path,created=write_once(ws.root/"operator",job,nc)
        print(f"{'Exportado' if created else 'Ya existía, sin sobrescribir'}: {path}")
        print("Inspecciónalo en LaserGRBL con la grabadora desconectada. No se ha iniciado ningún movimiento.")
        return 0
    except (ValueError,TypeError,KeyError,OSError,EOFError) as exc:
        print(f"Exportación no realizada: {exc}",file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nCancelado.",file=sys.stderr)
        return 130

if __name__=="__main__":
    raise SystemExit(main())
