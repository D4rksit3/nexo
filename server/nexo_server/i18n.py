"""Idioma del panel: español (original) o inglés.

El panel se escribe en español. Al responder en inglés:
  - Todo dato variable (nombres, direcciones, notas…) pasa por web.e(), que lo encierra entre
    DATA_OPEN y DATA_CLOSE; esos tramos NUNCA se traducen.
  - El resto del HTML se traduce con EN (frase completa, de la más larga a la más corta, sin cortar
    palabras), así que basta con agregar aquí cada texto nuevo del panel.
  - Los mensajes con datos adentro se arman con _("plantilla {x}", x=...) antes de escaparlos.
La API de la app sigue en español (la app Nexo está en español).
"""
import contextvars
import re

DATA_OPEN, DATA_CLOSE = "", ""
LANGS = ("es", "en")
_lang = contextvars.ContextVar("nexo_lang", default="es")


def set_lang(lang):
    _lang.set(lang if lang in LANGS else "es")


def get_lang():
    return _lang.get()


def pick_lang(query_lang, cookie_lang, accept):
    """?lang= > cookie > Accept-Language (la primera de es/en que aparezca) > inglés."""
    for v in (query_lang, cookie_lang):
        if v in LANGS:
            return v
    for part in (accept or "").split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in LANGS:
            return code
    return "en"


def _(text, **kw):
    """Traduce una plantilla (si hace falta) y la completa con los datos."""
    if get_lang() == "en":
        text = EN.get(text, text)
    return text.format(**kw) if kw else text


def exact(text):
    """Traduce solo si el texto completo está en el catálogo (mensajes de error y títulos)."""
    return EN.get(text, text) if get_lang() == "en" else text


EN = {
    # --- navegación y comunes
    "Resumen": "Overview", "Sesiones": "Sessions", "Usuarios": "Users", "Equipos": "Teams",
    "Auditoría": "Audit", "Mi cuenta": "My account", "Mi acceso": "My access", "Cerrar sesión": "Log out",
    "Guardar": "Save", "Crear": "Create", "Eliminar": "Delete", "Quitar": "Remove", "Editar": "Edit",
    "Copiar": "Copy", "Copiado": "Copied", "Listo": "Done", "Guardado": "Saved", "Importar": "Import",
    "Sí": "Yes", "sí": "yes", "Nombre": "Name", "Grupo": "Group", "Puerto": "Port", "Tipo": "Type",
    "Usuario": "Username", "Contraseña": "Password", "contraseña": "password", "llave": "key",
    "Notas": "Notes", "Icono": "Icon", "Rol": "Role", "Estado": "Status", "Fecha": "Date", "Quién": "Who",
    "Acción": "Action", "Detalle": "Detail", "Inicio": "Started", "Duración": "Duration", "Tráfico": "Traffic",
    "Origen": "Source", "Destino": "Target", "Credencial": "Credential", "Acceso": "Access", "Graba": "Records",
    "Permisos": "Permissions", "terminal": "terminal", "túneles": "tunnels", "Seguridad": "Security",
    "Administrador": "Administrator", "Equipo": "Team", "Miembros": "Members",
    # --- login, 2FA y contraseña
    "· acceso administrado": "· managed access", "Código 2FA": "2FA code",
    "(si ya lo configuraste)": "(if you already set it up)", "Entrar": "Log in", "Ingresar": "Log in",
    "¿Aún no tienes la app?": "Don't have the app yet?", "Descarga Nexo": "Download Nexo",
    "Activa tu 2FA": "Enable 2FA",
    "Es obligatorio. Escanea el código con Google Authenticator, Microsoft Authenticator o similar.":
        "It is mandatory. Scan the code with Google Authenticator, Microsoft Authenticator or similar.",
    "o escribe la clave:": "or type the key:", "Código de 6 dígitos": "6-digit code",
    "Activar y entrar": "Enable and log in",
    "Debes cambiar la contraseña temporal antes de continuar.": "You must change the temporary password before continuing.",
    "Cambiar contraseña": "Change password",
    "Mínimo 10 caracteres, con mayúsculas, minúsculas y números.": "At least 10 characters, with upper case, lower case and numbers.",
    "Contraseña actual": "Current password", "Nueva contraseña": "New password",
    "Repetir nueva contraseña": "Repeat new password",
    "Demasiados intentos. Espera unos minutos.": "Too many attempts. Wait a few minutes.",
    "La configuración de 2FA expiró; vuelve a ingresar": "The 2FA setup expired; log in again",
    "El código no coincide. Revisa la hora del teléfono e inténtalo otra vez.":
        "The code does not match. Check your phone's clock and try again.",
    "La contraseña actual no es correcta": "The current password is not correct",
    "Las contraseñas nuevas no coinciden": "The new passwords do not match",
    "Contraseña actualizada": "Password updated",
    "Usuario o contraseña incorrectos": "Wrong username or password",
    "Cuenta bloqueada. Contacta al administrador.": "Account blocked. Contact the administrator.",
    "Código 2FA incorrecto": "Wrong 2FA code",
    "La contraseña debe tener al menos 10 caracteres": "The password must be at least 10 characters long",
    "Usa mayúsculas, minúsculas y al menos un número": "Use upper case, lower case and at least one number",
    # --- resumen
    "sesiones en vivo": "live sessions", "sesiones en 24 h": "sessions in 24 h", "usuarios": "users",
    "bloqueados": "blocked", "hosts administrados": "managed hosts", "Puerta SSH en": "SSH gateway at",
    "· huella": "· fingerprint", "En vivo": "Live", "Actividad reciente": "Recent activity",
    # --- app y descargas
    "Con la app Nexo (recomendado)": "With the Nexo app (recommended)", "Instala Nexo": "Install Nexo",
    "en tu equipo (enlaces abajo).": "on your computer (links below).",
    "en tu equipo (enlaces arriba).": "on your computer (links above).",
    "Abre Nexo y, en la barra de la izquierda, entra a": "Open Nexo and, in the left bar, go to",
    "Organizaciones": "Organizations", "(el ícono del edificio).": "(the building icon).",
    "Pulsa": "Press", "Conectar a una organización": "Connect to an organization",
    ") y escribe la dirección": ") and enter the address",
    ", tu usuario, tu contraseña y el código 2FA.": ", your username, your password and the 2FA code.",
    "Tus hosts aparecen en la lista: doble clic y entras. Nexo nunca recibe las credenciales de los servidores.":
        "Your hosts show up in the list: double-click to connect. Nexo never receives the server credentials.",
    "o en una terminal:": "or in a terminal:", "También hay paquete": "There is also a",
    "o el": "or the", "instalador .exe": ".exe installer",
    "(Nexo-nativo-Setup) si tu equipo no tiene la Store.": "(Nexo-nativo-Setup) if your computer has no Store.",
    "Descargar Nexo": "Download Nexo", "Para entrar a los servidores de": "To access the servers of",
    "necesitas la app Nexo, gratuita y de código abierto.": "you need the Nexo app, free and open source.",
    "Después de instalarla": "After installing it",
    "¿Aún no activaste tu cuenta? Entra primero al": "Haven't activated your account yet? First log in to the",
    "panel": "panel",
    "con la contraseña temporal: te pedirá cambiarla y activar el 2FA.":
        "with your temporary password: you will be asked to change it and enable 2FA.",
    "Hola": "Hi",
    ". Estos son los hosts a los que puedes entrar. Las credenciales las guarda el servidor: nunca se te entregan.":
        ". These are the hosts you can access. The server keeps the credentials: they are never handed to you.",
    "Host": "Host", "Desde una terminal": "From a terminal", "Aún no tienes hosts asignados.": "You have no hosts assigned yet.",
    # --- invitación
    "La contraseña temporal se muestra": "The temporary password is shown", "solo esta vez": "only this once",
    ": no queda guardada en ningún lado.": ": it is not stored anywhere.",
    "Invitación para enviarle": "Invitation to send", "Ir al usuario": "Go to user", "Volver a usuarios": "Back to users",
    "Usuario {name} creado": "User {name} created",
    "Envíale esta invitación por un canal privado.": "Send them this invitation through a private channel.",
    "Contraseña de {name} restablecida": "Password of {name} reset",
    "Sus sesiones se cerraron. Envíale estos datos por un canal privado.":
        "Their sessions were closed. Send them these details through a private channel.",
    "Hola {name}:\n\n"
    "Ya tienes acceso a los servidores de {org} a través de Nexo.\n\n"
    "1. Instala la app Nexo:\n"
    "   - Ubuntu: {linux_cmd}  (o {linux_store})\n"
    "   - Windows: {windows_store}\n"
    "   - Otras descargas: {releases}\n\n"
    "2. Activa tu cuenta en {url}\n"
    "   Usuario: {username}\n"
    "   Contraseña temporal: {password}\n"
    "   Te pedirá cambiarla y activar el 2FA con Google Authenticator, Microsoft Authenticator o similar.\n\n"
    "3. En Nexo: barra izquierda → Organizaciones (ícono del edificio) → + →\n"
    "   {url}, tu usuario, tu contraseña nueva y el código 2FA.\n\n"
    "Guía completa: {guide}\n":
        "Hi {name},\n\n"
        "You now have access to the servers of {org} through Nexo.\n\n"
        "1. Install the Nexo app:\n"
        "   - Ubuntu: {linux_cmd}  (or {linux_store})\n"
        "   - Windows: {windows_store}\n"
        "   - Other downloads: {releases}\n\n"
        "2. Activate your account at {url}\n"
        "   Username: {username}\n"
        "   Temporary password: {password}\n"
        "   You will be asked to change it and to enable 2FA with Google Authenticator, Microsoft Authenticator or similar.\n\n"
        "3. In Nexo: left bar → Organizations (building icon) → + →\n"
        "   {url}, your username, your new password and the 2FA code.\n\n"
        "Full guide: {guide}\n",
    # --- sesiones y grabaciones
    "Sin sesiones.": "No sessions.",
    "Terminal, comandos, SFTP y túneles que pasaron por Nexo. Las sesiones de terminal quedan grabadas.":
        "Terminal, commands, SFTP and tunnels that went through Nexo. Terminal sessions are recorded.",
    "en vivo": "live", "Ver grabación": "View recording", "Cortar": "Cut", "Grabación": "Recording",
    "Descargar .cast": "Download .cast", "Sesión cortada": "Session cut",
    "La sesión ya no estaba activa": "The session was no longer active",
    # --- usuarios
    "bloqueado": "blocked", "activo": "active", "sin 2FA": "no 2FA", "conectado": "connected",
    "Desbloquear": "Unblock", "Bloquear": "Block",
    "Bloquear corta al instante sus sesiones y anula sus tokens. No hace falta cambiar ninguna llave en los servidores.":
        "Blocking cuts their sessions at once and revokes their tokens. No keys need to be changed on the servers.",
    "Último ingreso": "Last login", "Nuevo usuario": "New user", "Nombre completo": "Full name",
    "Se genera una contraseña temporal; al primer ingreso tendrá que cambiarla y activar 2FA.":
        "A temporary password is generated; on first login they will have to change it and enable 2FA.",
    "Crear usuario": "Create user",
    "Usuario inválido: de 2 a 40 letras, números, punto, guion o guion bajo":
        "Invalid username: 2 to 40 letters, numbers, dot, hyphen or underscore",
    "Ese usuario ya existe": "That user already exists",
    "No puedes bloquearte a ti mismo": "You cannot block yourself",
    "{name} desbloqueado": "{name} unblocked", "{name} bloqueado. Sesiones cortadas: {n}": "{name} blocked. Sessions cut: {n}",
    "{name} eliminado": "{name} deleted",
    "No puedes quitarte el rol de administrador": "You cannot remove your own administrator role",
    "No puedes eliminarte a ti mismo": "You cannot delete yourself",
    "2FA reiniciado: lo configurará otra vez en su próximo ingreso": "2FA reset: they will set it up again on their next login",
    "Puede entrar a:": "Can access:", "ninguno": "none", "No hay equipos.": "There are no teams.",
    "Seguridad de la cuenta": "Account security", "Restablecer contraseña": "Reset password",
    "¿Generar contraseña temporal?": "Generate a temporary password?", "Reiniciar 2FA": "Reset 2FA",
    "¿Reiniciar el 2FA de este usuario?": "Reset this user 2FA?", "Eliminar usuario": "Delete user",
    "¿Eliminar definitivamente?": "Delete permanently?",
    # --- equipos
    "Agrupa personas (Soporte, Desarrollo, Proveedor X) y dale acceso a hosts por equipo. Los miembros se asignan al editar cada usuario.":
        "Group people (Support, Development, Vendor X) and grant host access per team. Members are assigned when editing each user.",
    "Nuevo equipo": "New team", "¿Eliminar equipo?": "Delete team?",
    "Ya existe un equipo con ese nombre": "A team with that name already exists",
    # --- hosts
    "Servidores a los que Nexo da acceso. Las credenciales se guardan cifradas (AES-256-GCM) y nunca se muestran ni se entregan a los usuarios.":
        "Servers Nexo gives access to. Credentials are stored encrypted (AES-256-GCM) and are never shown or handed to users.",
    "+ Nuevo host": "+ New host", "Importar de MobaXterm, mRemoteNG, PuTTY…": "Import from MobaXterm, mRemoteNG, PuTTY…",
    "regla(s)": "rule(s)", "Editar y permisos": "Edit and permissions", "sin credencial": "no credential",
    "falta el usuario": "username missing", "Nuevo host": "New host",
    "Después de guardarlo, asigna quién puede entrar.": "After saving it, choose who can access it.",
    "Producción, Linux…": "Production, Linux…", "Dirección (IP o DNS)": "Address (IP or DNS)",
    "Usuario en el servidor": "Username on the server", "Autenticación": "Authentication",
    "Llave privada": "Private key", "Llave privada o contraseña": "Private key or password",
    "(déjalo vacío para conservar la actual)": "(leave empty to keep the current one)",
    "-----BEGIN OPENSSH PRIVATE KEY-----  …  o la contraseña": "-----BEGIN OPENSSH PRIVATE KEY-----  …  or the password",
    "Grabar sesiones": "Record sessions", "Host guardado": "Host saved",
    "Faltan datos obligatorios": "Required fields are missing", "Puerto inválido": "Invalid port",
    "Ya existe un host con ese nombre": "A host with that name already exists",
    "La llave privada no es válida (¿tiene frase? quítasela antes de cargarla)":
        "The private key is not valid (does it have a passphrase? remove it before uploading)",
    "Huella del servidor:": "Server fingerprint:", "aún no conectado": "not connected yet",
    "Quién puede entrar": "Who can access", "Persona o equipo": "Person or team", "Nadie todavía.": "Nobody yet.",
    "Dar acceso a": "Grant access to", "Túneles (-L / -D)": "Tunnels (-L / -D)", "Dar acceso": "Grant access",
    "Datos del host": "Host details", "Zona peligrosa": "Danger zone", "Olvidar huella": "Forget fingerprint",
    "¿Aceptar una huella nueva? Hazlo solo si reinstalaste el servidor.":
        "Accept a new fingerprint? Only do it if you reinstalled the server.",
    "Eliminar host": "Delete host", "¿Eliminar host y sus permisos?": "Delete the host and its permissions?",
    "Acceso actualizado": "Access updated", "Acceso retirado": "Access removed",
    "Huella olvidada: se aceptará la próxima": "Fingerprint forgotten: the next one will be accepted",
    "Elige una persona o un equipo": "Choose a person or a team",
    # --- importar
    "Importar hosts": "Import hosts",
    "Trae las conexiones SSH que tu equipo ya tiene en otra app. Quedan en un grupo con el nombre de esa app. Las de RDP, VNC y otros tipos se informan pero no se importan, porque la puerta solo maneja SSH. Las repetidas (misma dirección, puerto y usuario) se saltan.":
        "Bring in the SSH connections your team already has in another app. They go into a group named after that app. RDP, VNC and other types are listed but not imported, because the gateway only handles SSH. Duplicates (same address, port and username) are skipped.",
    "Archivo exportado": "Exported file", "Programa de origen": "Source program",
    "Detectar por el archivo": "Detect from the file", "PuTTY (.reg exportado del registro)": "PuTTY (.reg exported from the registry)",
    "Contraseña maestra de mRemoteNG": "mRemoteNG master password",
    "(solo si la pusiste; con la de fábrica no hace falta)": "(only if you set one; not needed with the default)",
    "Credencial común": "Shared credential", "(opcional)": "(optional)",
    "MobaXterm y PuTTY no exportan contraseñas ni llaves. Si estos servidores usan la misma llave (o contraseña), cárgala aquí y se aplica a los que no traigan la suya. Las que vienen en mRemoteNG se respetan.":
        "MobaXterm and PuTTY do not export passwords or keys. If these servers use the same key (or password), upload it here and it is applied to those without their own. The ones that come with mRemoteNG are kept.",
    "Usuario por defecto": "Default username", "si el origen no lo trae": "if the source has none",
    "Dar acceso (terminal y SFTP) al equipo": "Grant access (terminal and SFTP) to the team",
    "— ninguno —": "— none —",
    "Elige el archivo exportado de la otra app": "Choose the file exported from the other app",
    "No reconozco ese archivo. Elige el programa de origen en la lista.":
        "That file was not recognized. Choose the source program in the list.",
    "La contraseña maestra de mRemoteNG no es correcta": "The mRemoteNG master password is not correct",
    "Ese archivo de mRemoteNG está protegido: vuelve a subirlo con su contraseña maestra":
        "That mRemoteNG file is protected: upload it again with its master password",
    "No se pudo leer el archivo. ¿Es el que exporta esa app?": "The file could not be read. Is it the one that app exports?",
    "La llave privada común no es válida (¿tiene frase? quítasela antes)":
        "The shared private key is not valid (does it have a passphrase? remove it first)",
    "Importación": "Import", "Importación de": "Import from", "host(s) nuevos en el grupo": "new host(s) in the group",
    ", con acceso para el equipo elegido": ", with access for the chosen team",
    "Creados": "Created", "Sin credencial: cárgala en cada host antes de dar acceso": "No credential: add it to each host before granting access",
    "Ya existían (no se tocaron)": "Already existed (left untouched)",
    "No importados: la puerta de Nexo Server solo maneja SSH": "Not imported: the Nexo Server gateway only handles SSH",
    "Avisos del lector": "Reader warnings", "Ir a hosts": "Go to hosts",
    "{name} (falta el usuario)": "{name} (username missing)", "{a} → ya está como {b}": "{a} → already exists as {b}",
    "{n} de tipo {kind}: {names}": "{n} of type {kind}: {names}",
    # --- auditoría
    "Sin eventos.": "No events.", "Últimos 500 eventos (ingresos, accesos, cambios de administración).":
        "Last 500 events (logins, access, administration changes).",
    "Usuario normal": "Regular user", "Solo administradores": "Administrators only",
}

_rx = None


def _regex():
    global _rx
    if _rx is None:
        keys = sorted((k for k in EN if "{" not in k and "\n" not in k and EN[k] != k), key=len, reverse=True)
        _rx = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(k) for k in keys) + r")(?!\w)")
    return _rx


_data = re.compile(DATA_OPEN + "(.*?)" + DATA_CLOSE, re.S)


def render(page):
    """Página final: en inglés traduce el texto fijo; siempre quita las marcas de los datos."""
    if get_lang() != "en":
        return page.replace(DATA_OPEN, "").replace(DATA_CLOSE, "")
    rx, out, pos = _regex(), [], 0
    for m in _data.finditer(page):
        out.append(rx.sub(lambda x: EN[x.group(0)], page[pos:m.start()]))
        out.append(m.group(1))
        pos = m.end()
    out.append(rx.sub(lambda x: EN[x.group(0)], page[pos:]))
    return "".join(out)
