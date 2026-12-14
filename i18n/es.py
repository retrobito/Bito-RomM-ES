"""
Spanish (Mexico) text, keyed by the English text in the code.

Conventions: the user is addressed as "tú"; Mexican words ("ingresa",
"agregar", "computadora", "videos", "la Mac"); sentence case for buttons,
menus and titles, as macOS does in Spanish. Agreed terms: "imágenes" for
artwork, "saves" (kept in English) for save files, "lista de descargas"
for the download queue, "el BIOS".

{name} placeholders must stay as they are (tests/test_i18n.py checks).
"""

TEXT = {
    # Menus, sidebar and top bar
    "File": "Archivo",
    "Quit": "Salir",
    "Settings…": "Configuración…",
    "View": "Visualización",
    "Refresh Library": "Actualizar biblioteca",
    "Show Downloads": "Mostrar descargas",
    "Search library": "Buscar en la biblioteca",
    "Platforms": "Plataformas",
    "Collections": "Colecciones",
    "LIBRARY": "BIBLIOTECA",
    "Settings": "Configuración",
    "Download BIOS files from RomM": "Descargar archivos BIOS de RomM",
    "Sync Saves": "Sincronizar saves",
    "Compare and sync save files with RomM": "Comparar y sincronizar tus saves con RomM",
    "Sync Saves isn't available yet": "La sincronización de saves aún no está disponible",
    "Downloads": "Descargas",
    "Downloads ({n})": "Descargas ({n})",
    "Show the download queue": "Mostrar la lista de descargas",
    "{name}: {n} game": "{name}: {n} juego",
    "{name}: {n} games": "{name}: {n} juegos",
    "Couldn't load your library: {error}": "No se pudo cargar tu biblioteca: {error}",

    # Quitting and restarting
    "Settings saved.": "Configuración guardada.",
    "Settings saved. {app} will be in the new language after it restarts.":
        "Configuración guardada. {app} cambiará de idioma cuando se reinicie.",
    "Restart Now": "Reiniciar ahora",
    "Later": "Más tarde",
    "{n} download hasn't finished. If you restart now, it's cancelled and nothing "
    "half-finished is left behind.":
        "{n} descarga no ha terminado. Si reinicias ahora, se cancelará y no quedará "
        "nada a medias.",
    "{n} downloads haven't finished. If you restart now, the current one is cancelled "
    "and nothing half-finished is left behind.":
        "{n} descargas no han terminado. Si reinicias ahora, se cancelará la que está en "
        "curso y no quedará nada a medias.",
    "{n} download hasn't finished. If you quit now, it's cancelled and nothing "
    "half-finished is left behind.":
        "{n} descarga no ha terminado. Si sales ahora, se cancelará y no quedará "
        "nada a medias.",
    "{n} downloads haven't finished. If you quit now, the current one is cancelled "
    "and nothing half-finished is left behind.":
        "{n} descargas no han terminado. Si sales ahora, se cancelará la que está en "
        "curso y no quedará nada a medias.",
    "Restart Anyway": "Reiniciar de todos modos",
    "Quit Anyway": "Salir de todos modos",
    "Keep Downloading": "Seguir descargando",

    # Common
    "OK": "Aceptar",
    "Cancel": "Cancelar",
    "Close": "Cerrar",
    "Save": "Guardar",
    "Back": "Atrás",
    "Continue": "Continuar",
    "Try Again": "Reintentar",
    "Refresh": "Actualizar",
    "Update": "Actualizar",
    "Download": "Descargar",
    "Unknown": "Desconocido",
    "Loading…": "Cargando…",
    "Platform": "Plataforma",
    "Platform:": "Plataforma:",
    "Collection": "Colección",
    "Size": "Tamaño",
    "Status": "Estado",
    "Error: {error}": "Error: {error}",
    "Failed: {error}": "Error: {error}",
    "{n} failed": "{n} con error",

    # Game grid
    "All Games": "Todos los juegos",
    "Downloaded Only": "Solo descargados",
    "Not Downloaded Only": "Solo no descargados",
    "Which games to show": "Qué juegos mostrar",
    "Download All": "Descargar todo",
    "Download every game shown here that you don't have yet":
        "Descargar todos los juegos que se muestran aquí y que aún no tienes",
    "More download options": "Más opciones de descarga",
    "Download All Missing Games…": "Descargar todos los juegos faltantes…",
    "Update Artwork & Details for Downloaded Games…":
        "Actualizar imágenes y detalles de los juegos descargados…",
    "{n} GAME": "{n} JUEGO",
    "{n} GAMES": "{n} JUEGOS",
    "{shown} OF {n} GAME": "{shown} DE {n} JUEGO",
    "{shown} OF {n} GAMES": "{shown} DE {n} JUEGOS",
    "LOADING…": "CARGANDO…",
    "SEARCHING…": "BUSCANDO…",
    "Queued": "En la lista",
    "Downloaded": "Descargado",
    "Not downloaded": "No descargado",
    "Download failed": "Error al descargar",
    "Couldn't load the games: {error}": "No se pudieron cargar los juegos: {error}",
    "ROMs folder": "Carpeta de ROMs",
    "You already have every game in {name}, or the rest are already in the download queue.":
        "Ya tienes todos los juegos de {name}, o los demás ya están en la lista de descargas.",
    "Not enough space: this game needs {size}, but only {free} is free on the drive "
    "with your ROMs folder.":
        "No hay suficiente espacio: este juego necesita {size}, pero solo quedan {free} "
        "libres en el disco de tu carpeta de ROMs.",
    "Not enough space: these {n} games need {size}, but only {free} is free on the "
    "drive with your ROMs folder.":
        "No hay suficiente espacio: estos {n} juegos necesitan {size}, pero solo quedan "
        "{free} libres en el disco de tu carpeta de ROMs.",
    "<b>Download {n} game from {name}?</b> {size} ({free} free).":
        "<b>¿Descargar {n} juego de {name}?</b> {size} ({free} libres).",
    "<b>Download {n} games from {name}?</b> {size} ({free} free).":
        "<b>¿Descargar {n} juegos de {name}?</b> {size} ({free} libres).",
    "{n} game you already have will be skipped.":
        "Se omitirá {n} juego que ya tienes.",
    "{n} games you already have will be skipped.":
        "Se omitirán {n} juegos que ya tienes.",
    "Artwork and game details are saved with each game.":
        "Las imágenes y los detalles se guardan con cada juego.",
    "You haven't downloaded any games from {name} yet.":
        "Aún no has descargado ningún juego de {name}.",
    "<b>Update artwork and game details for the {n} game from {name} you've downloaded?</b>":
        "<b>¿Actualizar las imágenes y los detalles de {n} juego que descargaste de {name}?</b>",
    "<b>Update artwork and game details for the {n} games from {name} you've downloaded?</b>":
        "<b>¿Actualizar las imágenes y los detalles de los {n} juegos que descargaste "
        "de {name}?</b>",
    "Games aren't downloaded again; artwork you already have is replaced with RomM's.":
        "Los juegos no se vuelven a descargar; las imágenes que ya tienes se reemplazan "
        "por las de RomM.",

    # Game details drawer
    "Download Game": "Descargar juego",
    "Remove from Queue": "Quitar de la lista",
    "Update Artwork & Details": "Actualizar imágenes y detalles",
    "File: {name} | Size: {size}": "Archivo: {name} | Tamaño: {size}",
    "No Cover": "Sin portada",
    "Download cancelled": "Descarga cancelada",
    "Downloading %p%": "Descargando %p%",
    "Unpacking %p%": "Descomprimiendo %p%",

    # Downloads page
    "No downloads": "No hay descargas",
    "Cancel Selected": "Cancelar seleccionadas",
    "Cancel All": "Cancelar todas",
    "Retry Failed": "Reintentar las fallidas",
    "Clear Finished": "Quitar las terminadas",
    "Item": "Elemento",
    "{done} of {total} finished": "{done} de {total} terminadas",
    "{n} already downloaded": "{n} ya estaban descargadas",
    "Queued (#{n})": "En la lista (#{n})",
    "Artwork & details: {name}": "Imágenes y detalles: {name}",
    "BIOS: {name}": "BIOS: {name}",
    "Starting…": "Iniciando…",
    "Downloading": "Descargando",
    "Writing to disk…": "Escribiendo en el disco…",
    "Unpacking": "Descomprimiendo",
    "Getting game details…": "Obteniendo los detalles del juego…",
    "Saving game details…": "Guardando los detalles del juego…",
    "Cancelling…": "Cancelando…",

    # Download results
    "Cancelled": "Cancelado",
    "Already downloaded": "Ya descargado",
    "Unexpected error: {error}": "Error inesperado: {error}",
    "Saved to {n} places": "Guardado en {n} lugares",
    "Saved to the BIOS folder": "Guardado en la carpeta de BIOS",
    "Downloaded; artwork cancelled": "Descargado; imágenes canceladas",
    "Couldn't update": "No se pudo actualizar",
    "Artwork and details weren't saved": "No se guardaron las imágenes ni los detalles",
    "Downloaded with {what}": "Descargado con {what}",
    "Downloaded without artwork": "Descargado sin imágenes",
    "Saved {what}": "Se guardó: {what}",
    "Nothing was saved": "No se guardó nada",

    # BIOS page
    "BIOS Files": "Archivos BIOS",
    "Goes to": "Destino",
    "Installed": "Instalado",
    "Partly installed": "Instalado en parte",
    "Not installed": "No instalado",
    "Can't place": "Sin destino",
    "Select Missing": "Seleccionar faltantes",
    "Select None": "Quitar selección",
    "Download Selected": "Descargar seleccionados",
    "Download Selected ({n})": "Descargar seleccionados ({n})",
    "Loading BIOS files from RomM…": "Cargando los archivos BIOS de RomM…",
    "Couldn't load BIOS files from RomM: {error}":
        "No se pudieron cargar los archivos BIOS de RomM: {error}",
    "<b>BIOS folder:</b> {folder}": "<b>Carpeta de BIOS:</b> {folder}",
    "not set": "sin elegir",
    "Each file goes in the subfolder its emulator expects. PS2 files are also copied to "
    "PCSX2's and ARMSX2's BIOS folders, and GameCube files to Dolphin, when those "
    "folders are set in Settings.":
        "Cada archivo va en la subcarpeta que espera su emulador. Los archivos de PS2 "
        "también se copian a las carpetas de BIOS de PCSX2 y ARMSX2, y los de GameCube "
        "a Dolphin, si elegiste esas carpetas en Configuración.",
    "{name}: its folder ({folder}) isn't available, so it won't be copied there.":
        "{name}: su carpeta ({folder}) no está disponible, así que no se copiará ahí.",
    "{done} of {total} installed": "{done} de {total} instalados",
    "{n} BIOS file on RomM · {installed} installed":
        "{n} archivo BIOS en RomM · Instalados: {installed}",
    "{n} BIOS files on RomM · {installed} installed":
        "{n} archivos BIOS en RomM · Instalados: {installed}",
    "Downloading {n} BIOS file.": "Descargando {n} archivo BIOS.",
    "Downloading {n} BIOS files.": "Descargando {n} archivos BIOS.",
    "Progress is shown here and in Downloads.": "Puedes ver el progreso aquí y en Descargas.",

    # Where BIOS files go
    "BIOS folder": "Carpeta de BIOS",
    "RetroArch Dolphin core": "Núcleo Dolphin de RetroArch",
    "No BIOS folder is set. Choose one in Settings.":
        "No se ha elegido una carpeta de BIOS. Elige una en Configuración.",
    "Couldn't tell the region of {file}. It was saved to the BIOS folder; copy it to "
    "Dolphin's GC/<USA|EUR|JAP>/IPL.bin yourself.":
        "No se pudo identificar la región de {file}. Se guardó en la carpeta de BIOS; "
        "cópialo tú a GC/<USA|EUR|JAP>/IPL.bin en la carpeta de Dolphin.",
    "Dolphin's user folder isn't set, so the GameCube BIOS was only saved for RetroArch. "
    "Set it in Settings to use standalone Dolphin.":
        "No se eligió la carpeta de usuario de Dolphin, así que el BIOS de GameCube solo "
        "se guardó para RetroArch. Elígela en Configuración para usar Dolphin por separado.",

    # First-run setup
    "Welcome to {app}": "Te damos la bienvenida a {app}",
    "A few steps to get you set up.": "Solo unos pasos para dejar todo listo.",
    "Connect to RomM": "Conéctate a RomM",
    "Enter your RomM server's address and an API key, then test the connection.":
        "Ingresa la dirección de tu servidor RomM y una clave de API, y luego prueba "
        "la conexión.",
    "Choose Folders": "Elige las carpetas",
    "Where should games and BIOS files go? Anything detected is filled in; choose the "
    "rest yourself.":
        "¿Dónde se deben guardar los juegos y los archivos BIOS? Lo que se detectó ya "
        "está llenado; elige el resto.",
    "Platform Directory Mapping": "Carpetas por plataforma",
    "Check which local folder each RomM platform downloads into.":
        "Revisa en qué carpeta local se descarga cada plataforma de RomM.",
    "{app} lets you:\n\n"
    "• Browse your RomM library\n"
    "• Download games into the right ES-DE folders\n"
    "• Download BIOS files for your emulators\n"
    "• Download artwork and game details for ES-DE\n":
        "{app} te permite:\n\n"
        "• Explorar tu biblioteca de RomM\n"
        "• Descargar juegos en las carpetas correctas de ES-DE\n"
        "• Descargar archivos BIOS para tus emuladores\n"
        "• Descargar imágenes y detalles de los juegos para ES-DE\n",
    "STEP {n} OF {total}": "PASO {n} DE {total}",
    "Start Using {app}": "Empezar a usar {app}",

    # Settings
    "Connection": "Conexión",
    "Folders": "Carpetas",
    "Appearance": "Apariencia",
    "RomM Server": "Servidor RomM",
    "Your RomM server's address and an API key from your RomM profile.":
        "La dirección de tu servidor RomM y una clave de API de tu perfil de RomM.",
    "Server URL:": "URL del servidor:",
    "API Key:": "Clave de API:",
    "Show": "Mostrar",
    "Hide": "Ocultar",
    "Test Connection": "Probar conexión",
    "Testing…": "Probando…",
    "Connected": "Conectado",
    "Couldn't connect to the server": "No se pudo conectar al servidor",
    "Enter the server URL and API key": "Ingresa la URL del servidor y la clave de API",
    "Enter the server URL and API key.": "Ingresa la URL del servidor y la clave de API.",
    "Enter the server URL and API key in the Connection tab to load the platforms.":
        "Ingresa la URL del servidor y la clave de API en la pestaña Conexión para cargar "
        "las plataformas.",
    "Auto follows your system's light or dark setting.":
        "Automático usa el modo claro u oscuro de tu sistema.",
    "Theme:": "Tema:",
    "Auto": "Automático",
    "Dark": "Oscuro",
    "Light": "Claro",
    "Language": "Idioma",
    "Language:": "Idioma:",
    "Auto uses your system's language if it's English or Spanish, otherwise English.":
        "Automático usa el idioma de tu sistema si es inglés o español; si no, inglés.",
    "Changing the language requires restarting {app}. "
    "Choose the language you want, then click Save.":
        "Para cambiar el idioma, hay que reiniciar {app}. "
        "Elige el idioma que quieras y haz clic en Guardar.",

    # Folders form
    "Library": "Biblioteca",
    "Where downloaded games and BIOS files go.":
        "Dónde se guardan los juegos y archivos BIOS que descargas.",
    "ROMs folder:": "Carpeta de ROMs:",
    "BIOS folder:": "Carpeta de BIOS:",
    "Choose your ROMs folder": "Elige tu carpeta de ROMs",
    "Choose your BIOS folder": "Elige tu carpeta de BIOS",
    "Games go in a subfolder per system, named the way ES-DE expects (e.g. roms/gc, "
    "roms/ps2).":
        "Los juegos se guardan en una subcarpeta por sistema, con el nombre que espera "
        "ES-DE (p. ej., roms/gc, roms/ps2).",
    "Laid out like RetroArch's System folder. Point RetroArch's System directory, and "
    "PCSX2's and ARMSX2's BIOS folder, here.":
        "Organizada como la carpeta System de RetroArch. Configura aquí el directorio "
        "System de RetroArch y la carpeta de BIOS de PCSX2 y ARMSX2.",
    "Artwork and game details for ES-DE.": "Imágenes y detalles de los juegos para ES-DE.",
    "Media folder:": "Carpeta de medios:",
    "Gamelists folder:": "Carpeta de gamelists:",
    "Choose ES-DE's media folder": "Elige la carpeta de medios de ES-DE",
    "Choose ES-DE's gamelists folder": "Elige la carpeta de gamelists de ES-DE",
    "Game titles, descriptions, release dates, etc. from RomM are saved here. Usually "
    "~/ES-DE/gamelists.":
        "Aquí se guardan los títulos, descripciones, fechas de lanzamiento, etc. de RomM. "
        "Normalmente es ~/ES-DE/gamelists.",
    "Download:": "Descargar:",
    "Artwork RomM has for each game. Videos and manuals can be large.":
        "Las imágenes que RomM tiene de cada juego. Los videos y manuales pueden ser pesados.",
    "Saves folder:": "Carpeta de saves:",
    "Choose RetroArch's saves folder": "Elige la carpeta de saves de RetroArch",
    "User folder:": "Carpeta de usuario:",
    "Choose Dolphin's user folder": "Elige la carpeta de usuario de Dolphin",
    "Needed for the GameCube BIOS: Dolphin loads it from <user folder>/GC/<region>/IPL.bin. "
    "Usually ~/Library/Application Support/Dolphin.":
        "Necesaria para el BIOS de GameCube: Dolphin lo carga desde "
        "<carpeta de usuario>/GC/<región>/IPL.bin. Normalmente es "
        "~/Library/Application Support/Dolphin.",
    "Choose Dolphin's saves folder": "Elige la carpeta de saves de Dolphin",
    "Extra BIOS folder:": "Carpeta de BIOS adicional:",
    "Choose a folder for {name}'s BIOS files": "Elige una carpeta para los archivos BIOS de {name}",
    "Usually empty: PS2 BIOS files go in your BIOS folder, so point {name} there. Fill "
    "this in only if {name} must use another folder; the files are copied there too.":
        "Normalmente vacía: los archivos BIOS de PS2 van en tu carpeta de BIOS, así que "
        "configura {name} para que use esa. Llénala solo si {name} tiene que usar otra "
        "carpeta; los archivos también se copian ahí.",
    "Memory cards:": "Tarjetas de memoria:",
    "Choose {name}'s memory card folder": "Elige la carpeta de tarjetas de memoria de {name}",
    "Detect Folders": "Detectar carpetas",
    "Fill empty fields from installed emulators and ES-DE":
        "Llenar los campos vacíos a partir de los emuladores instalados y ES-DE",
    "Browse…": "Elegir…",
    "Choose a ROMs folder.": "Elige una carpeta de ROMs.",
    "Choose a BIOS folder.": "Elige una carpeta de BIOS.",
    "Found: {names}.": "Encontrados: {names}.",
    "Not found: {names}. Choose those folders yourself if you use them.":
        "No encontrados: {names}. Si los usas, elige sus carpetas manualmente.",
    "{name} looks for BIOS files in {theirs}. Change its BIOS folder to {bios} in "
    "{name}'s settings so it finds the PS2 BIOS.":
        "{name} busca los archivos BIOS en {theirs}. Cambia su carpeta de BIOS a {bios} "
        "en la configuración de {name} para que encuentre el BIOS de PS2.",
    "ES-DE's ROMs folder ({folder}) isn't available. If it's on an external drive, "
    "connect it before downloading.":
        "La carpeta de ROMs de ES-DE ({folder}) no está disponible. Si está en un disco "
        "externo, conéctalo antes de descargar.",
    "ES-DE's \"Game media directory\" setting is your ROMs folder, so ES-DE looks for "
    "artwork in roms/<system>/covers. If your artwork is somewhere else (usually "
    "~/ES-DE/downloaded_media), change that setting in ES-DE under Other Settings, then "
    "click Detect Folders again.":
        "La opción \"Game media directory\" de ES-DE es tu carpeta de ROMs, así que ES-DE "
        "busca las imágenes en roms/<system>/covers. Si tus imágenes están en otro lugar "
        "(normalmente ~/ES-DE/downloaded_media), cambia esa opción en ES-DE en Other "
        "Settings y luego haz clic otra vez en Detectar carpetas.",

    # Platform folders
    "Local Folder": "Carpeta local",
    "Changing a folder doesn't move games you've already downloaded; they stay where "
    "they are.":
        "Cambiar una carpeta no mueve los juegos que ya descargaste; se quedan donde están.",
    "Loading platforms…": "Cargando plataformas…",
    "Couldn't load the platforms from RomM: {error}":
        "No se pudieron cargar las plataformas de RomM: {error}",
    "RomM platform: {slug}": "Plataforma de RomM: {slug}",
    "Folder inside your ROMs folder": "Carpeta dentro de tu carpeta de ROMs",
    "The folder is already in your ROMs folder.": "La carpeta ya existe en tu carpeta de ROMs.",
    "It will be created when you download the first game.":
        "Se creará cuando descargues el primer juego.",
    "Also used by {names}": "También la usa: {names}",
    "Games from these platforms would be mixed in one folder.":
        "Los juegos de estas plataformas quedarían mezclados en una sola carpeta.",
    "Not an ES-DE folder": "No es una carpeta de ES-DE",
    "ES-DE won't show games from this folder unless you've added it as a custom system.":
        "ES-DE no mostrará los juegos de esta carpeta a menos que la hayas agregado como "
        "sistema personalizado.",
    "Folder exists": "La carpeta existe",
    "New folder, created on first download": "Carpeta nueva; se crea con la primera descarga",
    "ES-DE system: {name}": "Sistema de ES-DE: {name}",
    "ES-DE has no system for this platform.": "ES-DE no tiene un sistema para esta plataforma.",

    # Sync saves
    "Scan": "Escanear",
    "Scanning…": "Escaneando…",
    "Choose a platform and click Scan.": "Elige una plataforma y haz clic en Escanear.",
    "Save Name": "Nombre del save",
    "On This Mac": "En esta Mac",
    "On RomM": "En RomM",
    "Sync All": "Sincronizar todo",
    "Upload to RomM": "Subir a RomM",
    "Download from RomM": "Descargar de RomM",
    "Conflict": "Conflicto",
    "In sync": "Sincronizado",
    "Found {n} save file.": "Se encontró {n} save.",
    "Found {n} save files.": "Se encontraron {n} saves.",
    "{up} to upload, {down} to download": "{up} para subir, {down} para descargar",
    "{n} conflict (left alone)": "{n} conflicto (sin cambios)",
    "{n} conflicts (left alone)": "{n} conflictos (sin cambios)",
    "Syncing {name}…": "Sincronizando {name}…",
    "Sync finished: {up} uploaded, {down} downloaded":
        "Sincronización terminada: {up} subidos, {down} descargados",

    # Artwork kinds (ES-DE media folders)
    "Covers": "Portadas",
    "Screenshots": "Capturas de pantalla",
    "Title screens": "Pantallas de título",
    "Marquees (logos)": "Marquesinas (logos)",
    "3D boxes": "Cajas 3D",
    "Back covers": "Contraportadas",
    "Fan art": "Fan art",
    "Physical media": "Medios físicos",
    "Mix images": "Imágenes compuestas",
    "Videos": "Videos",
    "Manuals": "Manuales",

    # Downloading: problems and progress
    "No {label} is set. Choose one in Settings.":
        "No se ha elegido una {label}. Elige una en Configuración.",
    "The {label} ({folder}) isn't available. If it's on an external drive, check that "
    "the drive is connected.":
        "La {label} ({folder}) no está disponible. Si está en un disco externo, revisa "
        "que esté conectado.",
    "ES-DE media folder": "Carpeta de medios de ES-DE",
    "ES-DE gamelists folder": "Carpeta de gamelists de ES-DE",
    "Saving {what}": "Guardando {what}",
    "game details": "detalles del juego",
    "RomM didn't say which platform this game belongs to":
        "RomM no indicó a qué plataforma pertenece este juego",
    "The server didn't send a zip for this multi-file game":
        "El servidor no envió un zip para este juego de varios archivos",
    "{path} already exists. Move or delete it, then try again.":
        "{path} ya existe. Muévelo o bórralo y vuelve a intentarlo.",
    "The game isn't downloaded": "El juego no está descargado",
    "not an image ES-DE can use": "no es una imagen que ES-DE pueda usar",
    "No cover art available": "No hay portada disponible",
    "The cover is {error}": "La portada {error}",
    "Couldn't save the cover: {error}": "No se pudo guardar la portada: {error}",
    "Couldn't save the game: {error}": "No se pudo guardar el juego: {error}",
    "Couldn't get game details from RomM: {error}":
        "No se pudieron obtener los detalles del juego de RomM: {error}",
    "Artwork wasn't saved. {error}": "No se guardaron las imágenes. {error}",
    "Couldn't download the {what} from RomM": "No se pudo descargar de RomM: {what}",
    "ES-DE is open, so it won't show the new details until you quit and reopen it.":
        "ES-DE está abierto, así que no mostrará los nuevos detalles hasta que lo cierres "
        "y lo vuelvas a abrir.",
    "Game details weren't saved. {error}": "No se guardaron los detalles del juego. {error}",
    "Couldn't update ES-DE's game list: {error}":
        "No se pudo actualizar la lista de juegos de ES-DE: {error}",
    "Not copied for {name}: its folder ({folder}) isn't available. Check the folder in "
    "Settings.":
        "No se copió para {name}: su carpeta ({folder}) no está disponible. Revisa la "
        "carpeta en Configuración.",
    "Couldn't write the BIOS file: {error}": "No se pudo escribir el archivo BIOS: {error}",
    "Unusable file name: {name}": "Nombre de archivo no válido: {name}",
    "Zip entry outside the target folder: {name}":
        "Un archivo del zip queda fuera de la carpeta de destino: {name}",

    # RomM server
    "Cannot connect to server: {url}": "No se puede conectar al servidor: {url}",
    "The server took too long to respond: {url}": "El servidor tardó demasiado en responder: {url}",
    "Request failed: {error}": "Error en la solicitud: {error}",
    "Invalid API key": "Clave de API no válida",
    "This API key isn't allowed to do that": "Esta clave de API no tiene permiso para hacer eso",
    "Not found on the server: {what}": "No se encontró en el servidor: {what}",
    "HTTP error: {code}": "Error HTTP: {code}",
    "Download incomplete: got {done:,} of {total:,} bytes":
        "Descarga incompleta: se recibieron {done:,} de {total:,} bytes",
    "Download failed: {error}": "Error al descargar: {error}",
    "Download failed: the server stopped responding":
        "Error al descargar: el servidor dejó de responder",
    "Download failed: lost connection to {url}": "Error al descargar: se perdió la conexión con {url}",
    "Couldn't write {path}: {error}": "No se pudo escribir {path}: {error}",
    "RomM didn't send an id or file name for this game":
        "RomM no envió un id ni un nombre de archivo para este juego",
    "RomM didn't send an id or file name for this BIOS file":
        "RomM no envió un id ni un nombre de archivo para este archivo BIOS",
    "Save upload failed: {error}": "No se pudo subir el save: {error}",

    # SD cards and external drives as download destinations
    "This Mac": "Esta Mac",
    "This Computer": "Esta computadora",
    "Main folders": "Carpetas principales",
    "DOWNLOAD TO": "DESCARGAR EN",
    "Download To": "Descargar en",
    "Choose where games and BIOS files are downloaded to":
        "Elige dónde se descargan los juegos y archivos BIOS",
    "Not connected": "No conectada",
    "{size} free": "{size} libres",
    "{name} (not connected)": "{name} (no conectada)",
    "Add SD Card or Drive…": "Agregar tarjeta SD o unidad…",
    "Manage SD Cards & Drives…": "Administrar tarjetas SD y unidades…",
    "Clean & Eject": "Limpiar y expulsar",
    "“{name}” isn't connected.": "“{name}” no está conectada.",
    "“{name}” isn't connected. Connect it, or choose {local} under Download To in the sidebar.":
        "“{name}” no está conectada. Conéctala, o elige {local} en Descargar en, "
        "en la barra lateral.",
    "No {label} is set for “{name}”. Set one in SD Cards & Drives.":
        "“{name}” no tiene {label}. Elige una en Tarjetas SD y unidades.",
    "Couldn't delete: {files}.": "No se pudo borrar: {files}.",
    "unknown error": "error desconocido",
    "Download to “{name}” Again": "Volver a descargar en “{name}”",
    "Downloads to “{name}” haven't finished. Wait for them or cancel them first.":
        "Las descargas a “{name}” no han terminado. Espera a que terminen o cancélalas primero.",
    "Eject it from the system tray instead.": "Expúlsala desde la bandeja del sistema.",
    "No ES-DE media folder is set": "No hay una carpeta de medios de ES-DE",
    "<b>BIOS folder on “{dest}”:</b> {folder}": "<b>Carpeta de BIOS en “{dest}”:</b> {folder}",
    "Each file goes in the subfolder its emulator expects. GameCube files also go in "
    "GC/<region>/IPL.bin for standalone Dolphin. Nothing is saved to {local}.":
        "Cada archivo va en la subcarpeta que espera su emulador. Los archivos de GameCube "
        "también van en GC/<region>/IPL.bin para Dolphin. No se guarda nada en {local}.",
    "<b>Download {n} game from {name} to “{dest}”?</b> {size} ({free} free).":
        "<b>¿Descargar {n} juego de {name} en “{dest}”?</b> {size} ({free} libres).",
    "<b>Download {n} games from {name} to “{dest}”?</b> {size} ({free} free).":
        "<b>¿Descargar {n} juegos de {name} en “{dest}”?</b> {size} ({free} libres).",
    "Not enough space: this game needs {size}, but only {free} is free on “{dest}”.":
        "No hay espacio suficiente: este juego necesita {size}, pero solo quedan {free} "
        "libres en “{dest}”.",
    "Not enough space: these {n} games need {size}, but only {free} is free on “{dest}”.":
        "No hay espacio suficiente: estos {n} juegos necesitan {size}, pero solo quedan "
        "{free} libres en “{dest}”.",
    "“{dest}” has no ES-DE folders, so no artwork or game details are saved to it. "
    "Set them in SD Cards & Drives.":
        "“{dest}” no tiene carpetas de ES-DE, así que no se guardan imágenes ni detalles "
        "de juegos en ella. Elígelas en Tarjetas SD y unidades.",
    "Downloads to “{dest}”": "Descarga en “{dest}”",
    "On “{dest}”": "En “{dest}”",
    "Not on “{dest}”": "No está en “{dest}”",

    # SD Cards & Drives page
    "SD Cards & Drives": "Tarjetas SD y unidades",
    "Done": "Listo",
    "Download games and BIOS files straight to an SD card or external drive, e.g. to set "
    "up a handheld. Each card has its own folders and platform folder names; {local}'s "
    "folders in Settings aren't changed. Choose where downloads go under Download To in "
    "the sidebar.":
        "Descarga juegos y archivos BIOS directamente a una tarjeta SD o unidad externa, por "
        "ejemplo para preparar una consola portátil. Cada tarjeta tiene sus propias carpetas "
        "y nombres de carpeta por plataforma; las carpetas de {local} en Configuración no "
        "cambian. Elige dónde se descarga en Descargar en, en la barra lateral.",
    "Your Cards and Drives": "Tus tarjetas y unidades",
    "Connected, Not Added Yet": "Conectadas, sin agregar",
    "ROMs: {roms} · BIOS: {bios}": "ROMs: {roms} · BIOS: {bios}",
    "with ES-DE artwork and details": "con imágenes y detalles para ES-DE",
    "Not connected (last seen as “{name}”)": "No conectada (la última vez se llamaba “{name}”)",
    "Downloading here": "Descargando aquí",
    "Download Here": "Descargar aquí",
    "Forget": "Olvidar",
    "Add…": "Agregar…",
    "None yet. Insert an SD card or connect a drive, then add it below.":
        "Todavía ninguna. Inserta una tarjeta SD o conecta una unidad y agrégala abajo.",
    "Insert an SD card or connect a drive and it shows up here.":
        "Inserta una tarjeta SD o conecta una unidad y aparecerá aquí.",
    "Insert an SD card or connect a drive. It shows up here, ready to add.":
        "Inserta una tarjeta SD o conecta una unidad. Aparecerá aquí, lista para agregar.",
    "<b>Forget “{name}”?</b> {app} stops listing it and forgets its folders. Nothing on "
    "the card is deleted, and you can add it again later.":
        "<b>¿Olvidar “{name}”?</b> {app} deja de mostrarla y olvida sus carpetas. No se borra "
        "nada de la tarjeta y puedes volver a agregarla después.",
    "Forgot “{name}”.": "Se olvidó “{name}”.",
    "Added “{name}”. Downloads now go to it.": "Se agregó “{name}”. Ahora las descargas van ahí.",
    "Saved “{name}”.": "Se guardó “{name}”.",
    "Back to Library": "Volver a la biblioteca",
    "Add “{name}”": "Agregar “{name}”",
    "Edit “{name}”": "Editar “{name}”",
    "SD Card or Drive": "Tarjeta SD o unidad",
    "Name:": "Nombre:",
    "e.g. Retroid Pocket 5": "p. ej., Retroid Pocket 5",
    "Drive:": "Unidad:",
    "Not connected (last seen as “{name}”). Connect it to browse its folders.":
        "No conectada (la última vez se llamaba “{name}”). Conéctala para elegir sus carpetas.",
    "Folders on the card. They're created on the first download if they aren't there yet.":
        "Carpetas en la tarjeta. Si todavía no existen, se crean con la primera descarga.",
    "Laid out like RetroArch's System folder, with the subfolders emulators need, e.g. dc/ "
    "for Flycast. GameCube BIOS files also go in GC/<region>/IPL.bin for standalone Dolphin.":
        "Organizada como la carpeta System de RetroArch, con las subcarpetas que necesitan "
        "los emuladores, por ejemplo dc/ para Flycast. El BIOS de GameCube también va en "
        "GC/<region>/IPL.bin para Dolphin.",
    "Optional. Leave both folders empty to copy only games and BIOS files.":
        "Opcional. Deja ambas carpetas vacías para copiar solo juegos y archivos BIOS.",
    "macOS Files": "Archivos de macOS",
    "Connect to your RomM server in Settings first.":
        "Primero conéctate a tu servidor RomM en Configuración.",
    "Choose a folder on the card": "Elige una carpeta en la tarjeta",
    "That folder isn't on “{name}”. Choose a folder on the card.":
        "Esa carpeta no está en “{name}”. Elige una carpeta en la tarjeta.",
    "Choose a folder inside the card, not the card itself.":
        "Elige una carpeta dentro de la tarjeta, no la tarjeta misma.",
    "Give the card a name.": "Ponle un nombre a la tarjeta.",
    "“{folder}” isn't a folder on the card. Use a path such as roms or ES-DE/gamelists.":
        "“{folder}” no es una carpeta de la tarjeta. Usa una ruta como roms o ES-DE/gamelists.",
    'Games go in a subfolder per system, named the way ES-DE expects (e.g. roms/gc, roms/ps2). If the handheld uses other names, change them in the Platform Folders tab above.':
        'Los juegos van en una subcarpeta por sistema, con el nombre que espera ES-DE (por ejemplo, roms/gc, roms/ps2). Si la consola usa otros nombres, cámbialos en la pestaña Carpetas por plataforma, arriba.',
    'Platform Folders':
        'Carpetas por plataforma',
    'Clean & Eject deletes the hidden files macOS leaves on a card (.DS_Store, ._ files, .fseventsd, .Trashes and __MACOSX folders), then ejects it. Games, BIOS files and everything else on the card stay as they are.':
        'Limpiar y expulsar borra los archivos ocultos que macOS deja en una tarjeta (.DS_Store, archivos ._, carpetas .fseventsd, .Trashes y __MACOSX) y luego la expulsa. Los juegos, los archivos BIOS y todo lo demás de la tarjeta quedan como están.',
    'Folders…':
        'Carpetas…',
    'Platform Folders…':
        'Carpetas por plataforma…',
    'Which folder on the card each RomM platform downloads into':
        'En qué carpeta de la tarjeta se descarga cada plataforma de RomM',
    "Deletes the hidden files macOS leaves on the card (.DS_Store, ._ files, .fseventsd, .Trashes), then ejects it. Games and BIOS files aren't touched.":
        'Borra los archivos ocultos que macOS deja en la tarjeta (.DS_Store, archivos ._, .fseventsd, .Trashes) y luego la expulsa. Los juegos y archivos BIOS no se tocan.',
    'Clean & Eject “{name}”':
        'Limpiar y expulsar “{name}”',
    'the {name} platform':
        'la plataforma {name}',
    'the “{name}” collection':
        'la colección “{name}”',
    'the search results for “{query}”':
        'los resultados de “{query}”',
    'Ejecting “{name}”…':
        'Expulsando “{name}”…',
    'Cleaning “{name}”: {n} folder checked…':
        'Limpiando “{name}”: {n} carpeta revisada…',
    'Cleaning “{name}”: {n} folders checked…':
        'Limpiando “{name}”: {n} carpetas revisadas…',
    'Cleaning “{name}”…':
        'Limpiando “{name}”…',
    "Don't remove the card yet. This takes a few seconds, or up to a minute for a full card.":
        'No saques la tarjeta todavía. Tarda unos segundos, o hasta un minuto si está llena.',
    'Deleted {n} macOS file or folder ({size}).':
        'Se borró {n} archivo o carpeta de macOS ({size}).',
    'Deleted {n} macOS files and folders ({size}).':
        'Se borraron {n} archivos y carpetas de macOS ({size}).',
    'There were no macOS files to delete.':
        'No había archivos de macOS que borrar.',
    '“{name}” is clean and ejected. You can remove it now.':
        '“{name}” está limpia y expulsada. Ya puedes sacarla.',
    "“{name}” is clean, but macOS couldn't eject it: {error}":
        '“{name}” está limpia, pero macOS no pudo expulsarla: {error}',
    'These folders are for {local}. Each SD card has its own: choose Manage SD Cards & Drives under Download To in the sidebar, then Platform Folders… next to the card.':
        'Estas carpetas son para {local}. Cada tarjeta SD tiene las suyas: elige Administrar tarjetas SD y unidades en Descargar en, en la barra lateral, y luego Carpetas por plataforma… junto a la tarjeta.',
    "{command} didn't finish in {n} seconds":
        '{command} no terminó en {n} segundos',
    'Delete the hidden files macOS leaves on “{name}”, then eject it':
        'Borra los archivos ocultos que macOS deja en “{name}” y luego la expulsa',
    'Still trying to eject “{name}” another way…':
        'Intentando expulsar “{name}” de otra forma…',
    'You can also eject it in Finder.':
        'También puedes expulsarla en el Finder.',
    'New Folder…':
        'Nueva carpeta…',
    'Folder name, then Return':
        'Nombre de la carpeta y luego Retorno',
    "“{name}” can't be a folder name. Use letters and numbers, without / or : and not starting with a dot.":
        '“{name}” no puede ser un nombre de carpeta. Usa letras y números, sin / ni : y sin empezar con un punto.',
    'Found this folder in your ROMs folder, so games go in it.':
        'Se encontró esta carpeta en tu carpeta de ROMs, así que los juegos van ahí.',
    "Each RomM platform downloads into a folder inside your ROMs folder. It starts on the folder ES-DE expects, and uses it if it's already there. If you use another frontend, choose one of your own folders instead, or New Folder… to type a name.":
        'Cada plataforma de RomM se descarga en una carpeta dentro de tu carpeta de ROMs. De inicio es la carpeta que espera ES-DE, y se usa si ya existe. Si usas otro frontend, elige una de tus propias carpetas, o Nueva carpeta… para escribir un nombre.',
    "macOS doesn't know this disk":
        'macOS no reconoce este disco',
    "macOS didn't answer in {n} seconds":
        'macOS no respondió en {n} segundos',
    'an app still has a file open on it':
        'una app todavía tiene un archivo abierto en ella',
    "macOS didn't allow it":
        'macOS no lo permitió',
    'macOS error {code}':
        'error de macOS {code}',
    "{app} deletes the ._ files macOS makes for everything it writes to the card, and turns Spotlight off for it. When you're done, use Clean & Eject to delete the rest (.DS_Store, .fseventsd, …) and eject the card. Only .Spotlight-V100 stays, because macOS doesn't let apps delete it; like every name starting with a dot, it's hidden on Linux and Android. macOS makes .fseventsd again each time the card is plugged into a Mac.":
        '{app} borra los archivos ._ que macOS crea para todo lo que escribe en la tarjeta, y desactiva Spotlight en ella. Cuando termines, usa Limpiar y expulsar para borrar el resto (.DS_Store, .fseventsd, …) y expulsar la tarjeta. Solo queda .Spotlight-V100, porque macOS no deja que las apps lo borren; como todo nombre que empieza con un punto, está oculto en Linux y Android. macOS vuelve a crear .fseventsd cada vez que la tarjeta se conecta a una Mac.',
}
