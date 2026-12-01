"""Panel language: English (the source) or Spanish.

The panel is written in English. When answering in Spanish:
  - Every variable value (names, addresses, notes...) goes through web.e(), which wraps it between
    DATA_OPEN and DATA_CLOSE; those spans are NEVER translated.
  - The rest of the page is translated with ES (whole phrases, longest first, never inside a word).
    Only text is touched: tags and attributes are left alone, except the user-visible attributes
    in VISIBLE_ATTRS. So adding each new panel text here is enough.
  - Messages with data inside are built with _("template {x}", x=...) before being escaped.
The app API answers in Spanish unless the request asks for English (the Nexo app is in Spanish).
"""
import contextvars
import re

DATA_OPEN, DATA_CLOSE = "\ue000", "\ue001"  # private-use characters, never in real text
LANGS = ("en", "es")
VISIBLE_ATTRS = ("placeholder", "title", "onclick", "aria-label")
_lang = contextvars.ContextVar("nexo_lang", default="en")


def set_lang(lang):
    _lang.set(lang if lang in LANGS else "en")


def get_lang():
    return _lang.get()


def pick_lang(query_lang, cookie_lang, accept, default="en"):
    """?lang= > cookie > Accept-Language (the first of en/es it lists) > default."""
    for v in (query_lang, cookie_lang):
        if v in LANGS:
            return v
    for part in (accept or "").split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in LANGS:
            return code
    return default


def _(text, **kw):
    """Translate a template (when needed) and fill it with the data."""
    if get_lang() == "es":
        text = ES.get(text, text)
    return text.format(**kw) if kw else text


def exact(text):
    """Translate only if the whole text is in the catalog (error messages and titles)."""
    return ES.get(text, text) if get_lang() == "es" else text


INVITATION = ("Hi {name},\n\n"
              "You now have access to the servers of {org} through Nexo.\n\n"
              "1. Install the Nexo app:\n"
              "   - Ubuntu: {linux_cmd}  (or {linux_store})\n"
              "   - Windows: {windows_store}\n"
              "   - Other downloads: {releases}\n\n"
              "2. Activate your account at {url}\n"
              "   Username: {username}\n"
              "   Temporary password: {password}\n"
              "   You will be asked to change it and to enable 2FA with Google Authenticator, Microsoft Authenticator"
              " or similar.\n\n"
              "3. In Nexo: left bar → Organizations (building icon) → + →\n"
              "   {url}, your username, your new password and the 2FA code.\n\n"
              "Full guide: {guide}\n")

INVITATION_ES = ("Hola {name}:\n\n"
                 "Ya tienes acceso a los servidores de {org} a través de Nexo.\n\n"
                 "1. Instala la app Nexo:\n"
                 "   - Ubuntu: {linux_cmd}  (o {linux_store})\n"
                 "   - Windows: {windows_store}\n"
                 "   - Otras descargas: {releases}\n\n"
                 "2. Activa tu cuenta en {url}\n"
                 "   Usuario: {username}\n"
                 "   Contraseña temporal: {password}\n"
                 "   Te pedirá cambiarla y activar el 2FA con Google Authenticator, Microsoft Authenticator"
                 " o similar.\n\n"
                 "3. En Nexo: barra izquierda → Organizaciones (ícono del edificio) → + →\n"
                 "   {url}, tu usuario, tu contraseña nueva y el código 2FA.\n\n"
                 "Guía completa: {guide}\n")

# The import reader (nexo/importers.py) is shared with the desktop app, which is in Spanish, so its
# messages arrive in Spanish: importer_en() turns them into the panel's English source text.
IMPORTER_EN = {
    "No se encontraron sesiones de MobaXterm en ese archivo (usa .mxtsessions o MobaXterm.ini)":
        "No MobaXterm sessions were found in that file (use .mxtsessions or MobaXterm.ini)",
    "Ese archivo no es un confCons.xml de mRemoteNG": "That file is not an mRemoteNG confCons.xml",
    "El archivo de mRemoteNG está protegido con una contraseña": "The mRemoteNG file is protected with a password",
    "No se pudo descifrar el archivo de mRemoteNG": "The mRemoteNG file could not be decrypted",
    "No se encontraron sesiones de PuTTY en ese archivo .reg": "No PuTTY sessions were found in that .reg file",
    "No se encontraron conexiones de Remmina (archivos .remmina)": "No Remmina connections were found (.remmina files)",
    "No se encontró ninguna dirección de servidor en los archivos .rdp": "No server address was found in the .rdp files",
}
_warn_es = re.compile(r"^(\d+) de tipo (.+?) \(Nexo no lo maneja\): ")


def importer_en(msg):
    """English text of a message from the import reader (unknown ones are returned unchanged)."""
    msg = IMPORTER_EN.get(msg, msg)
    return _warn_es.sub(lambda m: f"{m.group(1)} of type {m.group(2)} (not supported by Nexo): ", msg)


def importer_text(msg):
    """A reader warning in the panel language."""
    return msg if get_lang() == "es" else importer_en(msg)


ES = {
    # --- navigation and common
    'Overview': 'Resumen',
    'Sessions': 'Sesiones',
    'Users': 'Usuarios',
    'Teams': 'Equipos',
    'Audit': 'Auditoría',
    'My account': 'Mi cuenta',
    'My access': 'Mi acceso',
    'Log out': 'Cerrar sesión',
    'Save': 'Guardar',
    'Create': 'Crear',
    'Delete': 'Eliminar',
    'Remove': 'Quitar',
    'Edit': 'Editar',
    'Copy': 'Copiar',
    'Copied': 'Copiado',
    'Done': 'Listo',
    'Saved': 'Guardado',
    'Import': 'Importar',
    'Yes': 'Sí',
    'yes': 'sí',
    'Name': 'Nombre',
    'Group': 'Grupo',
    'Port': 'Puerto',
    'Type': 'Tipo',
    'Username': 'Usuario',
    'Password': 'Contraseña',
    'password': 'contraseña',
    'key': 'llave',
    'Notes': 'Notas',
    'Icon': 'Icono',
    'Role': 'Rol',
    'Status': 'Estado',
    'Date': 'Fecha',
    'Who': 'Quién',
    'Action': 'Acción',
    'Detail': 'Detalle',
    'Started': 'Inicio',
    'Duration': 'Duración',
    'Traffic': 'Tráfico',
    'Source': 'Origen',
    'Target': 'Destino',
    'Credential': 'Credencial',
    'Access': 'Acceso',
    'Records': 'Graba',
    'Permissions': 'Permisos',
    'tunnels': 'túneles',
    'Security': 'Seguridad',
    'Administrator': 'Administrador',
    'Team': 'Equipo',
    'Members': 'Miembros',
    # --- login, 2FA and password
    '· managed access': '· acceso administrado',
    '2FA code': 'Código 2FA',
    '(if you already set it up)': '(si ya lo configuraste)',
    'Log in': 'Entrar',
    'Sign in': 'Ingresar',
    "Don't have the app yet?": '¿Aún no tienes la app?',
    'Download Nexo': 'Descarga Nexo',
    'Enable 2FA': 'Activa tu 2FA',
    'It is mandatory. Scan the code with Google Authenticator, Microsoft Authenticator or similar.':
        'Es obligatorio. Escanea el código con Google Authenticator, Microsoft Authenticator o similar.',
    'or type the key:': 'o escribe la clave:',
    '6-digit code': 'Código de 6 dígitos',
    'Enable and log in': 'Activar y entrar',
    'You must change the temporary password before continuing.':
        'Debes cambiar la contraseña temporal antes de continuar.',
    'Change password': 'Cambiar contraseña',
    'At least 10 characters, with upper case, lower case and numbers.':
        'Mínimo 10 caracteres, con mayúsculas, minúsculas y números.',
    'Current password': 'Contraseña actual',
    'New password': 'Nueva contraseña',
    'Repeat new password': 'Repetir nueva contraseña',
    'Too many attempts. Wait a few minutes.': 'Demasiados intentos. Espera unos minutos.',
    'The 2FA setup expired; log in again': 'La configuración de 2FA expiró; vuelve a ingresar',
    "The code does not match. Check your phone's clock and try again.":
        'El código no coincide. Revisa la hora del teléfono e inténtalo otra vez.',
    'The current password is not correct': 'La contraseña actual no es correcta',
    'The new passwords do not match': 'Las contraseñas nuevas no coinciden',
    'Password updated': 'Contraseña actualizada',
    'Wrong username or password': 'Usuario o contraseña incorrectos',
    'Account blocked. Contact the administrator.': 'Cuenta bloqueada. Contacta al administrador.',
    'Wrong 2FA code': 'Código 2FA incorrecto',
    'The password must be at least 10 characters long': 'La contraseña debe tener al menos 10 caracteres',
    'Use upper case, lower case and at least one number': 'Usa mayúsculas, minúsculas y al menos un número',
    # --- overview
    'live sessions': 'sesiones en vivo',
    'sessions in 24 h': 'sesiones en 24 h',
    'users': 'usuarios',
    'managed hosts': 'hosts administrados',
    'SSH gateway at': 'Puerta SSH en',
    '· fingerprint': '· huella',
    'Live': 'En vivo',
    'Recent activity': 'Actividad reciente',
    # --- app and downloads
    'With the Nexo app (recommended)': 'Con la app Nexo (recomendado)',
    'Install Nexo': 'Instala Nexo',
    'on your computer (links below).': 'en tu equipo (enlaces abajo).',
    'on your computer (links above).': 'en tu equipo (enlaces arriba).',
    'Open Nexo and, in the left bar, go to': 'Abre Nexo y, en la barra de la izquierda, entra a',
    'Organizations': 'Organizaciones',
    '(the building icon).': '(el ícono del edificio).',
    'Press': 'Pulsa',
    'Connect to an organization': 'Conectar a una organización',
    ') and enter the address': ') y escribe la dirección',
    ', your username, your password and the 2FA code.': ', tu usuario, tu contraseña y el código 2FA.',
    'Your hosts show up in the list: double-click to connect. Nexo never receives the server credentials.':
        'Tus hosts aparecen en la lista: doble clic y entras. Nexo nunca recibe las credenciales de los servidores.',
    'or in a terminal:': 'o en una terminal:',
    'There is also a': 'También hay paquete',
    'or the': 'o el',
    '.exe installer': 'instalador .exe',
    '(Nexo-nativo-Setup) if your computer has no Store.': '(Nexo-nativo-Setup) si tu equipo no tiene la Store.',
    'To access the servers of': 'Para entrar a los servidores de',
    'you need the Nexo app, free and open source.': 'necesitas la app Nexo, gratuita y de código abierto.',
    'After installing it': 'Después de instalarla',
    "Haven't activated your account yet? First log in to the": '¿Aún no activaste tu cuenta? Entra primero al',
    'with your temporary password: you will be asked to change it and enable 2FA.':
        'con la contraseña temporal: te pedirá cambiarla y activar el 2FA.',
    'Hi': 'Hola',
    '. These are the hosts you can access. The server keeps the credentials: they are never handed to you.':
        '. Estos son los hosts a los que puedes entrar. Las credenciales las guarda el servidor: nunca se te entregan.',
    'From a terminal': 'Desde una terminal',
    'You have no hosts assigned yet.': 'Aún no tienes hosts asignados.',
    # --- invitation
    'The temporary password is shown': 'La contraseña temporal se muestra',
    'only this once': 'solo esta vez',
    ': it is not stored anywhere.': ': no queda guardada en ningún lado.',
    'Invitation to send': 'Invitación para enviarle',
    'Go to user': 'Ir al usuario',
    'Back to users': 'Volver a usuarios',
    'User {name} created': 'Usuario {name} creado',
    'Send them this invitation through a private channel.': 'Envíale esta invitación por un canal privado.',
    'Password of {name} reset': 'Contraseña de {name} restablecida',
    'Their sessions were closed. Send them these details through a private channel.':
        'Sus sesiones se cerraron. Envíale estos datos por un canal privado.',
    # --- sessions and recordings
    'No sessions.': 'Sin sesiones.',
    'Terminal, commands, SFTP and tunnels that went through Nexo. Terminal sessions are recorded.':
        'Terminal, comandos, SFTP y túneles que pasaron por Nexo. Las sesiones de terminal quedan grabadas.',
    'live': 'en vivo',
    'View recording': 'Ver grabación',
    'Cut': 'Cortar',
    'Recording': 'Grabación',
    'Download .cast': 'Descargar .cast',
    'Session cut': 'Sesión cortada',
    'The session was no longer active': 'La sesión ya no estaba activa',
    'blocked': 'bloqueado',
    # --- users
    'active': 'activo',
    'no 2FA': 'sin 2FA',
    'connected': 'conectado',
    'Unblock': 'Desbloquear',
    'Block': 'Bloquear',
    'Blocking cuts their sessions at once and revokes their tokens. No keys need to be changed on the servers.':
        'Bloquear corta al instante sus sesiones y anula sus tokens. No hace falta cambiar ninguna llave en los servidores.',
    'Last login': 'Último ingreso',
    'New user': 'Nuevo usuario',
    'Full name': 'Nombre completo',
    'A temporary password is generated; on first login they will have to change it and enable 2FA.':
        'Se genera una contraseña temporal; al primer ingreso tendrá que cambiarla y activar 2FA.',
    'Create user': 'Crear usuario',
    'Invalid username: 2 to 40 letters, numbers, dot, hyphen or underscore':
        'Usuario inválido: de 2 a 40 letras, números, punto, guion o guion bajo',
    'That user already exists': 'Ese usuario ya existe',
    'You cannot block yourself': 'No puedes bloquearte a ti mismo',
    '{name} unblocked': '{name} desbloqueado',
    '{name} blocked. Sessions cut: {n}': '{name} bloqueado. Sesiones cortadas: {n}',
    '{name} deleted': '{name} eliminado',
    'You cannot remove your own administrator role': 'No puedes quitarte el rol de administrador',
    'You cannot delete yourself': 'No puedes eliminarte a ti mismo',
    '2FA reset: they will set it up again on their next login':
        '2FA reiniciado: lo configurará otra vez en su próximo ingreso',
    'Can access:': 'Puede entrar a:',
    'none': 'ninguno',
    'There are no teams.': 'No hay equipos.',
    'Account security': 'Seguridad de la cuenta',
    'Reset password': 'Restablecer contraseña',
    'Generate a temporary password?': '¿Generar contraseña temporal?',
    'Reset 2FA': 'Reiniciar 2FA',
    'Reset this user 2FA?': '¿Reiniciar el 2FA de este usuario?',
    'Delete user': 'Eliminar usuario',
    'Delete permanently?': '¿Eliminar definitivamente?',
    # --- teams
    'Group people (Support, Development, Vendor X) and grant host access per team. Members are assigned when editing each user.':
        'Agrupa personas (Soporte, Desarrollo, Proveedor X) y dale acceso a hosts por equipo. Los miembros se asignan al editar cada usuario.',
    'New team': 'Nuevo equipo',
    'Delete team?': '¿Eliminar equipo?',
    'A team with that name already exists': 'Ya existe un equipo con ese nombre',
    # --- hosts
    'Servers Nexo gives access to. Credentials are stored encrypted (AES-256-GCM) and are never shown or handed to users.':
        'Servidores a los que Nexo da acceso. Las credenciales se guardan cifradas (AES-256-GCM) y nunca se muestran ni se entregan a los usuarios.',
    '+ New host': '+ Nuevo host',
    'Import from MobaXterm, mRemoteNG, PuTTY…': 'Importar de MobaXterm, mRemoteNG, PuTTY…',
    'rule(s)': 'regla(s)',
    'Edit and permissions': 'Editar y permisos',
    'no credential': 'sin credencial',
    'username missing': 'falta el usuario',
    'New host': 'Nuevo host',
    'After saving it, choose who can access it.': 'Después de guardarlo, asigna quién puede entrar.',
    'Production, Linux…': 'Producción, Linux…',
    'Address (IP or DNS)': 'Dirección (IP o DNS)',
    'Username on the server': 'Usuario en el servidor',
    'Authentication': 'Autenticación',
    'Private key': 'Llave privada',
    'Private key or password': 'Llave privada o contraseña',
    '(leave empty to keep the current one)': '(déjalo vacío para conservar la actual)',
    '-----BEGIN OPENSSH PRIVATE KEY-----  …  or the password':
        '-----BEGIN OPENSSH PRIVATE KEY-----  …  o la contraseña',
    'Record sessions': 'Grabar sesiones',
    'Host saved': 'Host guardado',
    'Required fields are missing': 'Faltan datos obligatorios',
    'Invalid port': 'Puerto inválido',
    'A host with that name already exists': 'Ya existe un host con ese nombre',
    'The private key is not valid (does it have a passphrase? remove it before uploading)':
        'La llave privada no es válida (¿tiene frase? quítasela antes de cargarla)',
    'Server fingerprint:': 'Huella del servidor:',
    'not connected yet': 'aún no conectado',
    'Who can access': 'Quién puede entrar',
    'Person or team': 'Persona o equipo',
    'Nobody yet.': 'Nadie todavía.',
    'Grant access to': 'Dar acceso a',
    'Tunnels (-L / -D)': 'Túneles (-L / -D)',
    'Grant access': 'Dar acceso',
    'Host details': 'Datos del host',
    'Danger zone': 'Zona peligrosa',
    'Forget fingerprint': 'Olvidar huella',
    'Accept a new fingerprint? Only do it if you reinstalled the server.':
        '¿Aceptar una huella nueva? Hazlo solo si reinstalaste el servidor.',
    'Delete host': 'Eliminar host',
    'Delete the host and its permissions?': '¿Eliminar host y sus permisos?',
    'Access updated': 'Acceso actualizado',
    'Access removed': 'Acceso retirado',
    'Fingerprint forgotten: the next one will be accepted': 'Huella olvidada: se aceptará la próxima',
    'Choose a person or a team': 'Elige una persona o un equipo',
    # --- import
    'Import hosts': 'Importar hosts',
    'Bring in the SSH connections your team already has in another app. They go into a group named after that app. RDP, VNC and other types are listed but not imported, because the gateway only handles SSH. Duplicates (same address, port and username) are skipped.':
        'Trae las conexiones SSH que tu equipo ya tiene en otra app. Quedan en un grupo con el nombre de esa app. Las de RDP, VNC y otros tipos se informan pero no se importan, porque la puerta solo maneja SSH. Las repetidas (misma dirección, puerto y usuario) se saltan.',
    'Exported file': 'Archivo exportado',
    'Source program': 'Programa de origen',
    'Detect from the file': 'Detectar por el archivo',
    'PuTTY (.reg exported from the registry)': 'PuTTY (.reg exportado del registro)',
    'mRemoteNG master password': 'Contraseña maestra de mRemoteNG',
    '(only if you set one; not needed with the default)': '(solo si la pusiste; con la de fábrica no hace falta)',
    'Shared credential': 'Credencial común',
    '(optional)': '(opcional)',
    'MobaXterm and PuTTY do not export passwords or keys. If these servers use the same key (or password), upload it here and it is applied to those without their own. The ones that come with mRemoteNG are kept.':
        'MobaXterm y PuTTY no exportan contraseñas ni llaves. Si estos servidores usan la misma llave (o contraseña), cárgala aquí y se aplica a los que no traigan la suya. Las que vienen en mRemoteNG se respetan.',
    'Default username': 'Usuario por defecto',
    'if the source has none': 'si el origen no lo trae',
    'Grant access (terminal and SFTP) to the team': 'Dar acceso (terminal y SFTP) al equipo',
    '— none —': '— ninguno —',
    'Choose the file exported from the other app': 'Elige el archivo exportado de la otra app',
    'That file was not recognized. Choose the source program in the list.':
        'No reconozco ese archivo. Elige el programa de origen en la lista.',
    'The mRemoteNG master password is not correct': 'La contraseña maestra de mRemoteNG no es correcta',
    'That mRemoteNG file is protected: upload it again with its master password':
        'Ese archivo de mRemoteNG está protegido: vuelve a subirlo con su contraseña maestra',
    'The file could not be read. Is it the one that app exports?':
        'No se pudo leer el archivo. ¿Es el que exporta esa app?',
    'The shared private key is not valid (does it have a passphrase? remove it first)':
        'La llave privada común no es válida (¿tiene frase? quítasela antes)',
    'Import results': 'Importación',
    'Import from': 'Importación de',
    'new host(s) in the group': 'host(s) nuevos en el grupo',
    ', with access for the chosen team': ', con acceso para el equipo elegido',
    'Created': 'Creados',
    'No credential: add it to each host before granting access':
        'Sin credencial: cárgala en cada host antes de dar acceso',
    'Already existed (left untouched)': 'Ya existían (no se tocaron)',
    'Not imported: the Nexo Server gateway only handles SSH':
        'No importados: la puerta de Nexo Server solo maneja SSH',
    'Reader warnings': 'Avisos del lector',
    'Go to hosts': 'Ir a hosts',
    '{name} (username missing)': '{name} (falta el usuario)',
    '{a} → already exists as {b}': '{a} → ya está como {b}',
    '{n} of type {kind}: {names}': '{n} de tipo {kind}: {names}',
    # --- audit
    'No events.': 'Sin eventos.',
    'Last 500 events (logins, access, administration changes).':
        'Últimos 500 eventos (ingresos, accesos, cambios de administración).',
    'Regular user': 'Usuario normal',
    'Administrators only': 'Solo administradores',
    # --- home card, API and gateway checks
    "users ({n} blocked)": "usuarios ({n} bloqueados)",
    "Invalid CSRF token": "CSRF inválido",
    "Invalid JSON": "JSON inválido",
    "Session expired or revoked": "Sesión expirada o revocada",
    "Your Nexo version is too old for this server (minimum {v}). Update it from {url}":
        "Tu versión de Nexo es muy antigua para este servidor (mínimo {v}). Actualízala desde {url}",
    "First enable your 2FA by signing in at {url}": "Primero activa tu 2FA entrando a {url}",
    "You must change your temporary password at {url}": "Debes cambiar tu contraseña temporal en {url}",
    # --- messages of the import reader (nexo/importers.py, shared with the Spanish desktop app)
    **{en: es for es, en in IMPORTER_EN.items()},
    INVITATION: INVITATION_ES,
}

_rx = None


def _regex():
    global _rx
    if _rx is None:
        keys = sorted((k for k in ES if "{" not in k and "\n" not in k), key=len, reverse=True)
        _rx = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(k) for k in keys) + r")(?!\w)")
    return _rx


def _sub(text):
    return _regex().sub(lambda m: ES[m.group(0)], text)


# tags (translated only in VISIBLE_ATTRS) and <style> blocks (never translated)
_markup = re.compile(r"<style\b.*?</style>|<[^>]*>", re.S | re.I)
_attr = re.compile(r"""\b(""" + "|".join(VISIBLE_ATTRS) + r""")=("[^"]*"|'[^']*')""")


def _tag(tag):
    if tag[:6].lower() == "<style":
        return tag
    return _attr.sub(lambda m: f"{m.group(1)}={_sub(m.group(2))}", tag)


def _text(chunk):
    out, pos = [], 0
    for m in _markup.finditer(chunk):
        out.append(_sub(chunk[pos:m.start()]))
        out.append(_tag(m.group(0)))
        pos = m.end()
    out.append(_sub(chunk[pos:]))
    return "".join(out)


_data = re.compile(DATA_OPEN + "(.*?)" + DATA_CLOSE, re.S)


def render(page):
    """Final page: in Spanish, translate the fixed text; always drop the data marks."""
    if get_lang() != "es":
        return page.replace(DATA_OPEN, "").replace(DATA_CLOSE, "")
    out, pos = [], 0
    for m in _data.finditer(page):
        out.append(_text(page[pos:m.start()]))
        out.append(m.group(1))
        pos = m.end()
    out.append(_text(page[pos:]))
    return "".join(out)
