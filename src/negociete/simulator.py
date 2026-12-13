"""Geometry-only simulation: never emulates actual device status or timing."""
from .gcode import inspect

def run(text, limits, origin=(0.0,0.0)):
    result = inspect(text, limits, origin)
    return {**result, "mode":"simulation", "executed":False,
            "lasergrbl_connected":False, "position_kind":"assumed_work_coordinates",
            "timing_kind":"ideal_constant_speed_excludes_acceleration_controller_and_setup"}

def public_summary(result):
    return {k:v for k,v in result.items() if k not in ("moves","normalized")}

def preview(result, limits):
    w, h = limits.max_x-limits.min_x, limits.max_y-limits.min_y
    y0 = limits.max_y
    marks=[]
    for x,y,a,b,p in result["moves"]:
        color = "#c0392b" if p else "#55657d"
        dash = "" if p else ' stroke-dasharray="1.5 1"'
        marks.append(f'<path d="M{x-limits.min_x:.4f} {y0-y:.4f} L{a-limits.min_x:.4f} {y0-b:.4f}" stroke="{color}"{dash}/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-4 -10 {w+8} {h+14}">'
            '<title>Simulación de trayectoria. Rojo: S positivo en M4.</title>'
            f'<rect width="{w}" height="{h}" rx="1" fill="#f3f5f8" stroke="#8594a8" stroke-width=".4"/>'
            '<text x="0" y="-3" font-size="3" font-family="sans-serif">SIMULACIÓN • no autoriza uso físico</text>'
            '<g fill="none" stroke-width=".45">'+''.join(marks)+'</g></svg>\n').encode()
