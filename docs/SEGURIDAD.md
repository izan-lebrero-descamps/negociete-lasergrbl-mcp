# Seguridad y validación presencial

## Frontera del producto

No hay modo físico oculto, confirmación por token, conexión serie, reinicio, modificación de EEPROM, desbloqueo, reanudación, pausa ni parada remota. Un MCP o una edición de JSON no puede aprobar una operación. La única transición a trabajo físico pertenece a **una persona, fuera de este repositorio**, con el procedimiento del fabricante. Mantén al agente sin permisos sobre USB/GUI de producción, incluso si tiene un terminal distinto.

La máquina puede causar incendio, lesiones oculares y daños. Una pausa de software no es una parada física de emergencia. Si no se puede aislar físicamente la energía de forma fiable o no están resueltas las protecciones requeridas por el fabricante, no hagas una prueba con emisión. Trabaja con ventilación/extracción adecuada, protección ocular y recinto/interbloqueos apropiados al equipo, vigilancia presencial y medios de respuesta a incendios acordes al lugar. No des por verificadas las características de tu Atomstack por esta documentación.

## Prueba reproducible sin hardware

1. Ejecuta las pruebas con la máquina desconectada. Si pruebas LaserGRBL, hazlo sin conexión USB a la máquina y sin alimentación del láser. Abre PNG/SVG y verifica las dimensiones representadas en sus diálogos. No hay prueba real de GUI incorporada.
2. Revisa el manifiesto y el SVG del trayecto frente al original. Rojo indica segmentos con S positivo modelado, no dosis, temperatura ni intensidad real. Contrasta escala, eje Y, traslados sin potencia y recuento de copias.
3. El texto generado no es una autorización ni un archivo listo para fabricación. Si el operador decide comprobar importación G-code en una instalación de LaserGRBL **desconectada y sin alimentar la grabadora**, puede exportar **una copia** con el comando local de revisión. No automatices la confirmación de exportación. Usa primero G-code de ejemplo de S0 solo para esta revisión visual; S0 no impide movimiento si se transmite a una máquina.

## Antes de cualquier decisión física posterior

- Revisa las instrucciones específicas de la instalación y las medidas contra exposición ocular, humo e incendio. Si no cuentas con el mecanismo físico de parada/aislamiento apropiado, no continúes.
- Los 410 × 400 mm son nominales, **no** el área garantizada: comprueba recorrido útil real con el fabricante, material, fijaciones y margen. Sin finales de carrera no supongas homing ni protección contra salida. Una posición inicial simulada no equivale al origen físico. Tras encendido, pérdida de pasos o error, verifica el sistema de coordenadas de la máquina antes de cualquier nuevo trabajo.
- Verifica localmente que las unidades, la escala S y el modo de firmware/GUI correspondan a tu instalación, sin hacer cambios automáticos. Comprueba parámetros mediante pruebas manuales supervisadas con el fabricante y anota evidencia; nunca conviertas los valores sintéticos de los tests en recetas.
- Solo LaserGRBL puede reservar el puerto en el flujo propuesto. Si se desconecta o falla, el MCP no sabe qué hizo la máquina. No asumas que se apagó ni continúes desde el mismo punto. Sigue el procedimiento físico de aislamiento y diagnóstico del fabricante. No hay reanudación automática.
- La protección contra duplicados cubre artefactos, **no** que una persona repita un trabajo en LaserGRBL. Usa la lista y el hash del documento para evitar confundir revisiones y la verificación física por trabajo para evitar repeticiones.

## Qué comprueba el software

El analizador admite solo trayectoria XY lineal con `M5` inicial/final; modos explícitos `G21 G90 G94` en bloques separados; `G0` con potencia desarmada; `M4 S0` (formato literal) y `G1` con F explícita y, si se arma M4, S explícita en cada movimiento. Verifica los extremos de cada segmento porque el rectángulo es convexo, la posición inicial declarada, números finitos, potencia/feed declarados, y cuenta pasadas de los trabajos generados. Para G-code ajeno solo detecta **repetición exacta de segmentos**: no puede inferir pasadas físicas, solapes parciales, dosis ni la intención del autor. Rechaza arcos, movimientos Z, macros, homing, offsets, unidades distintas y comandos de firmware. El original nunca se reinserta: se exportan solo instrucciones normalizadas. No simula aceleración, pasos perdidos, firmware real, potencia ni interbloqueos.

### Exportación offline en v0.2
El comando local `negociete.operator_review` puede escribir un `.nc` para inspección en la GUI. Vuelve a validar tras comprobar que el SVG corresponde al G-code y que la configuración local no amplía los límites declarados del borrador. No puede comprobar que la máquina esté desconectada, que el valor declarado coincida con su origen ni que la persona esté presente. La frase de confirmación **solo** distingue imprimir el informe de escribir ese archivo. No concede aprobación física, no se registra como tal y ningún comando de este proyecto inicia un trabajo ni transmite archivos al firmware.

### Apertura opcional de LaserGRBL, sin ejecución (v0.3)
La integración por argumento abre una aplicación de escritorio para revisar el .nc que ya existe. No envía comandos, no simula teclas ni clics, no conecta y no inicia una sesión de máquina. El servidor no puede verificar el estado de conexión de LaserGRBL: para este flujo, mantén la grabadora **físicamente desconectada de USB y sin alimentación**. El resultado nunca certifica carga, seguridad física ni presencia del operador. Para producción, mantén separadas las herramientas del agente de los controles físicos.
