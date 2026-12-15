# Herramientas, llamadas y diagnóstico

Los nombres se pasan sin carpetas, normalmente sobre `workspace/inbox`. Las salidas quedan en `workspace/outbox`; para reutilizar un PNG derivado, el operador puede copiarlo a inbox. Los IDs de borrador cambian al cambiar el perfil, parámetros o disposición. Los resultados incluyen campos JSON en el contenido MCP.

| Herramientas | Qué hacen |
|---|---|
| `get_system_info` | Expone SO, Python, ruta, versión y desconexión física. |
| `open_job_in_lasergrbl(manifest_name)` | Opcional. Verifica de nuevo un .nc ya exportado y solicita abrirlo en LaserGRBL. No confirma carga ni ejecuta el trabajo. |
| `get_lasergrbl_version(name="LaserGRBL.exe")` | FILEVERSION de una copia PE elegida por el usuario; no detecta una instalación, no ejecuta. |
| `detect_serial_ports` | Enumera nombres USB/ACM y alias en Linux, o COM en Windows. No identifica la Atomstack ni abre puertos. |
| `import_svg`, `import_image`, `import_gcode` | Inspeccionan archivos. Importar G-code no equivale a validarlo. |
| `convert_image_to_grayscale`, `apply_dithering`, `resize_design`, `get_design_dimensions` | Procesamiento PNG/JPEG, gris o 1 bit (alfa sobre blanco), resize raster y medidas: mm del SVG, px del raster. |
| `create_job`, `set_engraving_parameters`, `set_cutting_parameters`, `set_material_profile` | Borradores inmutables de SVG/G-code. Solo SVG permite cambiar perfil o generar recorridos lineales con parámetros propios. |
| `arrange_multiple_pieces`, `calculate_material_usage` | Rejilla rectangular y rectángulo mínimo de esa rejilla. No es nesting de contornos ni calcula kerf. |
| `validate_gcode`, `check_work_area`, `simulate_job`, `estimate_job_duration` | Subconjunto estático, rectángulo declarado, trayectoria simulada y tiempo ideal. |
| `create_job_preview`, `export_gcode`, `prepare_job_for_operator` | SVG, texto de revisión y paquete con JSON y hashes. No concede aprobación. |
| `get_job_status`, `get_job_history`, `get_error_log` | Estado e historial **local** de borradores y rechazos del servidor. |
| `get_machine_info`, `get_machine_status`, `get_machine_settings`, `get_job_progress`, `request_job_pause`, `request_job_abort` | Responden `available:false`, sin acción física, estado inventado o progreso ficticio. |

## Ejemplo de llamadas offline

Parámetros **sintéticos de test, no para el contrachapado ni para la máquina**:

```json
{
  "name": "sample-zero.nc",
  "kind": "gcode",
  "limits": {"min_x":0,"min_y":0,"max_x":120,"max_y":60,"max_feed":300,"max_s":10,"rapid_feed":300,"max_passes":2},
  "initial_x":0,
  "initial_y":0
}
```

1. Llama a `create_job` con ese JSON. Copia el `job_id` devuelto.
2. Llama a `simulate_job({"job_id":"ID_DEVUELTO"})`. El ejemplo da **34,828 mm**, potencia positiva **0 mm** y tiempo ideal **16,566 s**.
3. Llama a `prepare_job_for_operator({"job_id":"ID_DEVUELTO"})`. Repítelo para comprobar que reutiliza los mismos archivos.
4. En otro borrador cambia `name` a `sample.svg` y `kind` a `svg`. Llama a `arrange_multiple_pieces` con `job_id`, `columns:2`, `rows:1`, `gap_mm:2`, `x_mm:1`, `y_mm:2`. El nuevo ID ocupa 102 × 20 mm. La rejilla es opcional; sin ella se usa una copia. Para comprobar el compilador sin potencia, llama a `set_engraving_parameters` con el nuevo ID y `parameters:{"speed_mm_min":120,"power_s":0,"passes":1}`; simula ese último ID.
5. Para foto, `import_image({"name":"sample.png"})` y `apply_dithering({"name":"sample.png"})`. Abre la variante final desde el diálogo de imagen de LaserGRBL **sin conectar la máquina** si quieres comparar apariencia. No se genera raster G-code en MCP.

## Perfiles

Los cinco JSON de ejemplo empiezan sin valores (`parameters:null`). Puedes darles `speed_mm_min`, `power_s` como unidades S de GRBL (no W ni porcentaje), `passes`, `resolution_dpi` y `line_spacing_mm` (opcionales). Resolución y separación solo se conservan como metadatos: no cambiamos vectores ni sintetizamos tramas. `evidence.status` acepta `unverified`, `experimental` u `operator_attested`; este último requiere nota del operador, pero **el software no autentica ni verifica** esa declaración. Conserva una evidencia externa fechada de la prueba, material real, montaje y configuración. El perfil fotográfico es una plantilla documental, no aplicable al compilador SVG. Ningún ejemplo recomienda potencia, velocidad o pasadas reales.

## Diagnóstico

- **Servidor no aparece**: reinicia Codex; revisa app/CLI en el mismo host, el Python absoluto y `NEGOCIETE_WORKSPACE`. `codex mcp list` confirma la configuración, no la conexión. La prueba `scripts/smoke.py` sí inicia el proceso por STDIO.
- **ModuleNotFoundError**: instala con el Python de la venv, no con otro pip. No lances el servidor desde PowerShell con un wrapper que imprima mensajes en stdout.
- **Permisos**: usa una carpeta privada local y escribible (NTFS/ext4). Las salidas idempotentes usan enlaces duros temporales; evita exFAT, unidades de red o sincronizadas si fallan. Nunca ejecutes como administrador para resolver el acceso a un archivo. Mueve o archiva `logs/actions.jsonl` con el servidor cerrado si alcanza 5 MB.
- **Puerto vacío u ocupado**: el enumerador es informativo, no diagnostica conexión ni exclusividad de otros procesos. Comprueba en el sistema las autorizaciones y controladores según fabricante y, si usas Wine, su mapeo de puertos. No cambies permisos desde MCP ni conectes simultáneamente otra aplicación.
- **Archivo rechazado**: revisa dimensiones y sintaxis. No quites comandos desconocidos de un programa para forzar que pase: su efecto puede ser necesario para entenderlo. Vuelve a preparar el archivo con una geometría compatible y revisa el resultado.
