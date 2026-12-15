"""Public MCP interface. This module has no physical-control capability."""
from functools import wraps
from importlib.metadata import version
from pathlib import Path
import json
import os
import platform
import sys
from mcp.server.fastmcp import FastMCP
from .design import MAX_IMAGE_BYTES, MAX_SVG_BYTES, image_variant, read_image, read_svg
from .gcode import Envelope
from .jobs import GEXT, Jobs, Parameters
from .lasergrbl_viewer import LaserGRBLViewer
from .simulator import preview, public_summary, run
from .workspace import Workspace, json_bytes, regular, sha

UNAVAILABLE={
    "get_machine_info":"No se consulta firmware ni electrónica.",
    "get_machine_status":"No existe telemetría real en esta versión.",
    "get_machine_settings":"No se consulta ni modifica la configuración de GRBL.",
    "get_job_progress":"No hay avance real; simulate_job calcula el recorrido offline.",
    "request_job_pause":"Usa exclusivamente el control presencial; MCP no envía pausa.",
    "request_job_abort":"Usa exclusivamente el control presencial; MCP no envía parada.",
}

def build(workspace):
    ws, mcp = Workspace(workspace), FastMCP("Negociete — LaserGRBL offline")
    jobs = Jobs(ws)
    viewer = LaserGRBLViewer(ws)

    def tool(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                result = fn(*args,**kwargs)
            except (ValueError,TypeError,OSError) as exc:
                # The record intentionally omits filenames and arbitrary payloads.
                ws.log(fn.__name__,False,type(exc).__name__)
                detail = str(exc) if isinstance(exc,ValueError) else (
                    "No existe el archivo en la carpeta esperada" if isinstance(exc,FileNotFoundError)
                    else "Error de acceso o de formato; consulta el manual")
                raise ValueError(detail) from None
            ws.log(fn.__name__,True)
            return result
        mcp.add_tool(wrapper)
        return wrapper

    @tool
    def get_system_info() -> dict:
        """Muestra modo, sistema y versión del servidor; no datos de la controladora."""
        return {"mode":"simulation","hardware_access":False,"physical_execution_possible":False,
                "os":platform.system(),"python":platform.python_version(),
                "server_version":version("negociete-lasergrbl-mcp"),
                "workspace":str(ws.root),"lasergrbl_open_available":viewer.availability()[0],
                "unavailable_tools":sorted(UNAVAILABLE)}

    @tool
    def get_lasergrbl_version(name: str = "LaserGRBL.exe") -> dict:
        """Lee FILEVERSION de una copia local en inbox; no ejecuta ni detecta instalaciones."""
        import pefile
        try:
            data = ws.read(name,{".exe"}, 48_000_000)
        except FileNotFoundError:
            return {"available":False,"reason":"No se encontró la copia del ejecutable en inbox."}
        try:
            with pefile.PE(data=data,fast_load=True) as pe:
                pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
                fixed = getattr(pe,"VS_FIXEDFILEINFO",None)
                if not fixed: return {"available":False,"reason":"El ejecutable no tiene FILEVERSION."}
                f=fixed[0]
                v=f"{f.FileVersionMS>>16}.{f.FileVersionMS&65535}.{f.FileVersionLS>>16}.{f.FileVersionLS&65535}"
                return {"available":True,"version":v,"sha256":sha(data),"source":"PE FILEVERSION; no confirma instalación ni identidad"}
        except pefile.PEFormatError:
            raise ValueError("El archivo no es un PE válido") from None

    @tool
    def detect_serial_ports() -> dict:
        """Enumera nombres del SO sin abrir dispositivos. No identifica la Atomstack."""
        if sys.platform=="win32":
            import winreg
            ports=[]
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
                    for i in range(winreg.QueryInfoKey(key)[1]):
                        ports.append(winreg.EnumValue(key,i)[1])
            except FileNotFoundError: pass
        elif sys.platform.startswith("linux"):
            ports=[str(p) for pattern in ("ttyUSB*","ttyACM*","serial/by-id/*") for p in Path("/dev").glob(pattern)]
        else:
            return {"available":False,"ports_opened":False,"reason":"Enumeración no implementada para este SO."}
        return {"available":True,"ports":sorted(set(ports)),"ports_opened":False,"machine_identified":False}

    @tool
    def import_svg(name: str) -> dict:
        """Inspecciona un SVG lineal en inbox, sin procesar referencias externas."""
        data=ws.read(name,{".svg"},MAX_SVG_BYTES)
        w,h,paths=read_svg(data)
        return {"name":name,"size_mm":[w,h],"paths":len(paths),"sha256":sha(data)}

    @tool
    def import_image(name: str) -> dict:
        """Inspecciona PNG/JPEG en inbox; sus píxeles no fijan tamaño físico."""
        data=ws.read(name,{".png",".jpg",".jpeg"},MAX_IMAGE_BYTES)
        im=read_image(data)
        return {"name":name,"size_px":list(im.size),"sha256":sha(data),"size_mm":None}

    @tool
    def import_gcode(name: str) -> dict:
        """Importa como texto ASCII; no lo valida, ejecuta ni lo envía a LaserGRBL."""
        data=ws.read(name,GEXT,3_000_000)
        if not data or not data.isascii(): raise ValueError("Se requiere G-code ASCII no vacío")
        return {"name":name,"sha256":sha(data),"lines":len(data.splitlines()),"validated":False}

    def raster(name):
        return read_image(ws.read(name,{".png",".jpg",".jpeg"},MAX_IMAGE_BYTES))

    @tool
    def convert_image_to_grayscale(name: str) -> dict:
        """Escribe una nueva imagen gris PNG en outbox."""
        return ws.output("grayscale",".png",image_variant(raster(name),"grayscale"))

    @tool
    def apply_dithering(name: str) -> dict:
        """Escribe una imagen de 1 bit con Floyd–Steinberg. No genera G-code raster."""
        return ws.output("dither",".png",image_variant(raster(name),"dither"))

    @tool
    def resize_design(name: str, width_px: int, height_px: int) -> dict:
        """Cambia el tamaño raster en píxeles (puede deformar si cambia la proporción)."""
        return ws.output("resize",".png",image_variant(raster(name),"resize",width=width_px,height=height_px))

    @tool
    def get_design_dimensions(name: str) -> dict:
        """Devuelve mm del SVG o píxeles de la imagen."""
        data=ws.read(name,{".svg",".png",".jpg",".jpeg"},MAX_IMAGE_BYTES)
        if Path(name).suffix.lower()==".svg": return {"mm":list(read_svg(data)[:2])}
        return {"px":list(read_image(data).size),"mm":None}

    @tool
    def create_job(name: str, kind: str, limits: Envelope, initial_x: float, initial_y: float) -> dict:
        """Crea un borrador inmutable; la posición inicial es una hipótesis de simulación."""
        return jobs.create(name,kind,limits,initial_x,initial_y)

    @tool
    def set_engraving_parameters(job_id: str, parameters: Parameters) -> dict:
        """Deriva un nuevo borrador de grabado vectorial con parámetros explícitos."""
        return jobs.parameters(job_id,parameters,"engraving")

    @tool
    def set_cutting_parameters(job_id: str, parameters: Parameters) -> dict:
        """Deriva un nuevo borrador de corte vectorial; no certifica el material."""
        return jobs.parameters(job_id,parameters,"cutting")

    @tool
    def set_material_profile(job_id: str, profile_filename: str) -> dict:
        """Carga un perfil JSON de inbox; sus declaraciones de evidencia jamás se verifican por software."""
        return jobs.material(job_id,profile_filename)

    @tool
    def arrange_multiple_pieces(job_id: str, columns: int, rows: int, gap_mm: float, x_mm: float, y_mm: float) -> dict:
        """Crea otro borrador con rejilla rectangular de SVG, GAP y esquina inferior izquierda."""
        return jobs.layout(job_id,columns,rows,gap_mm,x_mm,y_mm)

    @tool
    def calculate_material_usage(job_id: str) -> dict:
        """Calcula rectángulos de ocupación y cantidad; no incluye ancho de corte."""
        return jobs.usage(jobs.load(job_id))

    @tool
    def validate_gcode(job_id: str) -> dict:
        """Verifica el subconjunto estático y los límites declarados; no certifica origen ni material."""
        _,_,r=jobs.simulate(job_id)
        return {"valid_for_supported_subset":True,**public_summary(r)}

    @tool
    def check_work_area(job_id: str) -> dict:
        """Comprueba los segmentos modelados en el rectángulo declarado."""
        _,limit,r=jobs.simulate(job_id)
        return {"within_declared_area":True,"bounds_mm":r["bounds_mm"],
                "declared_area_mm":[limit.min_x,limit.min_y,limit.max_x,limit.max_y],
                "physical_origin_verified":False}

    @tool
    def estimate_job_duration(job_id: str) -> dict:
        """Estima tiempo ideal de recorrido; excluye aceleración, controlador y preparación."""
        _,_,r=jobs.simulate(job_id)
        return {"ideal_seconds":r["ideal_seconds"],"timing_kind":r["timing_kind"]}

    @tool
    def simulate_job(job_id: str) -> dict:
        """Simula el recorrido estático en memoria. Nunca interactúa con GRBL real."""
        _,_,r=jobs.simulate(job_id)
        return public_summary(r)

    @tool
    def create_job_preview(job_id: str) -> dict:
        """Escribe una vista SVG sin activos externos: rojo potencia, gris desplazamiento sin potencia."""
        _,l,r=jobs.simulate(job_id)
        return ws.output("preview",".svg",preview(r,l))

    def export(r):
        data=("; BORRADOR SIN VERIFICACION FISICA - NO EJECUTADO\n"+r["normalized"]).encode("ascii")
        return ws.output("toolpath",".gcode.review.txt",data)

    @tool
    def export_gcode(job_id: str) -> dict:
        """Exporta solo texto .gcode.review.txt para revisión humana. No abre LaserGRBL."""
        _,_,r=jobs.simulate(job_id)
        return {"status":"offline_review_only","can_start_from_mcp":False,**export(r)}

    @tool
    def prepare_job_for_operator(job_id: str) -> dict:
        """Entrega SVG, texto G-code y manifiesto con hashes. No concede aprobación física."""
        d,l,r=jobs.simulate(job_id)
        report={"job_id":job_id,"status":"offline_review_only",
                "operator_approval":False,"physical_execution":False,
                "source":d["source"],"source_sha256":d["source_sha256"],"limits":d["limits"],
                "parameters":d["parameters"],"material_claim":d["material"],
                "review":["Comparar parámetros con pruebas físicas del material",
                          "Verificar localmente origen y área útil real incluidas fijaciones",
                          "Revisar texto y trayectoria en LaserGRBL con máquina desconectada",
                          "Solo el operador puede decidir y actuar fuera del servidor"],
                "summary":public_summary(r),"gcode_review":export(r),
                "preview":ws.output("preview",".svg",preview(r,l))}
        out=ws.output(f"handoff-{job_id}",".json",json_bytes(report))
        return {"manifest":out,**report,
                "next_step":{"entry_point":"python -m negociete.operator_review",
                             "manifest_name":Path(out["file"]).name,
                             "use":"Revisión local offline; solo el operador inicia en LaserGRBL."}}

    @tool
    def open_job_in_lasergrbl(manifest_name: str) -> dict:
        """Solicita abrir un .nc ya exportado. No inicia el trabajo. Solo para revisión con la grabadora desconectada."""
        return viewer.request(manifest_name)

    @tool
    def get_job_status(job_id: str) -> dict:
        """Devuelve estado del borrador o paquete local. No indica estado del láser."""
        jobs.load(job_id)
        prepared=any(ws.directory("outbox").glob(f"handoff-{job_id}-*.json"))
        return {"job_id":job_id,"status":"offline_review_only" if prepared else "draft_offline",
                "machine_status":None,"physical_execution":False}

    @tool
    def get_job_history() -> dict:
        """Enumera hasta los últimos 50 borradores locales, no ejecuciones."""
        files=sorted(ws.directory("outbox").glob("draft-*.json"),key=lambda p:p.lstat().st_mtime,reverse=True)
        return {"mode":"offline","jobs":[p.stem[6:] for p in files[:50]],"truncated":len(files)>50}

    @tool
    def get_error_log() -> dict:
        """Devuelve los últimos 50 rechazos con tipo de error, sin comandos originales."""
        path=ws.directory("logs")/"actions.jsonl"
        if not path.exists(): return {"errors":[]}
        if regular(path).st_size>5_100_000: raise ValueError("Registro demasiado grande")
        rows=[json.loads(line) for line in path.read_bytes().splitlines()]
        return {"errors":[x for x in rows if not x["ok"]][-50:]}

    def make_unavailable(name,message):
        def not_available() -> dict:
            return {"available":False,"reason":message,"physical_action":False}
        not_available.__name__=name
        not_available.__doc__=message
        return tool(not_available)
    for name,message in UNAVAILABLE.items():
        make_unavailable(name,message)
    return mcp

def main():
    path=os.environ.get("NEGOCIETE_WORKSPACE")
    if not path or not Path(path).expanduser().is_absolute():
        raise SystemExit("Define NEGOCIETE_WORKSPACE con la ruta absoluta de una carpeta privada.")
    build(path).run(transport="stdio")

if __name__=="__main__":
    main()
