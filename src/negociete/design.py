"""Bounded offline raster transforms and a strict SVG outline subset."""

from __future__ import annotations

import io
import re
import warnings
import xml.etree.ElementTree as ET
from decimal import Decimal

from PIL import Image, ImageOps
from defusedxml.ElementTree import fromstring as safe_xml
from defusedxml.common import DefusedXmlException

Point = tuple[float, float]
MAX_SVG_BYTES = 1_000_000
MAX_IMAGE_BYTES = 12_000_000
MAX_RASTER_EDGE = 4096
MAX_RASTER_PIXELS = 8_000_000
MAX_SVG_POINTS = 10_000
SVG = "{http://www.w3.org/2000/svg}"
NUM = r"[+-]?(?:[0-9]{1,6}(?:\.[0-9]{1,4})?|\.[0-9]{1,4})"
COMMA_WS = r"(?:[\t\n\r ]*,[\t\n\r ]*|[\t\n\r ]+)"
RE_NUMBER_LIST = re.compile(rf"{NUM}(?:{COMMA_WS}{NUM})*", re.ASCII)


def _decimal(value: str) -> Decimal:
    if re.fullmatch(NUM, value, re.ASCII) is None:
        raise ValueError(f"Número SVG no admitido: {value[:40]!r}")
    return Decimal(value)


def _numbers(value: str) -> list[Decimal]:
    plain = value.strip(" \t\r\n")
    if RE_NUMBER_LIST.fullmatch(plain) is None:
        raise ValueError("Lista numérica SVG no válida")
    return [_decimal(v) for v in re.split(COMMA_WS, plain)]


def _mm(value: str) -> Decimal:
    if not value.endswith("mm"):
        raise ValueError("El SVG necesita width y height explícitos en mm")
    return _decimal(value[:-2])


def _clean_element(node: ET.Element) -> None:
    if (node.text and node.text.strip()) or (node.tail and node.tail.strip()):
        raise ValueError("Texto SVG no admitido")


def read_svg(data: bytes) -> tuple[float, float, list[list[Point]]]:
    """Return mm extents and line paths with SVG conventions (y down).

    Only a flat SVG tree of plain rect, line, polyline, and polygon
    elements is supported. We do not render fills or strokes: each shape
    contributes its geometric outline. Shapes must live inside the canvas.
    """
    if not 0 < len(data) <= MAX_SVG_BYTES:
        raise ValueError("Tamaño de SVG no permitido")
    try:
        source = data.decode("utf-8-sig")
        # No DTD, entity definitions/references, CDATA, comments or instructions.
        # Allow only one canonical XML declaration, if supplied.
        declaration = re.match(
            r"""<\?xml[ \t\r\n]+version=(?:"1\.0"|'1\.0')(?:[ \t\r\n]+encoding=(?:"UTF-8"|'UTF-8'|"utf-8"|'utf-8'))?[ \t\r\n]*\?>""",
            source,
        )
        if declaration:
            source = source[declaration.end():]
        if "<!" in source or "<?" in source or "&" in source:
            raise ValueError("DTD, entidades e instrucciones XML no permitidas")
        root = safe_xml(source, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (UnicodeError, ET.ParseError, DefusedXmlException, RecursionError) as exc:
        raise ValueError("SVG UTF-8 no válido") from exc
    if root.tag != SVG + "svg" or set(root.attrib) != {"width", "height", "viewBox"}:
        raise ValueError("Se requiere SVG plano con namespace oficial, width, height y viewBox, sin otros atributos")
    _clean_element(root)
    width, height = _mm(root.attrib["width"]), _mm(root.attrib["height"])
    if not (0 < width <= 410 and 0 < height <= 400):
        raise ValueError("Tamaño SVG fuera del lienzo nominal 410 × 400 mm")
    if _numbers(root.attrib["viewBox"]) != [0, 0, width, height]:
        raise ValueError("El viewBox debe ser 0 0 ancho alto, con 1 unidad por mm")
    paths: list[list[Point]] = []
    count = 0
    for node in root:
        _clean_element(node)
        attr = node.attrib
        tag = node.tag
        if len(node):
            raise ValueError("SVG no admite elementos anidados")
        if tag == SVG + "rect" and {"width", "height"} <= attr.keys() <= {"width", "height", "x", "y"}:
            x, y = _decimal(attr.get("x", "0")), _decimal(attr.get("y", "0"))
            w, h = _decimal(attr["width"]), _decimal(attr["height"])
            if w <= 0 or h <= 0:
                raise ValueError("Rectángulo degenerado")
            path = [(x, y), (x+w, y), (x+w, y+h), (x, y+h), (x, y)]
        elif tag == SVG + "line" and set(attr) == {"x1", "y1", "x2", "y2"}:
            path = [(_decimal(attr["x1"]), _decimal(attr["y1"])),
                    (_decimal(attr["x2"]), _decimal(attr["y2"]))]
        elif tag in {SVG + "polyline", SVG + "polygon"} and set(attr) == {"points"}:
            numbers = _numbers(attr["points"])
            minimum = 6 if tag == SVG + "polygon" else 4
            if len(numbers) < minimum or len(numbers) % 2:
                raise ValueError("Número de coordenadas no válido")
            path = list(zip(numbers[::2], numbers[1::2]))
            if tag == SVG + "polygon":
                if path[0] == path[-1]:
                    path.pop()
                if len(set(path)) < 3:
                    raise ValueError("Polígono degenerado")
                path.append(path[0])
        else:
            raise ValueError("Elemento o atributo SVG no admitido")
        count += len(path)
        if count > MAX_SVG_POINTS:
            raise ValueError("SVG excede el máximo de puntos")
        if any(not (0 <= x <= width and 0 <= y <= height) for x, y in path):
            raise ValueError("Geometría SVG fuera del lienzo")
        if any(a == b for a, b in zip(path, path[1:])):
            raise ValueError("Segmento SVG de longitud cero")
        paths.append([(float(x), float(y)) for x, y in path])
    if not paths:
        raise ValueError("SVG sin trazados")
    return float(width), float(height), paths


def _raster_dimensions(width: int, height: int) -> None:
    if (type(width) is not int or type(height) is not int
            or not 1 <= width <= MAX_RASTER_EDGE
            or not 1 <= height <= MAX_RASTER_EDGE
            or width * height > MAX_RASTER_PIXELS):
        raise ValueError("Dimensiones de raster no permitidas")


def read_image(data: bytes) -> Image.Image:
    """Decode single-frame PNG/JPEG and normalize its EXIF orientation; no metadata."""
    if not 0 < len(data) <= MAX_IMAGE_BYTES:
        raise ValueError("Tamaño de archivo raster no permitido")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=("PNG", "JPEG")) as img:
                _raster_dimensions(*img.size)
                if getattr(img, "n_frames", 1) != 1:
                    raise ValueError("Las imágenes animadas no están admitidas")
                decoded = ImageOps.exif_transpose(img).convert("RGBA")
                decoded.info.clear()
                return decoded
    except (OSError, SyntaxError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as exc:
        raise ValueError("PNG/JPEG válido y dentro de límites requerido") from exc


def image_variant(
    img: Image.Image, operation: str, width: int | None = None, height: int | None = None,
) -> bytes:
    """Return transformed PNG; grayscale and dither flatten alpha over white."""
    _raster_dimensions(*img.size)
    if operation == "resize":
        if width is None or height is None:
            raise ValueError("Indica ancho y alto en píxeles")
        _raster_dimensions(width, height)
        result = img.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
    elif operation in ("grayscale", "dither"):
        if width is not None or height is not None:
            raise ValueError("Solo resize acepta dimensiones")
        rgba = img.convert("RGBA")
        paper = Image.new("RGBA", rgba.size, "white")
        flattened = Image.alpha_composite(paper, rgba).convert("L")
        result = (flattened.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
                  if operation == "dither" else flattened)
    else:
        raise ValueError("Transformación raster desconocida")
    result.info.clear()
    out = io.BytesIO()
    result.save(out, format="PNG")
    return out.getvalue()
