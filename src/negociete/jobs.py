"""Immutable job drafts and deterministic rectangular layout."""
from dataclasses import asdict, dataclass
import json
from math import isfinite
from .design import read_svg
from .gcode import Envelope
from .simulator import run
from .workspace import JOBID, json_bytes, regular, sha

GEXT = {".nc",".cnc",".tap",".gcode",".ngc",".txt"}
OPERATIONS = {"engraving", "cutting", "photo"}
NAMES = {"abedul-3mm","tilo","grabado-foto","grabado-vectorial","corte-vectorial"}

@dataclass(frozen=True)
class Parameters:
    speed_mm_min: float
    power_s: int
    passes: int
    resolution_dpi: float | None = None
    line_spacing_mm: float | None = None

    def check(self, limits):
        if not (isfinite(self.speed_mm_min) and 0 < self.speed_mm_min <= limits.max_feed
                and type(self.power_s) is int and 0 <= self.power_s <= limits.max_s
                and type(self.passes) is int and 1 <= self.passes <= limits.max_passes):
            raise ValueError("Velocidad, potencia S o pasadas exceden los límites declarados")
        for value in (self.resolution_dpi,self.line_spacing_mm):
            if value is not None and not (isfinite(value) and value > 0):
                raise ValueError("Resolución y separación deben ser positivas")

class Jobs:
    def __init__(self, ws): self.ws = ws

    def store(self, doc):
        data = json_bytes(doc)
        ident = sha(data)[:24]
        filepath = self.ws.output("draft",".json",data)["file"]
        return {"job_id":ident,"draft":filepath,"status":"draft_offline","physical_execution":False}

    def load(self, job):
        if not JOBID.fullmatch(job): raise ValueError("Identificador de trabajo inválido")
        path = self.ws.directory("outbox")/f"draft-{job}.json"
        if regular(path).st_size > 32_000: raise ValueError("Borrador demasiado grande")
        raw = path.read_bytes()
        if sha(raw)[:24] != job: raise ValueError("Borrador alterado")
        return json.loads(raw)

    def geometry(self, doc):
        suffixes = {".svg"} if doc["kind"] == "svg" else GEXT
        data = self.ws.read(doc["source"], suffixes, 3_000_000)
        if sha(data) != doc["source_sha256"]:
            raise ValueError("El original cambió; crea otro borrador")
        return read_svg(data) if doc["kind"] == "svg" else data.decode("ascii")

    def create(self, source, kind, limits, initial_x, initial_y):
        if kind not in {"svg","gcode"}: raise ValueError("Tipo admitido: svg o gcode")
        if not (limits.min_x <= initial_x <= limits.max_x and limits.min_y <= initial_y <= limits.max_y):
            raise ValueError("Posición inicial simulada fuera del área")
        blob = self.ws.read(source,{".svg"} if kind=="svg" else GEXT, 3_000_000)
        doc = {"v":1, "source":source,"kind":kind,"source_sha256":sha(blob),
               "limits":asdict(limits),"initial_position":[initial_x,initial_y],
               "layout":{"columns":1,"rows":1,"gap_mm":0,"x_mm":limits.min_x,"y_mm":limits.min_y},
               "parameters":None,"material":None,"operation":None}
        self.geometry(doc)
        return self.store(doc)

    def parameters(self, job, params, operation):
        doc = self.load(job)
        if doc["kind"] != "svg" or operation not in {"engraving","cutting"}:
            raise ValueError("Parámetros solo en borradores SVG de grabado/corte lineal")
        params.check(Envelope(**doc["limits"]))
        return self.store({**doc, "parameters":asdict(params),"operation":operation})

    def material(self, job, filename):
        doc = self.load(job)
        if doc["kind"] != "svg": raise ValueError("Un perfil no puede cambiar G-code importado")
        try:
            profile = json.loads(self.ws.read(filename,{".json"},32_000),
                                 parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Constante JSON no válida")))
            if set(profile) != {"name","evidence","operation","parameters"}: raise ValueError("Campos de perfil incorrectos")
            if profile["name"] not in NAMES or profile["operation"] not in OPERATIONS: raise ValueError("Perfil desconocido")
            evidence = profile["evidence"]
            if not isinstance(evidence,dict) or set(evidence)!={"status","operator_note"} or evidence["status"] not in {"unverified","experimental","operator_attested"}:
                raise ValueError("Evidencia inválida")
            if not isinstance(evidence["operator_note"],str) or len(evidence["operator_note"])>1000 or (evidence["status"]=="operator_attested" and not evidence["operator_note"].strip()):
                raise ValueError("Nota del operador inválida")
            if profile["parameters"] is not None:
                if profile["operation"] == "photo":
                    raise ValueError("Perfil foto: no se aplica a G-code vectorial")
                params = Parameters(**profile["parameters"])
                params.check(Envelope(**doc["limits"]))
            else:
                params = None
        except (TypeError, KeyError) as e:
            raise ValueError("Formato de perfil inválido") from e
        return self.store({**doc,"material":profile,"parameters":asdict(params) if params else None,"operation":profile["operation"]})

    def layout(self, job, columns, rows, gap_mm, x_mm, y_mm):
        doc = self.load(job)
        if doc["kind"]!="svg" or not(1<=columns<=25 and 1<=rows<=25 and columns*rows<=100 and gap_mm>=0):
            raise ValueError("Rejilla SVG de 1 a 100 piezas, separación no negativa")
        doc = {**doc,"layout":dict(columns=columns,rows=rows,gap_mm=gap_mm,x_mm=x_mm,y_mm=y_mm)}
        self.usage(doc)
        return self.store(doc)

    def usage(self, doc):
        if doc["kind"]!="svg": raise ValueError("El G-code no conserva dimensiones de material o pieza")
        w,h,_ = self.geometry(doc)
        l = doc["layout"]
        cols,rows,gap,x,y = (l[a] for a in ("columns","rows","gap_mm","x_mm","y_mm"))
        mw,mh = cols*w+(cols-1)*gap, rows*h+(rows-1)*gap
        limits=Envelope(**doc["limits"])
        if not (limits.min_x <= x and limits.min_y <= y and x+mw <= limits.max_x and y+mh <= limits.max_y):
            raise ValueError("La rejilla rectangular excede el área declarada")
        return {"design_mm":[w,h],"piece_count":rows*cols,"required_rectangle_mm":[mw,mh],
                "bounding_rectangle_mm2":round(mw*mh,4),"sum_piece_rectangles_mm2":round(w*h*cols*rows,4),
                "origin_of_layout_mm":[x,y],"kerf_included":False,"shape_optimized":False}

    def simulate(self, job):
        doc=self.load(job)
        limits=Envelope(**doc["limits"])
        geo = self.geometry(doc)
        if doc["kind"]=="gcode":
            return doc,limits,run(geo,limits,tuple(doc["initial_position"]))
        if doc["parameters"] is None: raise ValueError("Faltan parámetros elegidos por el operador")
        params=Parameters(**doc["parameters"])
        params.check(limits)
        self.usage(doc)
        w,h,paths=geo
        lay=doc["layout"]
        if sum(len(path)+3 for path in paths)*lay["columns"]*lay["rows"]*params.passes+5>30000:
            raise ValueError("Trayectoria generada demasiado grande")
        out=["M5","G21","G90","G94"]
        for _ in range(params.passes):
            for row in range(lay["rows"]):
                for col in range(lay["columns"]):
                    ox=lay["x_mm"]+col*(w+lay["gap_mm"])
                    oy=lay["y_mm"]+row*(h+lay["gap_mm"])
                    for path in paths:
                        # SVG Y points down, GRBL work Y up. Round before validating.
                        xy = [(round(ox+x,4),round(oy+h-y,4)) for x,y in path]
                        words=lambda point: f"X{point[0]:.4f} Y{point[1]:.4f}"
                        out += ["G0 "+words(xy[0]),"M4 S0"]
                        out += [f"G1 {words(b)} F{params.speed_mm_min:.4f} S{params.power_s}" for a,b in zip(xy,xy[1:]) if a!=b]
                        out += ["M5"]
        out += ["M5"]
        return doc,limits,run("\n".join(out),limits,tuple(doc["initial_position"]))
