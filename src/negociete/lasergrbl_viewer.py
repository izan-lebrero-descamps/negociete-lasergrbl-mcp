"""Opt-in desktop file-open only. No UI input, serial access or GRBL messaging."""
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Lock

from .operator_review import bounded, config, inspect_manifest
from .workspace import regular, sha


def absolute_local(value):
    path = Path(value)
    if not path.is_absolute():
        raise ValueError("Configura rutas locales absolutas en el entorno del servidor.")
    if sys.platform == "win32" and not re.fullmatch(r"[A-Za-z]:", path.drive):
        raise ValueError("No se admiten rutas UNC o de dispositivos.")
    return path


class LaserGRBLViewer:
    def __init__(self, ws):
        self.ws = ws
        self.lock = Lock()
        self.process = None
        # The tool receives a manifest basename only. All other paths come from
        # trusted local startup configuration, never from MCP or a manifest.
        self.exe = os.environ.get("NEGOCIETE_LASERGRBL_EXE")
        self.review_config = os.environ.get("NEGOCIETE_LASERGRBL_REVIEW_CONFIG")
        self.wine_bin = os.environ.get("NEGOCIETE_WINE_BIN")
        self.wine_prefix = os.environ.get("WINEPREFIX")

    def availability(self):
        if not self.exe or not self.review_config:
            return False, "La apertura está desactivada. Configúrala localmente según el README."
        if sys.platform == "win32":
            return True, None
        if not sys.platform.startswith("linux") or not self.wine_bin:
            return False, "Requiere Windows o Wine configurado en Linux."
        if not os.environ.get("DISPLAY"):
            return False, "Wine necesita una sesión gráfica local accesible (DISPLAY)."
        return True, None

    def protected_file(self, value):
        path = absolute_local(value)
        regular(path)
        path = path.resolve(strict=True)
        if path.is_relative_to(self.ws.root):
            raise ValueError("El ejecutable y la configuración local deben estar fuera del workspace.")
        return path

    def request(self, manifest_name):
        available, reason = self.availability()
        response = dict(available=available, launch_requested=False, file_loaded=None,
                        machine_contacted_by_mcp=False, physical_execution=False)
        if not available:
            return dict(response, reason=reason)
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                return dict(response, reason="Ya hay una apertura activa de este servidor. Cierra la ventana antes de abrir otra.")
            exe = self.protected_file(self.exe)
            if exe.name.lower() != "lasergrbl.exe":
                raise ValueError("Selecciona el ejecutable instalado LaserGRBL.exe.")
            try:
                limits, origin = config(self.protected_file(self.review_config))
                job, _, _, expected = inspect_manifest(self.ws, manifest_name, limits, origin)
            except (KeyError, AttributeError) as exc:
                raise ValueError("El manifiesto o la configuración no tienen el formato esperado.") from exc

            try:
                directory = self.ws.directory("operator")
                nc = absolute_local(directory / f"operator-{job}.nc")
                actual = bounded(nc, 5_000_000)
            except FileNotFoundError:
                return dict(response, reason="Primero exporta este trabajo con operator_review --export.")
            if actual != expected:
                raise ValueError("El .nc exportado no coincide con el trabajo revisado. No se abrió.")
            argv, env = self.command(exe, nc)
            # Log before launch so an unavailable log cannot hide a launch.
            self.ws.log("open_job_in_lasergrbl_requested", True)
            self.process = subprocess.Popen(
                argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, close_fds=True, cwd=exe.parent, env=env,
            )
            return dict(response, launch_requested=True, file=str(nc), sha256=sha(actual),
                        note="Comprueba en LaserGRBL que se cargó ese archivo. No pulses Iniciar para probar la apertura.")

    def command(self, exe, nc):
        if sys.platform == "win32":
            return [str(exe), str(nc)], None
        bin_dir = absolute_local(self.wine_bin).resolve(strict=True)
        wine, winepath = bin_dir / "wine", bin_dir / "winepath"
        for launcher in (wine, winepath):
            # Preserve the entry-point name (some packages use a symlink).
            self.protected_file(launcher.resolve(strict=True))
        env = os.environ.copy()
        if self.wine_prefix:
            env["WINEPREFIX"] = str(absolute_local(self.wine_prefix))
        try:
            result = subprocess.run(
                [str(winepath), "-w", str(nc)], cwd=exe.parent, shell=False,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=10, check=True, env=env, text=True,
            )
        except (subprocess.SubprocessError, UnicodeError) as exc:
            raise ValueError("Wine no pudo traducir la ruta del .nc. Comprueba el prefijo.") from exc
        translated = result.stdout.rstrip("\r\n")
        if not re.fullmatch(r'[A-Za-z]:\\[^\r\n"\x00]+\.nc', translated, re.IGNORECASE):
            raise ValueError("Wine devolvió una ruta de archivo no válida.")
        return [str(wine), str(exe), translated], env
