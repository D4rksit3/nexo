"""RDP nativo dentro de Nexo, sin programas externos (aardwolf, Python puro).

Sin GTK: el motor corre su propio bucle asyncio en un hilo y entrega rectángulos ya
convertidos a BGRX (el formato de cairo RGB24) sobre un framebuffer compartido. La vista
(rdpview.py) solo dibuja ese framebuffer y le pasa teclado y mouse.
"""
import asyncio
import hashlib
import json
import os
import socket
import ssl
import struct
import threading

import sys

# Los paquetes del RDP nativo (aardwolf y sus dependencias) no vienen en Ubuntu: el .deb y el
# snap los traen en «vendor», junto a la carpeta del paquete nexo. Van al final de sys.path
# para que las librerías del sistema (cryptography, Pillow…) sigan teniendo prioridad.
_VENDOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor")
if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
    sys.path.append(_VENDOR)

try:
    from aardwolf.commons.iosettings import RDPIOSettings
    from aardwolf.commons.queuedata import RDPDATATYPE
    from aardwolf.commons.queuedata.constants import MOUSEBUTTON, VIDEO_FORMAT
    from aardwolf.commons.target import RDPTarget
    from aardwolf.connection import RDPConnection
    from aardwolf.extensions.RDPECLIP.channel import RDPECLIPChannel
    from aardwolf.extensions.RDPEDYC.channel import RDPEDYCChannel
    from aardwolf.protocol.fastpath.bitmap import TS_BITMAP_FLAG, TS_UPDATE_BITMAP_DATA
    from aardwolf.protocol.pdu.input.sync import TS_SYNC
    from aardwolf.utils.rectconvert import rectconvert
    from asyauth.common.constants import asyauthSecret
    from asyauth.common.credentials.ntlm import NTLMCredential
    from aardwolf.protocol.x224.constants import NEG_FLAGS, SUPP_PROTOCOLS
    from . import rcg
    IMPORT_ERROR = None
except Exception as e:  # noqa: BLE001
    IMPORT_ERROR = e


def available():
    return IMPORT_ERROR is None


# --- errores ---------------------------------------------------------------------------

# NTSTATUS que devuelve CredSSP (NLA) → código equivalente de FreeRDP, para reutilizar los
# mismos textos de conn.RDP_ERRORS en las dos implementaciones.
NTSTATUS = {
    0xC000006D: "ERRCONNECT_LOGON_FAILURE",
    0xC000006A: "ERRCONNECT_LOGON_FAILURE",        # contraseña incorrecta
    0xC0000064: "ERRCONNECT_LOGON_FAILURE",        # el usuario no existe
    0xC000005E: "ERRCONNECT_LOGON_FAILURE",        # no hay servidores de inicio de sesión
    0xC0000234: "ERRCONNECT_ACCOUNT_LOCKED_OUT",
    0xC0000072: "ERRCONNECT_ACCOUNT_DISABLED",
    0xC0000193: "ERRCONNECT_ACCOUNT_EXPIRED",
    0xC0000071: "ERRCONNECT_PASSWORD_EXPIRED",
    0xC0000224: "ERRCONNECT_PASSWORD_MUST_CHANGE",
    0xC000006E: "ERRCONNECT_ACCOUNT_RESTRICTION",
    0xC000006F: "ERRCONNECT_ACCOUNT_RESTRICTION",  # fuera del horario permitido
    0xC0000070: "ERRCONNECT_ACCOUNT_RESTRICTION",  # equipo no permitido
    0xC000015B: "ERRCONNECT_LOGON_TYPE_NOT_GRANTED",
}


def explain(exc):
    """Excepción de la conexión → (tipo, texto). tipo "auth" permite reintentar."""
    from . import conn  # textos compartidos con la ruta FreeRDP
    msg = str(exc)
    if type(exc).__name__ == "RcgError":
        return "fatal", "Remote Credential Guard: " + msg
    code = None
    if "Code:" in msg:
        try:
            code = NTSTATUS.get(int(msg.rsplit("Code:", 1)[1].split()[0], 16))
        except ValueError:
            code = None
    if code is None and isinstance(exc, (ConnectionRefusedError, socket.gaierror, TimeoutError,
                                         asyncio.TimeoutError, OSError)):
        code = ("ERRCONNECT_DNS_NAME_NOT_FOUND" if isinstance(exc, socket.gaierror)
                else "ERRCONNECT_CONNECT_FAILED")
    if code:
        for c, kind, text in conn.RDP_ERRORS:
            if c == code:
                return kind, text
    if "Autologon failed" in msg:
        return "auth", "El servidor no aceptó el inicio de sesión (usuario, contraseña o dominio)."
    return "fatal", msg or type(exc).__name__


# --- certificado (TOFU) ----------------------------------------------------------------
# Misma lógica que la versión Windows: se recuerda la huella SHA-256 del certificado TLS de
# cada host:puerto y se avisa si cambia.

def known_path():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "nexo", "rdp_known.json")


def _load_known():
    try:
        with open(known_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def remember(key, fp):
    data = _load_known()
    data[key] = fp
    path = known_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def _recv(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("El servidor RDP cerró la conexión")
        buf += chunk
    return buf


def server_cert(host, port, timeout=8):
    """Huella SHA-256 del certificado TLS del servidor, o None si solo habla RDP clásico."""
    neg = struct.pack("<BBHI", 0x01, 0x00, 8, 0x00000003)
    x224 = bytes([0xE0, 0, 0, 0, 0, 0]) + neg
    pkt = bytes([3, 0]) + struct.pack(">H", 4 + 1 + len(x224)) + bytes([len(x224)]) + x224
    with socket.create_connection((host, int(port)), timeout=timeout) as sock:
        sock.sendall(pkt)
        head = _recv(sock, 4)
        if head[0] != 3:
            raise ConnectionError("Ese puerto no responde como un servidor RDP")
        body = _recv(sock, struct.unpack(">H", head[2:4])[0] - 4)
        if len(body) < 2 or body[1] & 0xF0 != 0xD0:
            raise ConnectionError("Ese puerto no responde como un servidor RDP")
        if len(body) < 15:
            return None
        ntype, sel = body[7], struct.unpack("<I", body[11:15])[0]
        if ntype == 0x03 or sel == 0:
            return None
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        try:
            ctx.minimum_version = ssl.TLSVersion.TLSv1
            ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
        except (ValueError, ssl.SSLError):
            pass
        with ctx.wrap_socket(sock, server_hostname=None) as tls:
            der = tls.getpeercert(binary_form=True)
    d = hashlib.sha256(der).hexdigest().upper()
    return ":".join(d[i:i + 2] for i in range(0, len(d), 2))


def trust_check(key, host, port, accept=None):
    """(ok, huella, anterior). ok=False solo si la huella cambió y no se aceptó."""
    fp = server_cert(host, port)
    if fp is None:
        return True, None, None
    old = _load_known().get(key)
    if old == fp:
        return True, fp, old
    if old is None or accept == fp:
        remember(key, fp)
        return True, fp, old
    return False, fp, old


# --- teclado ---------------------------------------------------------------------------

# Identificadores de distribución de Windows (KLID) para las distribuciones xkb comunes.
KLID = {"latam": 0x080A, "es": 0x040A, "us": 0x0409, "gb": 0x0809, "br": 0x0416,
        "pt": 0x0816, "fr": 0x040C, "de": 0x0407, "it": 0x0410}


def keyboard_layout():
    """KLID de la distribución de teclado actual (la primera de GNOME), o es-LA por defecto."""
    try:
        from gi.repository import Gio
        src = Gio.Settings.new("org.gnome.desktop.input-sources").get_value("sources").unpack()
        for kind, name in src:
            if kind == "xkb":
                return KLID.get(name.split("+")[0], 0x0409)
    except Exception:  # noqa: BLE001
        pass
    return 0x080A


# --- motor -----------------------------------------------------------------------------

class RdpEngine:
    """Una conexión RDP. Los callbacks se llaman desde el hilo del motor:

    on_resize(w, h)            el framebuffer cambió de tamaño (ya está creado)
    on_damage(x, y, w, h)      se pintó un rectángulo nuevo
    on_connected()             inicio de sesión aceptado
    on_clipboard(text)         el servidor copió texto
    on_closed(kind, text)      terminó; kind None si fue normal, "auth" o "fatal" si falló
    """

    def __init__(self, host, port, user, domain, password, width, height, *,
                 clipboard=True, share_home=None, layout=None, callbacks=None,
                 remote_guard=None):
        if IMPORT_ERROR is not None:
            raise RuntimeError(f"El motor RDP no está disponible: {IMPORT_ERROR}")
        self.host, self.port = host, int(port)
        self.user, self.domain, self.password = user or "", domain or "", password or ""
        self.width, self.height = max(200, int(width)) & ~1, max(200, int(height)) & ~1
        self.clipboard = clipboard
        self.share_home = share_home
        self.layout = layout or keyboard_layout()
        self.cb = callbacks or {}
        # Remote Credential Guard: dict con server (nombre completo), realm, kdc y, para pedir
        # los tickets, password o ccache. Ver nexo/rcg.py.
        self.remote_guard = remote_guard
        self.lock = threading.Lock()
        self.fb = None              # bytearray BGRX de width*height*4
        self.stride = 0
        self.connected = False
        self.closed = False
        self._loop = None
        self._conn = None
        self._thread = None
        self._last_clip_remote = None

    # -- ciclo de vida
    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="nexo-rdp")
        self._thread.start()

    def stop(self):
        loop = self._loop
        if loop is not None and not loop.is_closed():
            try:
                asyncio.run_coroutine_threadsafe(self._terminate(), loop)
            except RuntimeError:
                pass

    def _emit(self, name, *args):
        fn = self.cb.get(name)
        if fn:
            try:
                fn(*args)
            except Exception:  # noqa: BLE001
                pass

    def _run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._main())
        finally:
            try:
                self._loop.close()
            except Exception:  # noqa: BLE001
                pass

    def _settings(self):
        s = RDPIOSettings()
        s.video_width, s.video_height = self.width, self.height
        s.video_bpp_min, s.video_bpp_max = 15, 32
        s.video_bpp_supported = [15, 16, 24, 32]
        s.video_out_format = VIDEO_FORMAT.PIL
        s.keyboard_layout = self.layout
        s.clipboard_use_pyperclip = False
        s.channels = [RDPEDYCChannel] + ([RDPECLIPChannel] if self.clipboard else [])
        if self.share_home:
            try:
                from aardwolf.extensions.RDPEFS.providers.filesystem import FilesystemDriveProvider
                s.drives = [FilesystemDriveProvider("home", self.share_home, label="Nexo")]
            except Exception:  # noqa: BLE001
                s.drives = []
        return s

    async def _main(self):
        kind, text = None, None
        try:
            settings = self._settings()
            target = RDPTarget(ip=self.host, port=self.port, hostname=self.host, timeout=10,
                               domain=self.domain or None, autologon=True,
                               autologon_confirm=False)
            cred = NTLMCredential(secret=self.password, username=self.user,
                                  domain=self.domain or "", stype=asyauthSecret.PASSWORD)
            auth = None
            if self.remote_guard:
                auth = await self._remote_guard_auth()
                settings.vchannels[rcg.RDPEAR_CHANNEL] = rcg.make_channel(auth)
            self._conn = RDPConnection(target, cred, settings)
            if auth is not None:
                # Kerberos en CredSSP + TSRemoteGuardCreds, y la marca que le pide al servidor
                # el modo de autenticación redirigida. Sin RDP clásico: exige NLA.
                self._conn.authapi = auth
                self._conn.client_x224_flags = NEG_FLAGS.REDIRECTED_AUTHENTICATION_MODE_REQUIRED
                self._conn.client_x224_supported_protocols = (
                    SUPP_PROTOCOLS.SSL | SUPP_PROTOCOLS.HYBRID | SUPP_PROTOCOLS.HYBRID_EX)
            self._new_fb(self.width, self.height)
            _, err = await asyncio.wait_for(self._conn.connect(), 45)
            if err is not None:
                raise err
            self.connected = True
            self._emit("on_connected")
            await self._conn.send_focus_in()
            await asyncio.gather(self._read_out(), self._read_slowpath(),
                                 return_exceptions=True)
        except asyncio.CancelledError:
            pass
        except Exception as e:  # noqa: BLE001
            if not self.closed:
                kind, text = explain(e)
        finally:
            self.closed = True
            try:
                if self._conn is not None:
                    await self._conn.terminate()
            except Exception:  # noqa: BLE001
                pass
            if kind is None and not self.connected and text is None:
                kind, text = "fatal", "La conexión terminó antes de mostrar el escritorio."
            self._emit("on_closed", kind, text)

    async def _remote_guard_auth(self):
        g = self.remote_guard
        tickets = await asyncio.wait_for(rcg.get_tickets(
            self.user, g["realm"], g["kdc"], g["server"],
            password=g.get("password") or None, ccache=g.get("ccache")), 30)
        return rcg.RemoteGuardAuth(tickets)

    async def _terminate(self):
        self.closed = True
        if self._conn is not None:
            try:
                await self._conn.terminate()
            except Exception:  # noqa: BLE001
                pass

    # -- video
    def _new_fb(self, w, h):
        with self.lock:
            self.width, self.height = w, h
            self.stride = w * 4
            self.fb = bytearray(self.stride * h)
        self._emit("on_resize", w, h)

    def _blit(self, x, y, img):
        """Copia una imagen PIL (RGBA) al framebuffer BGRX."""
        w, h = img.size
        if x >= self.width or y >= self.height:
            return
        cw, ch = min(w, self.width - x), min(h, self.height - y)
        if cw <= 0 or ch <= 0:
            return
        if (cw, ch) != (w, h):
            img = img.crop((0, 0, cw, ch))
        if img.mode == "RGBA":
            data = img.tobytes("raw", "BGRA")      # cairo RGB24 ignora el 4.º byte
        else:
            data = (img if img.mode == "RGB" else img.convert("RGB")).tobytes("raw", "BGRX")
        row = cw * 4
        with self.lock:
            fb, stride = self.fb, self.stride
            off = y * stride + x * 4
            for r in range(ch):
                fb[off:off + row] = data[r * row:(r + 1) * row]
                off += stride
        self._emit("on_damage", x, y, cw, ch)

    async def _read_out(self):
        q = self._conn.ext_out_queue
        while not self.closed:
            data = await q.get()
            if data is None:
                break
            t = getattr(data, "type", None)
            if t == RDPDATATYPE.VIDEO:
                img = data.data
                if img is not None:
                    if img.size != (data.width, data.height):   # relleno del bitmap
                        img = img.crop((0, 0, data.width, data.height))
                    self._blit(data.x, data.y, img)
            elif t == RDPDATATYPE.CLIPBOARD_DATA_TXT:
                text = getattr(data, "data", None)
                if isinstance(text, str) and text != self._last_clip_remote:
                    self._last_clip_remote = text
                    self._emit("on_clipboard", text)
        await self._terminate()

    async def _read_slowpath(self):
        """Algunos servidores (xrdp, Windows antiguos) mandan los bitmaps por el camino lento,
        que aardwolf deja sin procesar en la cola del canal MCS. Aquí se dibujan."""
        mcs = self._conn._RDPConnection__joined_channels.get("MCS")
        if mcs is None:
            return
        q = mcs.out_queue
        while not self.closed:
            data, _ = await q.get()
            if not data:
                continue
            try:
                off = 0 if int.from_bytes(data[:2], "little") == len(data) else 4
                d = data[off:]
                if len(d) < 22 or (int.from_bytes(d[2:4], "little") & 0x0F) != 7:  # DATAPDU
                    continue
                if d[14] != 0x02:                                                 # UPDATE
                    continue
                if int.from_bytes(d[18:20], "little") != 0x0001:                  # BITMAP
                    continue
                upd = TS_UPDATE_BITMAP_DATA.from_bytes(d[18:])
                for r in upd.rectangles:
                    w = r.destRight - r.destLeft + 1
                    h = r.destBottom - r.destTop + 1
                    img = rectconvert(r.width, r.height, r.bitsPerPixel,
                                      TS_BITMAP_FLAG.BITMAP_COMPRESSION in r.flags, r.bitmapDataStream)
                    if (r.width, r.height) != (w, h):
                        img = img.crop((0, 0, w, h))
                    self._blit(r.destLeft, r.destTop, img)
            except Exception:  # noqa: BLE001
                continue

    # -- entrada (se llaman desde el hilo de GTK)
    def _send(self, coro_fn, *args):
        if not self.connected or self.closed or self._loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(coro_fn(*args), self._loop)
        except RuntimeError:
            pass

    def key(self, scancode, extended, down):
        self._send(self._conn.send_key_scancode, scancode, down, extended)

    def unicode_char(self, ch, down):
        self._send(self._conn.send_key_char, ch, down)

    def mouse(self, button, x, y, down):
        btn = {0: MOUSEBUTTON.MOUSEBUTTON_HOVER, 1: MOUSEBUTTON.MOUSEBUTTON_LEFT,
               2: MOUSEBUTTON.MOUSEBUTTON_MIDDLE, 3: MOUSEBUTTON.MOUSEBUTTON_RIGHT}.get(button)
        if btn is not None:
            self._send(self._conn.send_mouse, btn, int(x), int(y), down)

    def wheel(self, x, y, up, steps=120):
        btn = MOUSEBUTTON.MOUSEBUTTON_WHEEL_UP if up else MOUSEBUTTON.MOUSEBUTTON_WHEEL_DOWN
        # En la rueda negativa el valor va en complemento a dos de 9 bits.
        val = steps if up else (0x200 - steps) & 0x1FF
        self._send(self._conn.send_mouse, btn, int(x), int(y), False, val)

    def focus_in(self, caps=False, num=False, scroll=False):
        flags = TS_SYNC(0)
        if caps:
            flags |= TS_SYNC.CAPS_LOCK
        if num:
            flags |= TS_SYNC.NUM_LOCK
        if scroll:
            flags |= TS_SYNC.SCROLL_LOCK
        self._send(self._conn.send_focus_in, flags)

    def ctrl_alt_del(self):
        async def seq():
            for sc, ext in ((0x1D, False), (0x38, False), (0x53, True)):
                await self._conn.send_key_scancode(sc, True, ext)
            for sc, ext in ((0x53, True), (0x38, False), (0x1D, False)):
                await self._conn.send_key_scancode(sc, False, ext)
        self._send(seq)

    def set_clipboard(self, text):
        if not self.clipboard or not text or text == self._last_clip_remote:
            return
        self._send(self._conn.set_current_clipboard_text, text)
