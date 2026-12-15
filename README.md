# Negociete — LaserGRBL MCP

Prepara y revisa archivos para LaserGRBL desde Codex. **La máquina queda siempre fuera del MCP**: la simulación sigue siendo el modo por defecto. Opcionalmente puedes abrir un archivo revisado en la GUI local para inspección, sin control del puerto ni de la máquina. La revisión de una trayectoria no demuestra que sea segura sobre la máquina real.

## Empieza en el portátil, sin conectar la grabadora

Necesitas Python 3.11+ (64 bits). El instalador descarga dependencias libres; una vez instalado el servidor no requiere red, API ni suscripción. Los ejemplos no son recetas de fabricación. Abre una terminal en esta carpeta:

| Linux | Windows PowerShell |
|---|---|
| `bash scripts/install.sh` | `powershell -NoProfile -File scripts/install.ps1` |
| `.venv/bin/python -m unittest discover -s tests -v` | `& .\.venv\Scripts\python.exe -m unittest discover -s tests -v` |

Los instaladores crean `workspace/inbox` y copian ejemplos sin sobrescribir los existentes. Si PowerShell bloquea scripts, usa manualmente `py -3 -m venv .venv` y `& .\.venv\Scripts\python.exe -m pip install .`; crea `workspace/inbox` y copia los ejemplos allí. No es necesario cambiar la política de ejecución global.

## Configura Codex CLI o App

Escoge **una** vía: `codex mcp add` o el TOML. Usa rutas absolutas y una carpeta privada. En Windows, usa barras `/` en la versión TOML o cadenas literales. Consulta [config/codex-linux.toml](config/codex-linux.toml) y [config/codex-windows.toml](config/codex-windows.toml).

```bash
codex mcp add negociete --env "NEGOCIETE_WORKSPACE=$PWD/workspace" -- "$PWD/.venv/bin/python" -m negociete.server
codex mcp list
```

```powershell
$raiz = (Get-Location).Path
codex mcp add negociete --env "NEGOCIETE_WORKSPACE=$raiz/workspace" -- "$raiz/.venv/Scripts/python.exe" -m negociete.server
codex mcp list
```

En la **app de Codex**, abre **Settings → MCP servers → Add server → STDIO**. Nombre: `negociete`. Comando: python de la venv. Argumentos: `-m` y `negociete.server`. Entorno: `NEGOCIETE_WORKSPACE` apuntando a la ruta absoluta. Guarda y reinicia. Si has configurado el mismo host por CLI, esa configuración es compartida con la app y no necesitas añadirlo dos veces. En Codex CLI puedes usar `/mcp` en la sesión. La app web no hereda un servidor STDIO de este ordenador. [Guía oficial de OpenAI](https://learn.chatgpt.com/docs/extend/mcp?surface=cli#connect-codex-to-an-mcp-server).

## Primera prueba real del servidor (sin máquina)

Ejecuta `scripts/smoke.py` con el Python de la venv. Crea una carpeta temporal, lanza el servidor por STDIO, inicializa el SDK cliente y realiza llamadas de verdad. No requiere Codex ni hardware. Luego, desde Codex, pide:

> Usa negociete. Inspecciona sample.svg y sample.png sin ejecutar nada. Simula sample-zero.nc con el ejemplo de límites de docs/HERRAMIENTAS.md. Prepara la vista y el manifiesto de revisión. No abras LaserGRBL ni el puerto.

Los archivos que genera quedan en `workspace/outbox/`. El borrador G-code acaba en `.gcode.review.txt`: **no es un trabajo listo para cargar en una máquina**. Los PNG procesados pueden abrirse manualmente en el diálogo raster de LaserGRBL con la grabadora desconectada. El archivo `sample-zero.nc` es un ejemplo de sintaxis con S0, pero **movería ejes si alguien lo enviase a una máquina**; úsalo solo en simulación.

- [Arquitectura e integración verificada](docs/ARQUITECTURA.md)
- [Herramientas, llamadas, perfiles y diagnóstico](docs/HERRAMIENTAS.md)
- [Seguridad y validación supervisada](docs/SEGURIDAD.md)
- [Limitaciones y decisiones](docs/LIMITACIONES.md)

Proyecto independiente, sin código de LaserGRBL incorporado. La licencia de este repositorio es MIT.

## Pasa de un borrador a un archivo para abrir en LaserGRBL

1. Desde Codex, usa `prepare_job_for_operator` y copia el nombre del manifiesto `handoff-….json`.
2. **Con la grabadora desconectada**, usa la revisión local para comprobar integridad, trayectoria y límites declarados. Para el trabajo de demostración usa `config/operator-demo.json` (valores **sintéticos**, no usar para fabricar).
3. Revisa el SVG y el resumen. Si quieres comprobar la importación, repite el comando con `--export` en la terminal y confirma que solo quieres guardar el archivo. Abre manualmente el `.nc` de `workspace/operator/` en LaserGRBL, manteniendo la grabadora desconectada para esta comprobación.

Linux, desde la raíz del proyecto:

```bash
.venv/bin/python -m negociete.operator_review --workspace workspace --manifest 'NOMBRE_DEL_MANIFIESTO.json' --config config/operator-demo.json
```

En PowerShell usa `& .\.venv\Scripts\python.exe` en lugar de `.venv/bin/python`. Si ya tenías una versión anterior instalada, vuelve a ejecutar el instalador de esta versión y reinicia Codex; actualiza las rutas si extrajiste el ZIP en otra carpeta.

Para un caso real, guarda tus propios límites verificados fuera de `inbox` y `outbox`, en una carpeta controlada por el operador. La posición inicial declarada debe coincidir con la del borrador y los límites locales no pueden ampliar los del borrador. El proceso **no sustituye la verificación presencial** de posición, protecciones, materiales y firmware. La confirmación de terminal solo autoriza escribir el archivo. No es una autorización física, firma ni interbloqueo, el comando de exportación no se puede invocar como herramienta MCP y no abre ni controla LaserGRBL. Conserva separado el acceso de Codex al USB y a la GUI de producción.

## v0.3: pedir a Codex que abra el trabajo en LaserGRBL

Esta función está **desactivada por defecto**. Úsala solo para inspección: **desconecta el USB y corta la alimentación de la grabadora**. Configura el servidor en el mismo ordenador y la misma sesión de escritorio que LaserGRBL. Usa la instalación de confianza, no un ejecutable descargado al workspace.

1. En la tabla `[mcp_servers.negociete.env]` del TOML local de Codex, además de `NEGOCIETE_WORKSPACE`, configura estas rutas absolutas y reinicia Codex. Sustituye los ejemplos por tus rutas reales. El ejecutable y el JSON de revisión deben estar fuera de `workspace`.

   **Windows nativo:**
   ```toml
   NEGOCIETE_LASERGRBL_EXE = 'C:\Program Files (x86)\LaserGRBL\LaserGRBL.exe'
   NEGOCIETE_LASERGRBL_REVIEW_CONFIG = 'C:\Users\tuusuario\negociete-lasergrbl-mcp\config\operator-demo.json'
   ```

   **CachyOS/Linux, con LaserGRBL ya instalado en Wine:**
   ```toml
   NEGOCIETE_WINE_BIN = "/usr/bin"
   WINEPREFIX = "/home/tuusuario/.wine"
   NEGOCIETE_LASERGRBL_EXE = "/home/tuusuario/.wine/drive_c/Program Files (x86)/LaserGRBL/LaserGRBL.exe"
   NEGOCIETE_LASERGRBL_REVIEW_CONFIG = "/home/tuusuario/negociete-lasergrbl-mcp/config/operator-demo.json"
   ```
   `NEGOCIETE_WINE_BIN` es el directorio que contiene **wine y winepath**. Si falta `DISPLAY`, inicia Codex desde una terminal de tu escritorio gráfico para que herede ese valor (si la app no lo pasa al servidor, añádelo con el valor que da `printenv DISPLAY` en ese escritorio). Un servidor remoto o sin escritorio no puede abrir una ventana en tu PC.
2. Prepara el manifiesto con `prepare_job_for_operator`. Revisa y exporta su `.nc` con `negociete.operator_review --export` según el apartado anterior. Usa **el mismo JSON** que configuraste para el servidor. El de demostración no es para fabricar.
3. Cierra cualquier ventana anterior de LaserGRBL antes de esta prueba. Pide a Codex: «Usa `open_job_in_lasergrbl` con el manifiesto `handoff-….json`. Solo ábrelo para revisar, no inicies nada». La herramienta solo acepta el nombre de ese manifiesto, no una ruta libre.
4. Si responde `launch_requested: true`, comprueba el nombre del archivo y la vista en la ventana. El servidor solo sabe que solicitó el arranque de la aplicación con el archivo; `file_loaded: null` significa que no verificó la carga. Si no abre, usa **Archivo → Abrir** sobre el `.nc` exportado y consulta [las limitaciones](docs/LIMITACIONES.md).

La herramienta vuelve a validar el trabajo y exige que el `.nc` coincida byte a byte con la salida esperada; no crea ni sobrescribe ese archivo. No abre USB, no pulsa botones y no inicia o reanuda trabajos. La grabadora debe seguir desconectada durante esta prueba.
