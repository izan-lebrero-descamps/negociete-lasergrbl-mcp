# Negociete — LaserGRBL MCP

Prepara y revisa archivos para LaserGRBL desde Codex. **Solo simulación offline**: no hay API de ejecución, puerto serie abierto, control GUI ni permiso de operación física almacenado. La revisión de una trayectoria no demuestra que sea segura sobre la máquina real.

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

## v0.2: pasa de un borrador a un archivo para abrir en LaserGRBL

1. Desde Codex, usa `prepare_job_for_operator` y copia el nombre del manifiesto `handoff-….json`.
2. **Con la grabadora desconectada**, usa la revisión local para comprobar integridad, trayectoria y límites declarados. Para el trabajo de demostración usa `config/operator-demo.json` (valores **sintéticos**, no usar para fabricar).
3. Revisa el SVG y el resumen. Si quieres comprobar la importación, repite el comando con `--export` en la terminal y confirma que solo quieres guardar el archivo. Abre manualmente el `.nc` de `workspace/operator/` en LaserGRBL, manteniendo la grabadora desconectada para esta comprobación.

Linux, desde la raíz del proyecto:

```bash
.venv/bin/python -m negociete.operator_review --workspace workspace --manifest 'NOMBRE_DEL_MANIFIESTO.json' --config config/operator-demo.json
```

En PowerShell usa `& .\.venv\Scripts\python.exe` en lugar de `.venv/bin/python`. Si ya tenías una v0.1 instalada, vuelve a ejecutar el instalador de esta versión y reinicia Codex; actualiza las rutas si extrajiste el ZIP en otra carpeta.

Para un caso real, guarda tus propios límites verificados fuera de `inbox` y `outbox`, en una carpeta controlada por el operador. La posición inicial declarada debe coincidir con la del borrador y los límites locales no pueden ampliar los del borrador. El proceso **no sustituye la verificación presencial** de posición, protecciones, materiales y firmware. La confirmación de terminal solo autoriza escribir el archivo. No es una autorización física, firma ni interbloqueo, no se puede invocar como herramienta MCP y no abre ni controla LaserGRBL. Conserva separado el acceso de Codex al USB y a la GUI de producción.
