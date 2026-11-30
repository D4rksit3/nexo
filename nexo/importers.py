"""Importar conexiones de otras apps y exportar/importar el formato propio de Nexo (.nexo).

Sin GTK ni webview: lo usan la versión Linux (app.py) y la de Windows (win/nexo_win/api.py).

Cada lector devuelve una lista de entradas normalizadas:
    {"name", "path": [carpetas], "protocol": "ssh"|"rdp", "host", "port", "user",
     "password", "domain", "key_path", "notes"}
y una lista de avisos (conexiones de tipos que Nexo no maneja, etc.). `merge()` las mete en
la bóveda bajo una carpeta con el nombre de la app de origen, respetando su árbol.
"""

import base64
import configparser
import glob
import hashlib
import json
import os
import re
import secrets
import time
import urllib.parse
import xml.etree.ElementTree as ET

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt


class ImportError_(Exception):
    """Archivo ilegible o de otro formato; el texto se muestra tal cual al usuario."""


class NeedsPassword(Exception):
    """El archivo está protegido: hay que volver a llamar con la contraseña."""

    def __init__(self, msg, wrong=False):
        super().__init__(msg)
        self.wrong = wrong


SOURCES = {
    "mobaxterm": "MobaXterm",
    "mremoteng": "mRemoteNG",
    "putty": "PuTTY",
    "kitty": "KiTTY",
    "remmina": "Remmina",
    "rdp": "Archivos .rdp",
    "nexo": "Nexo",
}

DEFAULT_PORT = {"ssh": 22, "rdp": 3389}


def _entry(name, host, protocol="ssh", port=None, user="", path=(), password="", domain="",
           key_path="", notes=""):
    return {"name": (name or host or "").strip(), "path": [p for p in path if p], "protocol": protocol,
            "host": (host or "").strip(), "port": _port(port, protocol), "user": (user or "").strip(),
            "password": password or "", "domain": (domain or "").strip(), "key_path": key_path or "",
            "notes": notes or ""}


def _port(v, protocol):
    try:
        p = int(str(v).strip())
        return p if 0 < p < 65536 else DEFAULT_PORT[protocol]
    except (TypeError, ValueError):
        return DEFAULT_PORT[protocol]


def _split_domain(user, domain=""):
    """'EMPRESA\\juan' → ('juan', 'EMPRESA') para RDP; 'juan@empresa.local' se deja tal cual."""
    if "\\" in (user or "") and not domain:
        d, u = user.split("\\", 1)
        return u, d
    return user, domain


def _read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    if len(raw) > 1 and raw[1:2] == b"\x00":           # UTF-16LE sin BOM (algunos .rdp)
        return raw.decode("utf-16-le", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")         # MobaXterm.ini de Windows


def _unsupported(warn, proto, name):
    warn.setdefault(proto, []).append(name)


def _warnings(warn):
    return [f"{len(v)} de tipo {k} (Nexo no lo maneja): " + ", ".join(v[:5]) + ("…" if len(v) > 5 else "")
            for k, v in sorted(warn.items())]


# --- MobaXterm ---------------------------------------------------------------------------
# Secciones [Bookmarks], [Bookmarks_1]… con SubRep=Carpeta\Sub y una línea por sesión:
#   Nombre=#icono#tipo%host%puerto%usuario%…#MobaFont%…#0# nota#-1
_MOBA_TYPES = {0: "ssh", 1: "Telnet", 2: "Rsh", 3: "XDMCP", 4: "rdp", 5: "VNC", 6: "FTP", 7: "ssh",
               8: "Serie", 9: "Archivo", 10: "Shell", 11: "Navegador", 12: "ssh", 13: "S3", 14: "WSL"}
_MOBA_ESC = {"__DIEZE__": "#", "__PTVIRG__": ";", "__PIPE__": "|", "__PERCENT__": "%", "__EGAL__": "=", "__DBLQUO__": '"'}


def _moba_unesc(s):
    for k, v in _MOBA_ESC.items():
        s = s.replace(k, v)
    return s


def _moba_path(p):
    home = os.path.expanduser("~")
    p = p.replace("_ProfileDir_", home).replace("_MyDocuments_", os.path.join(home, "Documents"))
    p = p.replace("_CurrentDrive_:", os.environ.get("SystemDrive", "C:"))
    return p.replace("\\", os.sep).replace("/", os.sep)


def read_mobaxterm(path):
    text = _read_text(path)
    out, warn, section, folder = [], {}, None, []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            folder = []
            continue
        if not section or not section.lower().startswith("bookmarks") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        if key == "SubRep":
            folder = [p for p in val.replace("/", "\\").split("\\") if p]
            continue
        if not val.lstrip().startswith("#"):
            continue                                  # ImgNum y demás («Nombre= #109#0%…»: el espacio es otra opción)
        parts = val.split("#")
        if len(parts) < 3:
            continue
        f = parts[2].split("%")
        try:
            kind = int(f[0])
        except ValueError:
            continue
        name = _moba_unesc(key)
        proto = _MOBA_TYPES.get(kind, f"#{kind}")
        if proto not in ("ssh", "rdp"):
            _unsupported(warn, proto, name)
            continue
        host = _moba_unesc(f[1]) if len(f) > 1 else ""
        if not host:
            continue
        user = _moba_unesc(f[3]) if len(f) > 3 else ""
        if user in ("<default>", "<none>"):
            user = ""                                 # «usuario por defecto» de MobaXterm
        domain = ""
        if proto == "rdp":
            user, domain = _split_domain(user)
        key_path = ""
        if proto == "ssh":
            for x in ([f[14]] if len(f) > 14 else []) + f[4:]:      # el 14 es la llave privada
                x = _moba_unesc(x)
                if re.search(r"(\.ppk|\.pem|\.key|id_rsa|id_ed25519|id_ecdsa)$", x, re.I) or (
                        ("/" in x or "\\" in x) and os.path.isfile(_moba_path(x))):
                    key_path = _moba_path(x)
                    break
        note = _moba_unesc(parts[5].strip()) if len(parts) > 5 else ""     # …#MobaFont%…#0# nota#-1
        out.append(_entry(name, host, proto, f[2] if len(f) > 2 else None, user, folder,
                          domain=domain, key_path=key_path, notes=note))
    if not out and not warn:
        raise ImportError_("No se encontraron sesiones de MobaXterm en ese archivo "
                           "(usa .mxtsessions o MobaXterm.ini)")
    return out, _warnings(warn)


# --- mRemoteNG ---------------------------------------------------------------------------
_MR_DEFAULT_PW = "mR3m"
_MR_PROTO = {"SSH1": "ssh", "SSH2": "ssh", "RDP": "rdp"}


def _mr_decrypt(b64, password, iterations, engine_gcm):
    """Descifra un campo de mRemoteNG. GCM (1.76+): sal 16 + nonce 16 + cifrado + tag, la sal va
    como dato autenticado y la clave sale de PBKDF2-SHA1. CBC (antiguo): clave = MD5(contraseña)."""
    data = base64.b64decode(b64)
    if engine_gcm:
        salt, nonce, ct = data[:16], data[16:32], data[32:]
        key = PBKDF2HMAC(hashes.SHA1(), 32, salt, iterations).derive(password.encode("utf-8"))
        return AESGCM(key).decrypt(nonce, ct, salt).decode("utf-8")
    key = hashlib.md5(password.encode("utf-8")).digest()
    iv, ct = data[:16], data[16:]
    d = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    pt = d.update(ct) + d.finalize()
    return pt[: -pt[-1]].decode("utf-8") if pt and pt[-1] <= 16 else pt.decode("utf-8", "replace")


def read_mremoteng(path, password=None):
    try:
        root = ET.fromstring(_read_text(path).encode("utf-8"))
    except ET.ParseError:
        raise ImportError_("Ese archivo no es un confCons.xml de mRemoteNG")
    if not root.tag.endswith("Connections"):
        raise ImportError_("Ese archivo no es un confCons.xml de mRemoteNG")
    gcm = (root.get("BlockCipherMode") or "").upper() == "GCM"     # sin el atributo: CBC (≤ 1.74)
    iters = int(root.get("KdfIterations") or 1000)
    pw = password or _MR_DEFAULT_PW

    def dec(v):
        return _mr_decrypt(v, pw, iters, gcm)

    prot = root.get("Protected")
    if prot:
        try:
            dec(prot)
        except Exception:  # noqa: BLE001 — InvalidTag / relleno inválido = otra contraseña
            raise NeedsPassword("El archivo de mRemoteNG está protegido con una contraseña",
                                wrong=bool(password))
    if (root.get("FullFileEncryption") or "").lower() == "true":
        try:
            inner = dec((root.text or "").strip())
            root = ET.fromstring(f"<r>{inner}</r>")
        except Exception:  # noqa: BLE001
            raise ImportError_("No se pudo descifrar el archivo de mRemoteNG")

    out, warn = [], {}

    def walk(node, path, parent):
        for n in node:
            if not n.tag.endswith("Node"):
                continue
            a = dict(n.attrib)
            for k in ("Username", "Password", "Domain", "Port", "Protocol"):
                if (a.get("Inherit" + k) or "").lower() == "true" and k in parent:
                    a[k] = parent[k]
            name = a.get("Name") or ""
            if (a.get("Type") or "") == "Container":
                walk(n, path + [name], a)
                continue
            proto = _MR_PROTO.get(a.get("Protocol") or "", a.get("Protocol") or "?")
            if proto not in ("ssh", "rdp"):
                _unsupported(warn, proto, name)
                continue
            if not a.get("Hostname"):
                continue
            pwd = ""
            if a.get("Password"):
                try:
                    pwd = dec(a["Password"])
                except Exception:  # noqa: BLE001
                    pwd = ""
            user, domain = a.get("Username") or "", a.get("Domain") or ""
            if proto == "rdp":
                user, domain = _split_domain(user, domain)
            out.append(_entry(name, a["Hostname"], proto, a.get("Port"), user, path, pwd, domain,
                              notes=a.get("Descr") or ""))

    walk(root, [], {})
    return out, _warnings(warn)


# --- PuTTY / KiTTY -----------------------------------------------------------------------
_REG_KEYS = {"putty": r"Software\SimonTatham\PuTTY\Sessions", "kitty": r"Software\9bis.com\KiTTY\Sessions"}


def _putty_session(name, v, warn):
    name = urllib.parse.unquote(name)
    if name == "Default Settings":
        return None
    proto = (v.get("Protocol") or "ssh").lower()
    if proto != "ssh":
        _unsupported(warn, proto, name)
        return None
    host, user = v.get("HostName") or "", v.get("UserName") or ""
    if "@" in host:
        u, host = host.rsplit("@", 1)
        user = user or u
    if not host:
        return None
    return _entry(name, host, "ssh", v.get("PortNumber"), user, key_path=v.get("PublicKeyFile") or "")


def read_putty_reg(path):
    """Archivo .reg exportado de HKCU\\Software\\SimonTatham\\PuTTY\\Sessions (o KiTTY)."""
    text = _read_text(path)
    out, warn, cur, name = [], {}, None, None

    def flush():
        if cur is not None:
            e = _putty_session(name, cur, warn)
            if e:
                out.append(e)

    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"^\[.*\\Sessions\\([^\\\]]+)\]$", line)
        if m:
            flush()
            cur, name = {}, m.group(1)
            continue
        if line.startswith("["):
            flush()
            cur = None
            continue
        if cur is None:
            continue
        m = re.match(r'^"([^"]+)"=(?:"((?:[^"\\]|\\.)*)"|dword:([0-9a-fA-F]+))$', line)
        if m:
            cur[m.group(1)] = (m.group(2).replace("\\\\", "\\").replace('\\"', '"')
                               if m.group(2) is not None else int(m.group(3), 16))
    flush()
    if not out and not warn:
        raise ImportError_("No se encontraron sesiones de PuTTY en ese archivo .reg")
    return out, _warnings(warn)


def read_putty_registry(which="putty"):
    """Solo Windows: lee las sesiones directo del registro."""
    import winreg  # noqa: PLC0415

    out, warn = [], {}
    try:
        base = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_KEYS[which])
    except OSError:
        return out, []
    with base:
        i = 0
        while True:
            try:
                name = winreg.EnumKey(base, i)
            except OSError:
                break
            i += 1
            v = {}
            with winreg.OpenKey(base, name) as k:
                j = 0
                while True:
                    try:
                        vn, vd, _t = winreg.EnumValue(k, j)
                    except OSError:
                        break
                    v[vn] = vd
                    j += 1
            e = _putty_session(name, v, warn)
            if e:
                out.append(e)
    return out, _warnings(warn)


# --- Remmina -----------------------------------------------------------------------------
def _host_port(server):
    server = (server or "").strip()
    m = re.match(r"^\[([^\]]+)\](?::(\d+))?$", server)          # [IPv6]:puerto
    if m:
        return m.group(1), m.group(2)
    if server.count(":") == 1:
        h, p = server.split(":")
        return h, p
    return server, None


def read_remmina(paths):
    out, warn = [], {}
    for path in paths:
        cp = configparser.RawConfigParser(interpolation=None, strict=False)
        try:
            cp.read_string(_read_text(path))
            s = cp["remmina"]
        except Exception:  # noqa: BLE001
            continue
        name = s.get("name") or os.path.splitext(os.path.basename(path))[0]
        proto = (s.get("protocol") or "").upper()
        kind = {"SSH": "ssh", "SFTP": "ssh", "RDP": "rdp"}.get(proto)
        if not kind:
            _unsupported(warn, proto or "?", name)
            continue
        host, port = _host_port(s.get("server") or s.get("ssh_server") or "")
        if not host:
            continue
        user = s.get("username") or s.get("ssh_username") or ""
        domain = s.get("domain") or ""
        if kind == "rdp":
            user, domain = _split_domain(user, domain)
        group = [p for p in (s.get("group") or "").split("/") if p.strip()]
        out.append(_entry(name, host, kind, port, user, group, domain=domain,
                          key_path=s.get("ssh_privatekey") or ""))
    if not out and not warn:
        raise ImportError_("No se encontraron conexiones de Remmina (archivos .remmina)")
    return out, _warnings(warn)


def remmina_files():
    home = os.environ.get("SNAP_REAL_HOME") or os.path.expanduser("~")     # en el snap HOME es otro
    data = (None if os.environ.get("SNAP") else os.environ.get("XDG_DATA_HOME")) or os.path.join(home, ".local", "share")
    dirs = [os.path.join(data, "remmina"), os.path.join(home, ".remmina"), os.path.join(home, ".config", "remmina")]
    files = []
    for d in dirs:
        files += sorted(glob.glob(os.path.join(d, "*.remmina")))
    return files


# --- .rdp (Conexión a Escritorio remoto de Windows) ----------------------------------------
def read_rdp_files(paths):
    out = []
    for path in paths:
        v = {}
        for line in _read_text(path).splitlines():
            parts = line.strip().split(":", 2)
            if len(parts) == 3:
                v[parts[0].lower()] = parts[2]
        host, port = _host_port(v.get("full address") or v.get("alternate full address") or "")
        if not host:
            continue
        user, domain = _split_domain(v.get("username") or "", v.get("domain") or "")
        name = os.path.splitext(os.path.basename(path))[0]
        out.append(_entry(name, host, "rdp", port or v.get("server port"), user, domain=domain))
    if not out:
        raise ImportError_("No se encontró ninguna dirección de servidor en los archivos .rdp")
    return out, []


# --- detección de orígenes en este equipo ---------------------------------------------------
def detect():
    """{origen: ruta | True (registro)} de lo que se encuentra sin preguntar."""
    found = {}
    home = os.path.expanduser("~")
    appdata = os.environ.get("APPDATA") or ""
    for p in (os.path.join(appdata, "MobaXterm", "MobaXterm.ini") if appdata else "",
              os.path.join(home, "Documents", "MobaXterm", "MobaXterm.ini")):
        if p and os.path.isfile(p):
            found["mobaxterm"] = p
            break
    if appdata and os.path.isfile(os.path.join(appdata, "mRemoteNG", "confCons.xml")):
        found["mremoteng"] = os.path.join(appdata, "mRemoteNG", "confCons.xml")
    if os.name == "nt":
        for w in ("putty", "kitty"):
            try:
                if read_putty_registry(w)[0]:
                    found[w] = True
            except Exception:  # noqa: BLE001
                pass
    if remmina_files():
        found["remmina"] = True
    return found


def read_source(source, paths=None, password=None):
    """Lee un origen. `paths` son los archivos elegidos (o None para usar lo detectado)."""
    paths = [p for p in (paths or []) if p]
    if source == "mobaxterm":
        return read_mobaxterm(paths[0] if paths else detect()["mobaxterm"])
    if source == "mremoteng":
        return read_mremoteng(paths[0] if paths else detect()["mremoteng"], password)
    if source in ("putty", "kitty"):
        return read_putty_reg(paths[0]) if paths else read_putty_registry(source)
    if source == "remmina":
        return read_remmina(paths or remmina_files())
    if source == "rdp":
        return read_rdp_files(paths)
    raise ImportError_(f"Origen desconocido: {source}")


def guess_source(path):
    """Por la extensión/contenido del archivo elegido."""
    low = path.lower()
    if low.endswith(".nexo"):
        return "nexo"
    if low.endswith((".mxtsessions", ".ini")):
        return "mobaxterm"
    if low.endswith(".xml"):
        return "mremoteng"
    if low.endswith(".reg"):
        return "kitty" if "9bis.com" in _read_text(path) else "putty"
    if low.endswith(".remmina"):
        return "remmina"
    if low.endswith(".rdp"):
        return "rdp"
    head = _read_text(path)[:4000]
    if '"nexo-export"' in head:
        return "nexo"
    if "[Bookmarks" in head:
        return "mobaxterm"
    if "Connections" in head and "<" in head:
        return "mremoteng"
    return None


# --- meter en la bóveda --------------------------------------------------------------------
def _ensure_folder(vault, path, cache, fold=False):
    """Crea (o reutiliza) la ruta de carpetas y devuelve el nombre de la última. Los nombres de
    grupo son únicos en Nexo: si «Web» ya existe en otra rama se usa «Web (2)»."""
    parent = ""
    for depth in range(len(path)):
        key = tuple(path[: depth + 1])
        if key in cache:
            parent = cache[key]
            continue
        seg = path[depth].strip() or "Sin nombre"
        name, n = seg, 2
        while True:
            g = vault.group(name)
            if g is None:
                vault.data["groups"].append({"name": name, "icon": "folder", "collapsed": fold and depth > 0,
                                             "parent": parent})
                break
            if (g.get("parent") or "") == parent:
                break
            name, n = f"{seg} ({n})", n + 1
        cache[key] = parent = name
    return parent


def merge(vault, entries, root, key_loader=None):
    """Agrega las entradas a la bóveda dentro de la carpeta `root` (p. ej. «MobaXterm»).
    `key_loader(path)` → registro de llave o None (lo da la interfaz, que pide la frase).
    Devuelve (agregados, omitidos_por_duplicado)."""
    from .vault import blank_host  # noqa: PLC0415

    existing = {(h.get("protocol", "ssh"), h["host"].lower(), int(h.get("port") or 0), h.get("user") or "")
                for h in vault.hosts}
    cache, added, skipped, keys_by_path = {}, 0, 0, {}
    fold = len(entries) > 30          # importación grande: subcarpetas plegadas para no abrumar
    for e in entries:
        sig = (e["protocol"], e["host"].lower(), e["port"], e["user"])
        if sig in existing:
            skipped += 1
            continue
        h = blank_host()
        h.update(name=e["name"] or e["host"], protocol=e["protocol"], host=e["host"], port=e["port"],
                 user=e["user"], password=e["password"], notes=e["notes"], auth="password")
        h["group"] = _ensure_folder(vault, ([root] if root else []) + e["path"], cache, fold)
        if e["protocol"] == "rdp":
            h["rdp"]["domain"] = e["domain"]
        elif e["key_path"] and key_loader and os.path.isfile(e["key_path"]):
            if e["key_path"] not in keys_by_path:
                keys_by_path[e["key_path"]] = key_loader(e["key_path"])
            rec = keys_by_path[e["key_path"]]
            if rec:
                h["key"], h["auth"] = rec["id"], "key"
        h["id"] = _new_id()
        vault.hosts.append(h)
        existing.add(sig)
        added += 1
    vault.group_list()
    vault.save()
    return added, skipped


def _new_id():
    from .vault import new_id  # noqa: PLC0415

    return new_id()


# --- formato propio: .nexo ------------------------------------------------------------------
EXPORT_FORMAT = "nexo-export"
EXPORT_AAD = b"nexo-export-v1"
_N, _R, _P = 2 ** 15, 8, 1
_HOST_SKIP = ("org", "org_name", "perms", "last_used")


def export_data(vault, group=None, include_secrets=True):
    """Arma el contenido a exportar: todo, o una carpeta con sus subcarpetas."""
    if group:
        names = {group, *vault.descendants(group)}
        hosts = [h for h in vault.hosts if (h.get("group") or "") in names]
        groups = [g for g in vault.group_list() if g["name"] in names]
        groups = [dict(g, parent="") if g["name"] == group else dict(g) for g in groups]
    else:
        hosts, groups = list(vault.hosts), [dict(g) for g in vault.group_list()]
    ids = {h["id"] for h in hosts}
    out_hosts, key_ids = [], set()
    for h in hosts:
        h = json.loads(json.dumps(h))
        for k in _HOST_SKIP:
            h.pop(k, None)
        if h.get("jump") not in ids:
            h["jump"] = None
        if include_secrets:
            if h.get("key"):
                key_ids.add(h["key"])
        else:
            h["password"] = ""
            h["key"] = None
        out_hosts.append(h)
    keys = [dict(k) for k in vault.keys if k["id"] in key_ids]
    from . import __version__  # noqa: PLC0415

    return {"app": "Nexo", "app_version": __version__, "exported": time.strftime("%Y-%m-%d %H:%M"),
            "secrets": bool(include_secrets),
            "groups": [{"name": g["name"], "icon": g.get("icon") or "folder", "parent": g.get("parent") or ""}
                       for g in groups],
            "hosts": out_hosts, "keys": keys}


def write_export(path, data, password=None):
    """Con contraseña: scrypt + AES-256-GCM (igual que la bóveda). Sin contraseña: JSON legible
    (solo se permite si no lleva contraseñas ni llaves)."""
    blob = {"format": EXPORT_FORMAT, "version": 1}
    if password:
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        key = Scrypt(salt=salt, length=32, n=_N, r=_R, p=_P).derive(password.encode("utf-8"))
        ct = AESGCM(key).encrypt(nonce, json.dumps(data, ensure_ascii=False).encode("utf-8"), EXPORT_AAD)
        blob.update(encrypted=True, kdf="scrypt", n=_N, r=_R, p=_P, salt=base64.b64encode(salt).decode(),
                    nonce=base64.b64encode(nonce).decode(), ct=base64.b64encode(ct).decode())
    else:
        if data.get("secrets") and (data["keys"] or any(h.get("password") for h in data["hosts"])):
            raise ImportError_("Un archivo con contraseñas o llaves debe llevar contraseña")
        blob.update(encrypted=False, data=data)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(blob, f, ensure_ascii=False, indent=None if password else 1)
    if password:
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def is_encrypted_export(path):
    try:
        with open(path, encoding="utf-8") as f:
            blob = json.load(f)
    except Exception:  # noqa: BLE001
        raise ImportError_("Ese archivo no es una exportación de Nexo (.nexo)")
    if blob.get("format") != EXPORT_FORMAT:
        raise ImportError_("Ese archivo no es una exportación de Nexo (.nexo)")
    return bool(blob.get("encrypted"))


def read_export(path, password=None):
    with open(path, encoding="utf-8") as f:
        try:
            blob = json.load(f)
        except ValueError:
            raise ImportError_("Ese archivo no es una exportación de Nexo (.nexo)")
    if blob.get("format") != EXPORT_FORMAT:
        raise ImportError_("Ese archivo no es una exportación de Nexo (.nexo)")
    if int(blob.get("version") or 1) > 1:
        raise ImportError_("El archivo es de una versión más nueva de Nexo: actualiza Nexo para abrirlo")
    if not blob.get("encrypted"):
        return blob["data"]
    if not password:
        raise NeedsPassword("El archivo está protegido con contraseña")
    key = Scrypt(salt=base64.b64decode(blob["salt"]), length=32, n=blob["n"], r=blob["r"],
                 p=blob["p"]).derive(password.encode("utf-8"))
    try:
        raw = AESGCM(key).decrypt(base64.b64decode(blob["nonce"]), base64.b64decode(blob["ct"]), EXPORT_AAD)
    except InvalidTag:
        raise NeedsPassword("Contraseña incorrecta", wrong=True)
    return json.loads(raw)


def merge_export(vault, data):
    """Importa un .nexo respetando sus carpetas, llaves y saltos. Los hosts que ya están
    (mismo protocolo, servidor, puerto y usuario) no se duplican. Devuelve (agregados, omitidos)."""
    key_map = {}
    for k in data.get("keys") or []:
        same = next((x for x in vault.keys if x.get("fingerprint") == k.get("fingerprint")), None)
        if same is None:
            same = dict(k, id=_new_id())
            vault.keys.append(same)
        key_map[k["id"]] = same["id"]
    by_name = {g["name"]: g for g in vault.group_list()}
    gmap = {}
    for g in data.get("groups") or []:
        gmap[g["name"]] = g["name"]
    # crear las carpetas en orden (madre antes que hija); un nombre ya existente se reutiliza
    pending = list(data.get("groups") or [])
    for _ in range(len(pending) + 1):
        rest = []
        for g in pending:
            par = g.get("parent") or ""
            if par and par not in by_name:
                rest.append(g)
                continue
            if g["name"] not in by_name:
                ng = {"name": g["name"], "icon": g.get("icon") or "folder", "collapsed": False, "parent": par}
                vault.data["groups"].append(ng)
                by_name[g["name"]] = ng
        if not rest:
            break
        pending = rest
    sig_to_id = {(h.get("protocol", "ssh"), h["host"].lower(), int(h.get("port") or 0), h.get("user") or ""): h["id"]
                 for h in vault.hosts}
    id_map, added, skipped, new = {}, 0, 0, []
    for h in data.get("hosts") or []:
        sig = (h.get("protocol", "ssh"), (h.get("host") or "").lower(), int(h.get("port") or 0), h.get("user") or "")
        if sig in sig_to_id:
            id_map[h["id"]] = sig_to_id[sig]
            skipped += 1
            continue
        from .vault import blank_host  # noqa: PLC0415

        nh = blank_host()
        nh.update({k: v for k, v in h.items() if k in nh or k in ("tls",)})
        nh["rdp"] = {**blank_host()["rdp"], **(h.get("rdp") or {})}
        nh["db"] = {**blank_host()["db"], **(h.get("db") or {})}
        nh["id"] = _new_id()
        nh["key"] = key_map.get(h.get("key"))
        nh["group"] = gmap.get(h.get("group") or "", h.get("group") or "")
        id_map[h["id"]] = nh["id"]
        sig_to_id[sig] = nh["id"]
        vault.hosts.append(nh)
        new.append((nh, h.get("jump")))
        added += 1
    for nh, jump in new:
        nh["jump"] = id_map.get(jump) if jump else None
    vault.group_list()
    vault.save()
    return added, skipped
