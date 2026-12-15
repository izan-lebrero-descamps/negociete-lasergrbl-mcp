# Registro de progreso y limitaciones

| Fase | Resultado v0.1 |
|---|---|
| 1. Investigación | Código fuente fijado a v7.14.1; verificados importación, argumentos, transporte, flujo y licencia. |
| 2. Arquitectura | Intercambio manual de archivos. Sin API/IPC de máquina. |
| 3. MVP | 32 herramientas STDIO publicadas; seis responden no disponible. |
| 4. Archivos y trabajos | SVG geométrico, PNG/JPEG, edición raster, compilación vectorial lineal, rejilla y perfiles. |
| 5. Simulación | Subconjunto estático y estimación ideal; negativos y recorrido de referencia. |
| 6. LaserGRBL | Contrato de archivos comprobado en código fuente; no se ejecutó Wine ni GUI. |
| 7. Codex | TOML, CLI y App documentados; el protocolo se comprobó con el cliente oficial MCP y el registro CLI con un CODEX_HOME temporal. |
| 8. QA | Pruebas unitarias e integración en Linux; Windows/HP no comprobados. |
| 9. Validación presencial | Manual de verificación sin máquina y controles previos; no se hizo validación física. |

- SVG v0.1: ancho/alto en mm, `viewBox` 0 0 ancho alto, geometría plana `rect`, `line`, `polyline`, `polygon`. No hay curvas, formas redondeadas, grupos, transformaciones, estilos, capas, XML externo, texto o imágenes incrustadas. Se rechazan, no se pierden silenciosamente. La conversión coloca el origen inferior izquierdo (invierte el eje Y). Restringe los archivos SVG a 1 MB y a 10 000 puntos.
- PNG y JPEG acotados, sin animación. No hay generación de G-code raster, perfiles de DPI activos, edición de tamaño físico ni vectorización fotográfica. El tiempo es ideal, no una predicción de fabricación.
- G-code GRBL válido puede ser rechazado deliberadamente. Firmware, escala, velocidades reales, pasadas importadas y hardware no pueden verificarse con este simulador.
- El layout no optimiza figuras irregulares ni compensa kerf, sujeciones o desperdicio. Las cifras de piezas corresponden a rectángulos de diseño.
- El workspace debe estar bajo control del operador, no compartido con procesos hostiles. Los logs de acciones omiten contenido y no son un registro de seguridad inmutable ni un historial de fabricación. Los rechazos previos de esquema MCP no pasan por el log de herramientas.
- Sin pruebas sobre Atomstack, USB, Windows, Wine o Codex App. No hay integración de monitorización real. Próximo paso razonable: prueba sin máquina en el SO de producción, revisión manual de un archivo en LaserGRBL y tomar nota de diferencias de escala o parser antes de considerar nada físico.

## v0.2: entrega local del trabajo
- Nuevo comando offline del operador: comprueba tamaños y hashes, regenera la vista para compararla con el paquete, vuelve a analizar el G-code con los límites locales y ofrece exportar un `.nc` sin sobrescribir. La exportación exige terminal interactiva y una confirmación específica del trabajo.
- No hay secreto ni firma en el manifiesto. El chequeo interactivo es una protección de interfaz, no autentica a una persona ni bloquea otros programas con acceso al mismo usuario. La máquina y su interfaz siguen fuera de la arquitectura. La verificación presencial y el inicio continúan en LaserGRBL.
- Aplicable a vector/G-code del subconjunto existente. En fotografía, la imagen procesada sigue pasando manualmente por el diálogo raster.

## v0.3: apertura de escritorio
- 33 herramientas publicadas. El nuevo lanzador es opcional, solo para inspección, no cambia el modelo de seguridad. Las pruebas verifican la construcción de argumentos para Windows, el flujo STDIO con un lanzador simulado en Linux y el rechazo de archivos manipulados. Falta comprobar la ventana con LaserGRBL real, en Windows o Wine y con la grabadora desconectada.
- Abre un proceso, no reutiliza una ventana existente. Evita lanzar otra mientras el proceso que inició ese servidor siga activo; no detecta instancias externas o de otras sesiones. La salida de la aplicación no se mezcla con el protocolo MCP. No puede detectar un diálogo de error ni saber si se cargó el archivo; el operador puede abrirlo a mano si falla.
- Esta función presupone que el operador controla el workspace y que los binarios, el prefijo y la configuración local son de confianza. No proporciona aislamiento frente a otras aplicaciones de la misma cuenta.
