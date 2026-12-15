# Arquitectura y viabilidad

## Resultado

```text
Codex -> STDIO JSON-RPC -> FastMCP
                            |-- inbox (archivos locales; nada ejecutable)
                            |-- módulo de diseño (SVG / Pillow)
                            |-- compilador lineal + simulador geométrico
                            |-- outbox (borrador, PNG, SVG, manifiesto, G-code en texto)
                            |-- logs (JSONL)
                            '-- apertura local opcional de .nc exportado (solo GUI)

Operador -> inspección presencial -> GUI LaserGRBL -> propio puerto USB
```

La última flecha no está conectada con el proceso MCP. No hay servidor TCP, clics simulados, acceso a archivos especiales ni dependencia de serie. El enumerador consulta nombres de dispositivos (Linux) o registro (Windows). Defender el proceso también ante agentes que tengan otras herramientas: ejecuta Codex sin acceso al dispositivo y sin control de la GUI de producción. El límite de este repositorio no restringe programas externos.

## Verificación de LaserGRBL oficial

Instantánea verificada: [v7.14.1](https://github.com/arkypita/LaserGRBL/releases/tag/v7.14.1), commit `c9c64b72e3b10f18171707bafd0c5fec32c25c39`. No se presenta como versión instalada del usuario.

- [Proyecto WinForms C# / .NET Framework v4.0](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/LaserGRBL.csproj#L3-L13). [Licencia](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LICENSE.md): GPLv3; [cabecera del código](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/Program.cs#L1-L5) permite versión 3 o posterior.
- [Program.cs, inicio](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/Program.cs#L43-L54): `nogl` y `swgl` afectan el render en modo automático; arranca `MainForm`. [MainForm, argumento de archivo](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/MainForm.cs#L316-L336) abre un argumento existente en la GUI (caso especial `.zbn`). [Ejecutar tiene otro manejador](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/MainForm.cs#L578-L587). No se verificó un conversor headless, `--version` ni un API de control de aplicación. La lectura PE no ejecuta el binario ni certifica que sea auténtico.
- [GrblCore abre raster y SVG con formularios](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/Core/GrblCore.cs#L600-L657); [carga G-code/LPS](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/Core/GrblCore.cs#L695-L731), [guarda desde GUI](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/Core/GrblCore.cs#L755-L790). [GrblFile](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/GrblFile.cs#L52-L79) permite cabecera/pie y código entre pasadas. El [README oficial](https://github.com/arkypita/LaserGRBL/tree/c9c64b72e3b10f18171707bafd0c5fec32c25c39) documenta raster, dithering de 1 bit, vectorización y SVG experimental. Esta implementación es independiente: no afirma equivalencia de G-code o de procesado.
- [Transportes IComWrapper/RX/TX](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/Core/GrblCore.cs#L1355-L1416) y [estado/progreso/posiciones](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/Core/GrblCore.cs#L1505-L1544) son internos. El [WebSocket del repositorio](https://github.com/arkypita/LaserGRBL/blob/c9c64b72e3b10f18171707bafd0c5fec32c25c39/LaserGRBL/GrblEmulator/WebsocketEmulator.cs#L16-L64) expone un emulador, no una API hacia LaserGRBL o la máquina.
- [FAQ oficial](https://lasergrbl.com/faq/): Windows es nativo; Wine/PlayOnLinux es una vía alternativa. No se verificó USB, Wine ni GUI real en el HP. El servidor Python es ajeno a Wine: puede correr nativo en Linux; la apertura opcional convierte la ruta del .nc con winepath usando el mismo prefijo que wine. Preferir Windows nativo si la prioridad es reducir fricción con LaserGRBL.

## Alternativas evaluadas

| Opción | Dictamen |
|---|---|
| A. Interfaz existente | Entrega por archivos, única integración seleccionada. Desde v0.3 el MCP puede, si se habilita localmente, solicitar la apertura por argumento de un .nc exportado. No verifica el contenido de la ventana ni controla la ejecución. |
| B. Extensión/fork | Posible en C#, con obligaciones GPL si se redistribuye una modificación. Para telemetría se podría evaluar un IPC autenticado de solo lectura y con LaserGRBL como único propietario de USB; no implementado ni exigido para preparar archivos. |
| C. Automatización GUI | Frágil ante cambios de foco, diálogos y Wine. No se usa. La apertura opcional usa un argumento del propio ejecutable y sigue existiendo el flujo manual. |
| D. Procesamiento independiente | Implementado con simulador offline. El componente de comunicación real se excluye deliberadamente: no ayuda a convertir archivos y agrega riesgo y concurrencia con LaserGRBL. |

## Decisiones técnicas

- SDK oficial [Python MCP](https://github.com/modelcontextprotocol/python-sdk) y [protocolo STDIO](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports). STDOUT solo protocolo; logs del SDK a STDERR. Python integra Pillow y funciona localmente; [TypeScript SDK](https://github.com/modelcontextprotocol/typescript-sdk) sería viable con dependencias de imágenes/imagen nativa adicionales. C# solo tendría ventaja si se mantiene un fork de WinForms.
- [Interfaz GRBL 1.1](https://github.com/gnea/grbl/wiki/Grbl-v1.1-Interface), [modo láser](https://github.com/gnea/grbl/wiki/Grbl-v1.1-Laser-Mode), [configuración GRBL](https://github.com/gnea/grbl/wiki/Grbl-v1.1-Configuration). Un `ok` no acredita movimiento acabado. No se envía `$C` al firmware; se simula internamente. No se toca su estado persistente, compensaciones, offset, límites, alarmas o escala PWM.
- Un borrador y sus salidas se identifican por hash. Ajustar un perfil o una rejilla crea otro ID. Repetir la misma preparación reutiliza bytes verificados y no sobrescribe un conflicto. No hay cola de ejecución. Si cambia el contenido del archivo fuente, el hash obliga a crear otro borrador.
- Cotas y parámetros de simulación son datos declarados. La geometría parte de una posición hipotética y el analizador no tiene autoridad sobre el estado de la máquina. Solo reconoce segmentos rectos, descartando estados que no puede simular.
- Licencias de dependencias directas: [MCP Python (MIT)](https://github.com/modelcontextprotocol/python-sdk), [Pillow (MIT-CMU)](https://github.com/python-pillow/Pillow/blob/main/LICENSE), [pefile (MIT)](https://github.com/erocarrera/pefile), [defusedxml (PSF)](https://github.com/tiran/defusedxml). No se redistribuyen paquetes ni binarios upstream. Los instaladores obtienen las dependencias con sus metadatos de licencia.
