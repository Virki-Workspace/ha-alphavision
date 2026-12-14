# Alphatronics AlphaVision para Home Assistant

<img src="custom_components/alphavision/brand/icon.png" alt="Alphatronics" width="96" align="right">

*[English](README.md) · [Nederlands](README.nl.md) · Español · [Deutsch](README.de.md)*

Arme, desarme y supervise una central de alarma **Alphatronics AlphaVision ML** desde Home Assistant, a través de la
interfaz genérica de la central en su red local. La **AlphaVision XL** usa la misma interfaz y debería funcionar,
pero todavía no se ha probado (vea [COMPATIBILITY.md](COMPATIBILITY.md)).

> Proyecto comunitario independiente, **sin relación con Alphatronics ni respaldado por ella**. Uso bajo su propia
> responsabilidad; no certificado para uso profesional o asegurado. Las marcas pertenecen a sus propietarios. Lea
> [DISCLAIMER.md](DISCLAIMER.md) (inglés) antes de usarlo.

## Qué hace

- **Paneles de alarma:** uno por sección y *Sistema completo* con **Ausente** (todas las secciones) y **Casa / Noche**
  (las secciones que elija). Las secciones se leen de la central.
- **Zonas:** cada zona es un sensor (puerta, ventana, humo, movimiento, rotura de cristal, agua, CO, pánico), también
  con el sistema desarmado. Cada zona es un dispositivo propio, vinculado a la central; si su nombre empieza por un
  número de habitación ("0.08 PIR COCINA"), va al área con ese número y allí se llama sin número ("PIR COCINA"). Sabotaje y enmascaramiento por separado, con un
  aviso de reparación mientras dure el sabotaje.
- **Incendio e intrusión por separado:** sensores *Alarma de incendio* y *Alarma de intrusión* (ejemplos en
  [examples/automations.yaml](examples/automations.yaml)).
- **Lista para armar** por sección, **en vivo** (evento `alphavision_event`), **prueba de paseo** con aviso por zona
  (`alphavision_walk_test`, sin enviar nada a la central), **quién** armó o desarmó.
- **Alarma en el móvil:** un blueprint para una notificación crítica con sonido y los botones «Me encargo»,
  «No puedo» y «Llamar al 112», desarmar con código, un aviso si nadie responde y un sonido propio por tipo de
  alarma. Un segundo blueprint avisa de sabotaje, averías y la conexión con la central, también al instalador. Ver
  [Alarm on your phone](README.md#alarm-on-your-phone) (inglés).
- **Averías:** sensores de fallo de red, batería y sabotaje de la central, detector o sirena con batería baja o
  sabotaje, dispositivo inalámbrico sin señal, interferencia de radio, fallos de comunicación, detector de humo sucio
  y la conexión con mySmartControl. Desconocido hasta el primer aviso; tras un reinicio se mantiene el último estado.
- **Datos de la central:** firmware, modelo, número de serie y dirección MAC en la página del dispositivo, el reloj de
  la central como sensor y un botón *Poner en hora la central* (solo al pulsarlo). Al añadirla, la central se busca en
  la red. **Salidas** (desactivadas por defecto, experimental): solo las que usted indique, nunca una salida de sirena.
- **Con horario:** un blueprint que arma y desarma a horas fijas, con aviso previo; desarma solo si está armado,
  nunca durante una alarma. El programador horario de la central no es accesible por esta interfaz.
- **Opcional:** pedir código al armar y/o desarmar (por separado; desactivado por defecto), anulación de zonas
  (desactivada por defecto, nunca para zonas de incendio), borrar memoria de alarma (experimental).
- **Avisos** cuando la central está ocupada o no accesible; **teclado virtual** en
  [examples/dashboard-keypad.yaml](examples/dashboard-keypad.yaml).
- **Idiomas:** inglés, neerlandés, español y alemán.

No lee el historial de la central, no muestra la pantalla del teclado, no activa la sirena ni cambia la programación.

## En la central

Active la interfaz genérica: **TCP**, cifrado **Basic**, puerto **6502**, una clave de hasta 16 caracteres; un
**código de usuario** propio para Home Assistant; una dirección IP fija. La central acepta **una sola conexión**:
desactive la integración durante el mantenimiento con el software de instalación.

## Instalación con HACS

1. **HACS › ⋮ › Repositorios personalizados**, pegue
   `https://github.com/Virki-Workspace/ha-alphavision`, tipo **Integración**.
2. Busque **Alphatronics AlphaVision**, **Descargar**, reinicie Home Assistant.
3. *Ajustes › Dispositivos y servicios › Añadir integración*, **Alphatronics AlphaVision**.

Más información: [README.md](README.md) (inglés), [PROTOCOL.md](PROTOCOL.md). Información de producto y firmware:
[sitio web de Alphatronics](https://www.alphatronics.nl/), a través de su instalador.
