"""Fail-closed static checker for a deliberately small GRBL subset."""
from dataclasses import dataclass
from math import hypot, isfinite
import re

TOKEN = re.compile(r"[A-Z][+-]?(?:\d+(?:\.\d+)?|\.\d+)", re.ASCII)
MAX_LINES = 30000

@dataclass(frozen=True)
class Envelope:
    min_x: float
    min_y: float
    max_x: float
    max_y: float
    max_feed: float
    max_s: int
    rapid_feed: float
    max_passes: int

    def __post_init__(self):
        if not all(type(v) in (float, int) and isfinite(v) for v in vars(self).values()):
            raise ValueError("Límites numéricos finitos requeridos")
        if not (0 <= self.min_x < self.max_x <= 410 and 0 <= self.min_y < self.max_y <= 400
                and 0.0001 <= self.max_feed <= 1_000_000 and 0.0001 <= self.rapid_feed <= 1_000_000
                and type(self.max_s) is int and self.max_s > 0
                and type(self.max_passes) is int and 1 <= self.max_passes <= 20):
            raise ValueError("Límites inválidos para el área nominal del proyecto")

def inspect(text: str, limits: Envelope, origin=(0.0, 0.0)) -> dict:
    x, y = origin
    def inside(a, b):
        return limits.min_x <= a <= limits.max_x and limits.min_y <= b <= limits.max_y
    if not inside(x, y):
        raise ValueError("Posición inicial simulada fuera del área")
    if any(ord(c) < 32 and c not in "\n\r\t" or ord(c) == 127 for c in text):
        raise ValueError("Caracter de control no admitido")
    lines = text.splitlines()
    if not text.isascii() or not (1 <= len(lines) <= MAX_LINES):
        raise ValueError("G-code ASCII de 1 a 30 000 líneas requerido")
    mm = absolute = units_per_minute = mode = safe_start = False
    s = feed = distance = powered_mm = seconds = 0.0
    bounds = [x, y, x, y]
    moves, normalized = [], []
    max_repeated_segment = 0
    repeats = {}
    power_blocks = 0
    for i, raw in enumerate(lines, 1):
        try:
            if len(raw) > 160:
                raise ValueError("Línea demasiado larga")
            line = raw.partition(";")[0].strip().upper()
            if not line:
                continue
            # Comments are stripped on export; reject all hardware meta syntax in code.
            if not safe_start:
                if line != "M5":
                    raise ValueError("La primera instrucción debe ser M5")
                safe_start = True
            if line in {"G21", "G90", "G94", "M5", "M4 S0"}:
                if line == "G21": mm = True
                if line == "G90": absolute = True
                if line == "G94": units_per_minute = True
                if line == "M5": mode = False
                if line == "M4 S0":
                    if not (mm and absolute and units_per_minute) or mode:
                        raise ValueError("M4 requiere G21/G90/G94 y una sesión de potencia cerrada")
                    mode, s = True, 0.0
                    power_blocks += 1
                normalized.append(line)
                continue
            if not (mm and absolute and units_per_minute):
                raise ValueError("Faltan G21, G90 o G94")
            compact = line.replace(" ", "").replace("\t", "")
            tokens = TOKEN.findall(compact)
            if "".join(tokens) != compact or not tokens or tokens[0] not in ("G0", "G1"):
                raise ValueError("Solo se admiten G0/G1 explícitos, G21, G90, G94, M4 S0 y M5")
            opcode = tokens.pop(0)
            fields = {}
            for token in tokens:
                word, value = token[0], float(token[1:])
                if word not in "XYFS" or word in fields or not isfinite(value):
                    raise ValueError("Palabra no permitida, duplicada o no finita")
                if len(token) > 15 or ("." in token and len(token.split(".")[1]) > 4):
                    raise ValueError("Precisión o longitud excesiva")
                fields[word] = value
            if not fields.keys() & {"X", "Y"} or (opcode == "G0" and (mode or fields.keys() & {"F", "S"})):
                raise ValueError("Se requiere posición XY y M5 antes de G0")
            if "F" in fields:
                feed = fields["F"]
            if "S" in fields:
                s = fields["S"]
                if not 0 <= s <= limits.max_s or not s.is_integer():
                    raise ValueError("S debe ser entero y estar dentro del límite declarado")
            if opcode == "G1" and (not 0 < feed <= limits.max_feed or "F" not in fields):
                raise ValueError("Cada G1 necesita F explícito dentro del límite")
            if mode and "S" not in fields:
                raise ValueError("Cada G1 con M4 necesita S explícito")
            if not mode and "S" in fields:
                raise ValueError("S solo se admite dentro de un bloque M4")
            a, b = fields.get("X", x), fields.get("Y", y)
            if not inside(a, b):
                raise ValueError("Coordenadas fuera del área")
            d = hypot(a-x, b-y)
            powered = opcode == "G1" and mode and s > 0
            if powered and not d:
                raise ValueError("Movimiento con potencia sin desplazamiento")
            if powered:
                pair = tuple(sorted(((x, y), (a, b))))
                repeats[pair] = repeats.get(pair, 0) + 1
                max_repeated_segment = max(max_repeated_segment, repeats[pair])
                if max_repeated_segment > limits.max_passes:
                    raise ValueError("Segmento exacto repetido por encima de max_passes")
                powered_mm += d
            distance += d
            seconds += 60*d/(limits.rapid_feed if opcode == "G0" else feed)
            if d:
                moves.append((x, y, a, b, powered))
            bounds = [min(bounds[0], a), min(bounds[1], b), max(bounds[2], a), max(bounds[3], b)]
            x, y = a, b
            normalized.append(opcode + " " + " ".join(tokens))
        except ValueError as exc:
            raise ValueError(f"Línea {i}: {exc}") from exc
    if not moves or mode or not normalized or normalized[-1] != "M5":
        raise ValueError("Programa sin recorrido o sin M5 final")
    return {"bounds_mm": bounds, "distance_mm": round(distance, 3),
            "powered_distance_mm": round(powered_mm, 3), "ideal_seconds": round(seconds, 3),
            "power_blocks": power_blocks, "max_exact_segment_repeats": max_repeated_segment,
            "moves": moves, "normalized": "\n".join(normalized)+"\n",
            "simulated_origin_mm": origin, "physical_origin_verified": False}
