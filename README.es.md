# BitoRomMES

[English](README.md) | **Español**

## Descripción

BitoRomMES es una applicación para Mac (por ahora) que se conecta a tu propio servidor de [RomM](https://github.com/rommapp/romm) y de permite explorar tu biblioteca, descargar juegos, archivos BIOS, imágenes y detalles de los juegos directamente en las carpetas que usa [ES-DE](https://es-de.org).

Es para quienes tienen todos su juegos en RomM pero solo quieren unos cuantos en las computadoras donde juegan.

La hice porque uso RomM y me encanta, pero también tengo algunas Macs y una computadora con Linux que uso para emular, con ES-DE como frontend, y no quiero tener toda mi biblioteca ahí. Solo unos cuantos juegos para que juegue la familia. Una ves cada semana o dos, agrego uno o dos juegos de mi biblioteca de RomM, para que no sea demasiado para los niños.

Pasar esos juegos a cada computadora era muy latoso. O los descargaba de RomM a la carpeta de Descargas y luego los movía a mano a la carpeta de roms correcta, o me conectaba a mi servidor y copiaba los archivos desde el Finder. Así que hice esta app para explorar y descargar fácilmente, sin complicaciones.

![BitoRomMES mostrando la plataforma Game Boy Advance](assets/screenshots/ES-01-bitorommes-plataformas.png)

## Funciones

- Explora tus plataformas y colecciones de RomM con sus portadas.
- Busca en toda tu biblioteca (⌘K).
- Filtra cada plataforma o colección por "todos los juegos", "solo descargados" o "solo no descargados".
- Descarga un juego, o todos los juegos que te faltan de una plataforma o colección.
- Los juegos van directo a la carpeta correcta de ES-DE (por ejemplo `roms/gba`). Los juegos de varios archivos se descomprimen solos.
- Descarga de tu servidor de RomM las portadas, capturas de pantalla, marquesinas y otras imágenes, además de los detalles de cada juego para que no tengas que hacer scrapping. Tú eliges qué cosas quieres descargar.
- Actualiza las imágenes y los detalles de los juegos que ya descargaste, sin volver a descargarlos. En caso de que cambies algo en RomM.
- Ve qué archivos BIOS tienes y descarga los que faltan a donde los esperan RetroArch, PCSX2, ARMSX2 y Dolphin.
- Cada plataforma de RomM usa por defecto el nombre de carpeta de ES-DE. Si prefieres, puedes elegir una de tus propias carpetas.
- Encuentra tus carpetas de ES-DE, RetroArch, PCSX2, ARMSX2 y Dolphin y las llena para que las confirmes.
- Una lista de descargas que puedes cancelar o reintentar.
- Descarga a una tarjeta SD o unidad externa para preparar una consola portátil, sin cambiar las carpetas de tu Mac. Cada tarjeta se recuerda con su propio nombre, carpetas y nombres de carpeta por plataforma, y **Limpiar y expulsar** borra los archivos ocultos que deja macOS (`.DS_Store`, archivos `._`, `.fseventsd`, …) antes de expulsarla.
- Temas claro y oscuro.
- En español y en inglés.
- **Por ahora solo para macOS.** Hay planes de versiones para Linux y Windows.

## Instalación

Puedes descargar el dmg o compilarla desde el código fuente.

### Lo más fácil es descargar el dmg desde [Releases](https://github.com/retrobito/Bito-RomM-ES/releases).

1. Descarga el dmg y haz doble clic en él.
2. Arrastra `BitoRomMES` a tu carpeta de Aplicaciones (opcional) o a donde quieras.
3. Ábrela. Lo más probable es que macOS la bloquee la primera vez, porque la app no está firmada ni notarizada por Apple.
4. Ve a **Configuración del Sistema > Privacidad y seguridad**, baja hasta el mensaje que dice que se bloqueó BitoRomMES y haz clic en **Abrir de todos modos**. Confirma cuando te lo pida. Si tu Mac está en un sistema anterior a macOS 27, puede que estos pasos sean distintos.

Solo tienes que hacer esto una vez. Si prefieres no usar una app sin firmar, puedes compilarla tú mismo desde el código fuente (abajo).

### Ejecutar desde el código fuente

```sh
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python main.py
```

Necesitas Python 3.9 o más reciente.

Para compilar la app tú mismo, ejecuta `./build.sh`. La app queda en `dist/BitoRomMES.app`.

## Capturas de pantalla

| | | |
|:---:|:---:|:---:|
| ![Vista de plataforma](assets/screenshots/ES-01-bitorommes-plataformas.png)<br>Vista de plataforma | ![Detalle del juego](assets/screenshots/ES-02-bitorommes-plataformas-detalle.png)<br>Detalle del juego | ![Descarga de BIOS](assets/screenshots/ES-03-bitorommes-bios.png)<br>Descarga de BIOS |
| ![Conéctate a RomM](assets/screenshots/ES-04-bitorommes-config.png)<br>Conéctate a RomM | ![Define tus carpetas locales](assets/screenshots/ES-05-bitorommes-config.png)<br>Define tus carpetas locales | ![Asigna tus carpetas locales](assets/screenshots/ES-06-bitorommes-config.png)<br>Asigna tus carpetas locales |

## Cómo usar BitoRomMES

- La primera vez que la abres, una configuración rápida te guía por todo lo de abajo.
- **Conéctate:** escribe la dirección de tu servidor RomM y una clave de API de tu perfil de RomM, y haz clic en **Probar conexión**.
- **Carpetas:** elige tus carpetas de ROMs y de BIOS, y las carpetas de medios y gamelists de ES-DE. Lo que la app detecta ya viene lleno.
- **Carpetas por plataforma:** revisa en qué carpeta se descarga cada plataforma de RomM. Por defecto se usa el nombre de ES-DE.
- **Explora:** elige una plataforma o colección en la barra lateral, o busca con ⌘K. Haz clic en un juego para ver sus detalles.
- **Descarga:** haz clic en el botón de descarga en la portada de un juego, o en **Descargar juego** en sus detalles. Usa **Descargar todo** para bajar todos los juegos que todavía no tienes.
- **BIOS:** abre **BIOS** arriba, haz clic en **Seleccionar faltantes** y luego en **Descargar seleccionados**, o selecciona solo los que quieres descargar.
- **Descargas:** abre **Descargas** arriba para ver el progreso, cancelar o reintentar las descargas fallidas.
- **Tarjetas SD y unidades:** en **Descargar en**, arriba en la barra lateral, elige **Agregar tarjeta SD o unidad…**, ponle un nombre a la tarjeta y elige sus carpetas de ROMs y de BIOS. La barra lateral siempre muestra adónde van las descargas; puedes volver a **Esta Mac** cuando quieras. Para cambiar en qué carpeta de la tarjeta se descarga cada plataforma, elige **Administrar tarjetas SD y unidades…** y luego **Carpetas por plataforma…** junto a la tarjeta. Al terminar, haz clic en **Limpiar y expulsar**.
- **Reinicia ES-DE** (o actualiza sus listas de juegos) para ver los juegos nuevos.
- Puedes cambiar todo esto después en **Configuración**.

## Aviso legal

- BitoRomMES es solo una app complementaria entre RomM y ES-DE. No incluye, distribuye ni enlaza a ROMs, BIOS, firmware ni claves de descifrado.
- Usa solo juegos, archivos BIOS y firmware que tengas legalmente. Tú eres responsable de cumplir las leyes de derechos de autor de donde vives.
- BitoRomMES no está afiliada, respaldada ni patrocinada por RomM, ES-DE, RetroArch, PCSX2, ARMSX2, Dolphin, ni por ningún fabricante de consolas o editor de juegos.
- Todas las marcas registradas, títulos de juegos y portadas pertenecen a sus respectivos dueños y se usan solo para describir o mostrar cómo funciona la app.
- BitoRomMES solo se comunica con el servidor RomM que configures. No recopila ni envía datos a ningún otro lugar.
- BitoRomMES escribe archivos en tus carpetas de ROMs, BIOS y ES-DE, incluidas las gamelists de ES-DE. Haz un respaldo de esas carpetas antes de empezar, sobre todo si editaste tus gamelists a mano.
- Esta aplicación fue hecha con mucho apoyo de Claude Code. No es muy complicada y puedes ver el código, pero les aviso por si prefieren no usar aplicaciones que tienen apoyo de IA.
- Este software se ofrece "tal cual", sin garantía de ningún tipo. Consulta la [licencia](LICENSE) para más detalles.

## Licencia

BitoRomMES está bajo la [Licencia Pública General Affero de GNU v3.0](LICENSE).
