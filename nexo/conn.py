"""Armado de conexiones: ssh (terminal y túneles), SFTP con paramiko y RDP."""
import ipaddress
import os
import re
import shlex
import shutil
import socket
import subprocess
import threading
import time

from . import keys as K

SSH = shutil.which("ssh") or "/usr/bin/ssh"
SSHPASS = shutil.which("sshpass")
# Carpeta personal real (en un snap, $HOME apunta a ~/snap/nexo/<rev>).
REAL_HOME = os.environ.get("SNAP_REAL_HOME") or os.path.expanduser("~")
# Dentro de un snap (confinamiento estricto) ssh no puede escribir el ~/.ssh real.
SNAP_KNOWN_HOSTS = (os.path.join(os.environ["SNAP_USER_COMMON"], "known_hosts")
                    if os.environ.get("SNAP_USER_COMMON") else None)


class ConnError(Exception):
    pass


DEFAULT_PORTS = {"ssh": 22, "rdp": 3389, "postgres": 5432, "mysql": 3306, "mssql": 1433, "mongodb": 27017, "redis": 6379}


def label(host):
    user = f"{host['user']}@" if host.get("user") else ""
    default = DEFAULT_PORTS.get(host["protocol"], 22)
    port = host.get("port") or default
    return f"{user}{host['host']}" + (f":{port}" if int(port) != default else "")


class Builder:
    """Arma la línea de ssh para un host guardado en la bóveda."""

    def __init__(self, vault, agent):
        self.vault = vault
        self.agent = agent

    def org_token(self, host):
        org = self.vault.org(host.get("org")) if host.get("org") else None
        if not org or not org.get("token"):
            raise ConnError("Tu sesión en la organización expiró. Vuelve a ingresar (menú del grupo de la organización).")
        import time as _t
        if org.get("expires") and org["expires"] < _t.time():
            raise ConnError(f"Tu sesión en «{org['name']}» expiró. Vuelve a ingresar.")
        return org["token"]

    def _auth_opts(self, host, batch=False):
        opts = []
        if host.get("auth") == "org":
            return ["-o", "PubkeyAuthentication=no", "-o", "PreferredAuthentications=password",
                    "-o", "NumberOfPasswordPrompts=1"]
        if host.get("auth") == "key":
            key = self.vault.key(host.get("key")) if host.get("key") else None
            if not key:
                raise ConnError(f"El host «{host['name']}» no tiene una llave asignada")
            pub = self.agent.ensure(key)
            opts += ["-o", "IdentitiesOnly=yes", "-i", pub]
        else:
            opts += [
                "-o", "PubkeyAuthentication=no",
                "-o", "PreferredAuthentications=password,keyboard-interactive",
            ]
        if batch:
            opts += ["-o", "BatchMode=yes"]
        return opts

    def _common(self):
        opts = [
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", "LogLevel=ERROR",
            "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=3",
            "-o", "ConnectTimeout=15",
        ]
        if SNAP_KNOWN_HOSTS:
            # En el snap, ssh no puede escribir el ~/.ssh real: known_hosts propio.
            opts += ["-o", f"UserKnownHostsFile={SNAP_KNOWN_HOSTS}"]
        return opts

    def _jump_opts(self, host, env, seen=None, depth=1):
        """ProxyCommand para llegar a `host` a través de su salto (y los saltos del salto).

        Si el salto usa contraseña, va en su propia variable de entorno (NEXO_JP1, NEXO_JP2…)
        y la lee sshpass: no se mezcla con la del destino, no toca el disco ni sale en `ps`.
        """
        jid = host.get("jump")
        if not jid:
            return []
        seen = (seen or set()) | {host["id"]}
        jump = self.vault.host(jid)
        if not jump:
            raise ConnError("El host de salto ya no existe")
        if jump["id"] in seen:
            raise ConnError("Hay un ciclo en los saltos")
        if jump.get("protocol", "ssh") != "ssh":
            raise ConnError(f"El salto «{jump['name']}» tiene que ser un host SSH")
        by_password = jump.get("auth") == "password"
        inner = [SSH] + self._common() + self._auth_opts(jump, batch=not by_password)
        # el ssh de afuera expande %h/%p en TODO su ProxyCommand: los del salto anidado van
        # escapados (%%) para que los expanda el ssh que les corresponde
        inner += [x.replace("%", "%%") for x in self._jump_opts(jump, env, seen, depth + 1)]
        inner += ["-W", "%h:%p", "-p", str(jump.get("port") or 22)]
        inner += [f"{jump['user']}@{jump['host']}" if jump.get("user") else jump["host"]]
        if by_password and jump.get("password"):
            if not SSHPASS:
                raise ConnError("Para un salto con contraseña instala sshpass: " + install_hint("sshpass"))
            var = f"NEXO_JP{depth}"
            env[var] = jump["password"]
            if sshpass_named_env():
                inner = [SSHPASS, f"-e{var}", "-P", "assword"] + inner
            else:
                # sshpass < 1.10 (Fedora trae 1.09) solo lee $SSHPASS: una shell la copia desde
                # la variable de este salto; la contraseña sigue sin pasar por argv ni por disco.
                inner = ["/bin/sh", "-c", f'SSHPASS="${var}" exec "$0" -e -P assword "$@"',
                         SSHPASS] + inner
        # sin contraseña guardada: el ssh del salto la pedirá en la terminal
        return ["-o", "ProxyCommand=" + shlex.join(inner)]

    def ssh(self, host, extra=None, remote=None):
        """Devuelve (argv, env_extra) para abrir ssh hacia el host."""
        env = dict(self.agent.env())
        argv = [SSH] + self._common() + self._auth_opts(host) + self._jump_opts(host, env)
        argv += extra or []
        argv += ["-p", str(host.get("port") or 22)]
        argv += [f"{host['user']}@{host['host']}" if host.get("user") else host["host"]]
        if remote:
            argv += [remote]
        if host.get("auth") == "org":
            if not SSHPASS:
                raise ConnError("Para entrar por una organización instala sshpass: " + install_hint("sshpass"))
            argv = [SSHPASS, "-e", "-P", "assword"] + argv
            env["SSHPASS"] = self.org_token(host)
        elif host.get("auth") == "password":
            if not host.get("password"):
                pass  # ssh pedirá la contraseña en la terminal
            elif SSHPASS:
                argv = [SSHPASS, "-e", "-P", "assword"] + argv
                env["SSHPASS"] = host["password"]
        return argv, env

    def command_text(self, host):
        """Comando equivalente para copiar (sin secretos)."""
        parts = ["ssh"]
        if host.get("port") and int(host["port"]) != 22:
            parts += ["-p", str(host["port"])]
        if host.get("jump"):
            j = self.vault.host(host["jump"])
            if j:
                parts += ["-J", f"{j.get('user') + '@' if j.get('user') else ''}{j['host']}:{j.get('port') or 22}"]
        parts.append(f"{host['user']}@{host['host']}" if host.get("user") else host["host"])
        return shlex.join(parts)


def forward_spec(fw):
    bind = fw.get("bind") or "127.0.0.1"
    if fw["type"] == "D":
        return ["-D", f"{bind}:{fw['port']}"]
    flag = "-L" if fw["type"] == "L" else "-R"
    return [flag, f"{bind}:{fw['port']}:{fw['dest_host']}:{fw['dest_port']}"]


def forward_text(fw):
    bind = fw.get("bind") or "127.0.0.1"
    if fw["type"] == "D":
        return f"SOCKS {bind}:{fw['port']}"
    arrow = "→" if fw["type"] == "L" else "←"
    side = "local" if fw["type"] == "L" else "remoto"
    return f"{side} {bind}:{fw['port']} {arrow} {fw['dest_host']}:{fw['dest_port']}"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(port, timeout=15, proc=None):
    end = time.time() + timeout
    while time.time() < end:
        if proc is not None and proc.poll() is not None:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.2)
    return False


class Tunnel:
    """Un proceso `ssh -N` con uno o más reenvíos."""

    def __init__(self, builder, host, forwards, on_change=None):
        self.builder = builder
        self.host = host
        self.forwards = forwards
        self.on_change = on_change
        self.proc = None
        self.state = "detenido"
        self.error = ""

    def start(self):
        extra = ["-N", "-T", "-o", "ExitOnForwardFailure=yes"]
        for fw in self.forwards:
            extra += forward_spec(fw)
        if self.host.get("auth") == "password" and not self.host.get("password"):
            raise ConnError("Para un túnel con contraseña, guárdala en el host")
        j, seen = self.host, set()
        while j.get("jump") and j["id"] not in seen:
            seen.add(j["id"])
            j = self.builder.vault.host(j["jump"]) or {}
            if j.get("auth") == "password" and not j.get("password"):
                raise ConnError(f"Para usar el salto «{j.get('name')}» en un túnel, guarda su contraseña")
        argv, env = self.builder.ssh(self.host, extra)
        self.proc = subprocess.Popen(
            argv,
            env={**os.environ, **env},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
            preexec_fn=K.die_with_parent,
        )
        self._set("conectando")
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self):
        proc = self.proc
        local = [fw for fw in self.forwards if fw["type"] in ("L", "D")]
        if local:
            ok = wait_port(int(local[0]["port"]), timeout=20, proc=proc)
        else:
            time.sleep(3)
            ok = proc.poll() is None
        if ok and proc.poll() is None:
            self._set("activo")
        err = proc.stderr.read().decode(errors="replace").strip()
        proc.wait()
        if self.proc is proc:
            self.error = err.splitlines()[-1] if err else f"ssh terminó (código {proc.returncode})"
            self._set("detenido" if self.state == "deteniendo" else "error")

    def _set(self, state):
        self.state = state
        if self.on_change:
            self.on_change(self)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.state = "deteniendo"
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None


# --- SFTP ----------------------------------------------------------------

def paramiko_client(vault, host, _seen=None):
    import paramiko

    sock = None
    jump_client = None
    _seen = (_seen or set()) | {host["id"]}
    if host.get("jump"):
        jump = vault.host(host["jump"])
        if not jump or jump["id"] in _seen:
            raise ConnError("Salto no válido")
        jump_client = paramiko_client(vault, jump, _seen)
        sock = jump_client.get_transport().open_channel(
            "direct-tcpip", (host["host"], int(host.get("port") or 22)), ("127.0.0.1", 0)
        )
    client = paramiko.SSHClient()
    try:
        client.load_system_host_keys()
        if SNAP_KNOWN_HOSTS and os.path.exists(SNAP_KNOWN_HOSTS):
            client.get_host_keys().load(SNAP_KNOWN_HOSTS)
    except Exception:  # noqa: BLE001
        pass
    # Nexo para Windows: known_hosts propio. Con load_host_keys, paramiko guarda ahí cada
    # llave nueva aceptada y rechaza después una que cambie.
    own = os.environ.get("NEXO_KNOWN_HOSTS")
    if own:
        try:
            os.makedirs(os.path.dirname(own), exist_ok=True)
            if not os.path.exists(own):
                open(own, "a").close()
            client.load_host_keys(own)
        except Exception:  # noqa: BLE001
            pass
    # Llave nueva: se acepta. Llave distinta a la de known_hosts: paramiko la rechaza.
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    kw = dict(
        hostname=host["host"],
        port=int(host.get("port") or 22),
        username=host.get("user") or os.environ.get("USER"),
        timeout=15,
        banner_timeout=15,
        auth_timeout=20,
        sock=sock,
        allow_agent=False,
        look_for_keys=False,
    )
    if host.get("auth") == "org":
        kw["password"] = Builder(vault, None).org_token(host)
    elif host.get("auth") == "key":
        key = vault.key(host.get("key"))
        if not key:
            raise ConnError("El host no tiene llave asignada")
        kw["pkey"] = K.paramiko_pkey(key["private"])
    else:
        if not host.get("password"):
            raise ConnError("SFTP con contraseña necesita la contraseña guardada en el host")
        kw["password"] = host["password"]
    try:
        client.connect(**kw)
    except paramiko.BadHostKeyException:
        raise ConnError(
            "¡La llave del servidor NO coincide con la de ~/.ssh/known_hosts! "
            "Puede ser un ataque de intermediario o un servidor reinstalado."
        )
    client._nexo_jump = jump_client  # mantener viva la conexión de salto
    return client


# --- RDP -----------------------------------------------------------------

RDP_BINARIES = ["xfreerdp3", "sdl-freerdp3", "xfreerdp", "sdl-freerdp"]


def rdp_binary():
    for b in RDP_BINARIES:
        p = shutil.which(b)
        if p:
            return p
    return None


_SSHPASS_NAMED = []


def sshpass_named_env():
    """sshpass >= 1.10 acepta -e<VARIABLE>; las anteriores solo -e (lee $SSHPASS)."""
    if not _SSHPASS_NAMED:
        ok = False
        try:
            out = subprocess.run([SSHPASS, "-V"], capture_output=True, timeout=5).stdout.decode(errors="replace")
            m = re.search(r"sshpass (\d+)\.(\d+)", out)
            ok = bool(m and (int(m.group(1)), int(m.group(2))) >= (1, 10))
        except (OSError, subprocess.SubprocessError, TypeError):
            pass
        _SSHPASS_NAMED.append(ok)
    return _SSHPASS_NAMED[0]


_FREERDP3 = {}


def is_freerdp3(binary):
    """FreeRDP 3 (acepta /args-from:stdin). Debian lo llama xfreerdp3; Fedora y Arch, xfreerdp."""
    if not binary:
        return False
    if "freerdp3" in os.path.basename(binary):
        return True
    if binary not in _FREERDP3:
        try:
            out = subprocess.run([binary, "--version"], capture_output=True, timeout=10,
                                 env={**os.environ, "DISPLAY": ""}).stdout.decode(errors="replace")
        except (OSError, subprocess.SubprocessError):
            out = ""
        m = re.search(r"version\s+(\d+)\.", out)
        _FREERDP3[binary] = bool(m and int(m.group(1)) >= 3)
    return _FREERDP3[binary]


def install_hint(deb, rpm=None):
    """Comando para instalar un paquete con el gestor de esta distro."""
    if shutil.which("dnf"):
        return f"sudo dnf install {rpm or deb}"
    if shutil.which("zypper"):
        return f"sudo zypper install {rpm or deb}"
    if shutil.which("pacman") and not shutil.which("apt"):
        return f"sudo pacman -S {rpm or deb}"
    return f"sudo apt install {deb}"


_RG_SUPPORT = {}


def native_guard_problem(host):
    """Remote Credential Guard con el motor nativo: None si están los datos, o qué falta."""
    from . import rcg
    name = str(host.get("host") or "").strip("[]")
    try:
        ipaddress.ip_address(name)
        return ("Remote Credential Guard usa Kerberos, que no emite tickets para una IP: pon en el "
                "host el nombre completo del servidor (ej. srv01.empresa.local).")
    except ValueError:
        pass
    o = host.get("rdp") or {}
    user, domain = host.get("user") or "", o.get("domain") or ""
    if "\\" in user and not domain:
        domain, user = user.split("\\", 1)
    if not user:
        return "Falta el usuario del dominio (ej. usuario@empresa.local)."
    if not rcg.realm_for(user, domain, name):
        return ("No se sabe a qué dominio pedir los tickets. Escribe el usuario como "
                "usuario@empresa.local, el dominio completo (empresa.local) o el nombre completo "
                "del servidor.")
    return None


def remote_guard_problem(host=None):
    """Remote Credential Guard: None si se puede usar, o un texto que explica qué falta.

    Solo para la ruta FreeRDP (cuando el motor nativo no está disponible; el nativo lo hace
    solo, ver nexo/rcg.py): exige FreeRDP 3 con +remoteGuard y un ticket vigente de kinit.
    """
    if host is not None:
        try:
            ipaddress.ip_address(str(host.get("host") or "").strip("[]"))
            return ("Remote Credential Guard usa Kerberos, que no emite tickets para una IP: pon en el "
                    "host el nombre del servidor (ej. srv01.empresa.local).")
        except ValueError:
            pass
    binary = rdp_binary()
    if not is_freerdp3(binary):
        snap = " La versión snap no lo incluye: usa el paquete .deb." if os.environ.get("SNAP") else ""
        return ("Remote Credential Guard necesita FreeRDP 3: " + install_hint("freerdp3-x11", "freerdp")
                + "." + snap)
    if binary not in _RG_SUPPORT:
        try:
            out = subprocess.run([binary, "/help"], capture_output=True, timeout=10).stdout.decode(errors="replace")
        except (OSError, subprocess.SubprocessError):
            out = ""
        _RG_SUPPORT[binary] = "remoteGuard" in out
    if not _RG_SUPPORT[binary]:
        return "Tu versión de FreeRDP no trae Remote Credential Guard (+remoteGuard). Actualiza FreeRDP."
    klist = shutil.which("klist")
    if klist is None:
        return ("Remote Credential Guard usa Kerberos y este equipo no tiene las herramientas: "
                + install_hint("krb5-user", "krb5-workstation") + " y luego kinit usuario@DOMINIO.LOCAL.")
    try:
        ok = subprocess.run([klist, "-s"], timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    if not ok:
        return ("No hay un ticket Kerberos vigente. Abre una terminal y ejecuta "
                "kinit usuario@DOMINIO.LOCAL (el dominio en mayúsculas); luego vuelve a conectar.")
    return None


# Códigos de FreeRDP → (tipo, explicación). "auth" permite reintentar con otras credenciales.
RDP_ERRORS = [
    ("ERRCONNECT_LOGON_FAILURE", "auth",
     "Usuario, contraseña o dominio incorrectos. Si es una cuenta de Active Directory, "
     "revisa que el dominio esté completo (ej. EMPRESA) o escribe el usuario como "
     "usuario@dominio.local."),
    ("ERRCONNECT_NO_OR_MISSING_CREDENTIALS", "auth", "Faltan el usuario o la contraseña."),
    ("ERRCONNECT_PASSWORD_MUST_CHANGE", "auth",
     "Windows exige cambiar la contraseña antes de entrar. Cámbiala desde otro equipo "
     "o con Ctrl+Alt+Supr y vuelve a intentar."),
    ("ERRCONNECT_PASSWORD_CERTAINLY_EXPIRED", "auth", "La contraseña de esta cuenta venció."),
    ("ERRCONNECT_PASSWORD_EXPIRED", "auth", "La contraseña de esta cuenta venció."),
    ("ERRCONNECT_ACCOUNT_LOCKED_OUT", "fatal",
     "La cuenta está bloqueada por demasiados intentos fallidos. Pide que la desbloqueen "
     "o espera a que se libere."),
    ("ERRCONNECT_ACCOUNT_DISABLED", "fatal", "La cuenta está deshabilitada en el servidor."),
    ("ERRCONNECT_ACCOUNT_EXPIRED", "fatal", "La cuenta expiró en el servidor."),
    ("ERRCONNECT_ACCOUNT_RESTRICTION", "fatal",
     "Una restricción de la cuenta impide entrar (horario, equipos permitidos o contraseña vacía)."),
    ("ERRCONNECT_LOGON_TYPE_NOT_GRANTED", "fatal",
     "La cuenta no tiene permiso de escritorio remoto en este servidor (grupo «Usuarios de "
     "escritorio remoto»)."),
    ("ERRCONNECT_DNS_NAME_NOT_FOUND", "fatal", "No se encontró el nombre del servidor (DNS)."),
    ("ERRCONNECT_DNS_ERROR", "fatal", "No se encontró el nombre del servidor (DNS)."),
    ("ERRCONNECT_CONNECT_TRANSPORT_FAILED", "fatal",
     "No se pudo llegar al servidor. Revisa la VPN, la IP y que el puerto RDP esté abierto."),
    ("ERRCONNECT_CONNECT_FAILED", "fatal",
     "No se pudo llegar al servidor. Revisa la VPN, la IP y que el puerto RDP esté abierto."),
    ("ERRCONNECT_TLS_CONNECT_FAILED", "fatal", "Falló la conexión segura (TLS) con el servidor."),
    ("ERRCONNECT_SECURITY_NEGO_CONNECT_FAILED", "fatal",
     "El servidor no aceptó ningún método de seguridad que ofrece el cliente."),
]


def rdp_explain(out):
    """Busca en la salida de FreeRDP un código conocido. Devuelve (tipo, texto, código) o None."""
    for code, kind, text in RDP_ERRORS:
        if code in out:
            return kind, text, code
    low = out.lower()
    if "certificate" in low and ("changed" in low or "mismatch" in low):
        return ("fatal", "El certificado del servidor cambió desde la última conexión. "
                "Confírmalo con quien administra el servidor antes de seguir.", "certificado distinto")
    return None


def rdp_env(kerberos=False):
    """Entorno para FreeRDP.

    Con dominio, FreeRDP 3 prueba Kerberos antes que NTLM; sin un krb5.conf con realm busca el
    KDC por DNS y pierde ~10 s por intento (la conexión parece colgada). Si este equipo no tiene
    Kerberos configurado, se le da uno mínimo sin búsquedas DNS: falla al instante y sigue con NTLM.
    """
    env = dict(os.environ)
    if env.get("KRB5_CONFIG") or kerberos:     # Remote Credential Guard necesita el Kerberos real
        return env
    try:
        with open("/etc/krb5.conf", encoding="utf-8", errors="replace") as f:
            if "default_realm" in f.read():
                return env
    except OSError:
        pass
    base = os.environ.get("SNAP_USER_COMMON") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.join(REAL_HOME, ".cache"), "nexo")
    path = os.path.join(base, "krb5-sin-dns.conf")
    try:
        os.makedirs(base, exist_ok=True)
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write("# Nexo: Kerberos sin búsquedas DNS para que RDP use NTLM sin esperar.\n"
                        "[libdefaults]\n dns_lookup_kdc = false\n dns_lookup_realm = false\n")
        env["KRB5_CONFIG"] = path
    except OSError:
        pass
    return env


class RdpSession:
    def __init__(self, builder, host, on_exit):
        self.builder = builder
        self.host = host
        self.on_exit = on_exit
        self.tunnel = None
        self.proc = None
        self.error_kind = None   # "auth", "fatal" o None
        self.error_detail = ""   # líneas crudas de FreeRDP o el código reconocido

    def start(self):
        binary = rdp_binary()
        if not binary:
            raise ConnError("No hay cliente FreeRDP. Instala: " + install_hint("freerdp3-x11", "freerdp"))
        threading.Thread(target=self._run, args=(binary,), daemon=True).start()

    def _run(self, binary):
        h = self.host
        target_host, target_port = h["host"], int(h.get("port") or 3389)
        try:
            if h.get("jump"):
                jump = self.builder.vault.host(h["jump"])
                if not jump:
                    raise ConnError("El host de salto ya no existe")
                lport = free_port()
                fw = {"type": "L", "bind": "127.0.0.1", "port": lport,
                      "dest_host": target_host, "dest_port": target_port}
                self.tunnel = Tunnel(self.builder, jump, [fw])
                self.tunnel.start()
                if not wait_port(lport, timeout=20, proc=self.tunnel.proc):
                    raise ConnError("No se pudo abrir el túnel por el salto: " + (self.tunnel.error or ""))
                target_host, target_port = "127.0.0.1", lport

            o = h.get("rdp") or {}
            guard = bool(o.get("remote_guard"))
            args = [f"/v:{target_host}:{target_port}", "/cert:tofu", "+auto-reconnect",
                    "/auto-reconnect-max-retries:10", f"/title:{h['name']} — Nexo"]
            if guard:
                # La contraseña no se manda: el servidor usa el ticket Kerberos de este equipo.
                args += ["+remoteGuard", "/sec:nla"]
                if target_host != h["host"]:
                    args.append(f"/server-name:{h['host']}")   # por salto: el SPN es el del servidor real
            if h.get("user"):
                args.append(f"/u:{h['user']}")
            if o.get("domain"):
                args.append(f"/d:{o['domain']}")
            if h.get("password") and not guard:
                args.append(f"/p:{h['password']}")
            if o.get("fullscreen"):
                args.append("/f")
            res = o.get("resolution") or "auto"
            if res == "auto":
                args += ["+dynamic-resolution", "/size:90%"]
            else:
                args.append(f"/size:{res}")
            if o.get("clipboard", True):
                args.append("+clipboard")
            if o.get("share_home"):
                args.append(f"/drive:home,{REAL_HOME}")

            if is_freerdp3(binary):
                # Los argumentos (incluida la contraseña) van por stdin: no quedan en `ps`.
                self.proc = subprocess.Popen(
                    [binary, "/args-from:stdin"], stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, env=rdp_env(guard),
                    preexec_fn=K.die_with_parent,  # este hilo espera a xfreerdp hasta que termina
                )
                self.proc.stdin.write(("\n".join(args) + "\n").encode())
                self.proc.stdin.close()
            else:
                self.proc = subprocess.Popen(
                    [binary] + args, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, env=rdp_env(guard),
                    preexec_fn=K.die_with_parent,
                )
            started = time.time()
            out = self.proc.stdout.read().decode(errors="replace")
            code = self.proc.wait()
            err = ""
            if code != 0 and time.time() - started < 20:
                known = rdp_explain(out)
                if known:
                    self.error_kind, err, self.error_detail = known
                else:
                    lines = [l for l in out.splitlines() if "ERROR" in l or "error" in l.lower()]
                    err = "\n".join((lines or out.splitlines())[-4:]) or f"FreeRDP terminó con código {code}"
                    self.error_kind = "fatal"
                if guard:
                    # con Remote Credential Guard no hay contraseña que cambiar: reintentar no sirve
                    self.error_kind = "fatal"
                    err += ("\n\nCon Remote Credential Guard revisa: ticket Kerberos vigente (klist), el "
                            "nombre completo del servidor (no la IP), que el servidor sea Windows 10 1607 / "
                            "Server 2016 o superior, del mismo dominio (o uno de confianza), y que tu cuenta "
                            "tenga permiso de escritorio remoto.")
            self.on_exit(self, err)
        except Exception as e:  # noqa: BLE001
            self.error_kind = "fatal"
            self.on_exit(self, str(e))
        finally:
            if self.tunnel:
                self.tunnel.stop()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


# --- Importar ~/.ssh/config ----------------------------------------------

def parse_ssh_config(path):
    hosts, cur = [], None
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.replace("=", " ", 1).split(None, 1)
            if len(parts) < 2:
                continue
            k, v = parts[0].lower(), parts[1].strip().strip('"')
            if k == "host":
                cur = None
                aliases = [a for a in v.split() if not any(c in a for c in "*?!")]
                if aliases:
                    cur = {"alias": aliases[0]}
                    hosts.append(cur)
            elif k == "match":
                cur = None
            elif cur is not None:
                cur.setdefault(k, v)
    return hosts
