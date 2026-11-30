"""Prueba del núcleo de Nexo para Windows sin ventana (sirve en Windows y en Linux).

Comprueba: bóveda nueva y desbloqueo, puente WebSocket con token, shell local
(ConPTY en Windows / pty en Linux) que ejecuta un comando, cambio de tamaño y
portapapeles. Sale con código 1 si algo falla.

    python win/tests/smoke_backend.py
"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="nexo-smoke-")
os.environ["XDG_DATA_HOME"] = TMP       # bóveda de prueba, nunca la real
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["APPDATA"] = TMP

from nexo_win import IS_WINDOWS, setup_paths  # noqa: E402

setup_paths()
from websockets.sync.client import connect  # noqa: E402

from nexo_win import clipboard  # noqa: E402
from nexo_win.api import Api  # noqa: E402
from nexo_win.bridge import Bridge  # noqa: E402

failures = []


def check(name, ok, extra=""):
    print(("OK   " if ok else "FALLA"), name, extra, flush=True)
    if not ok:
        failures.append(name)


def read_until(ws, needle, timeout=20):
    out = b""
    end = time.time() + timeout
    while time.time() < end:
        try:
            msg = ws.recv(timeout=max(0.1, end - time.time()))
        except TimeoutError:
            break
        if isinstance(msg, bytes):
            out += msg
            if needle.encode() in out:
                return True, out
    return False, out


api = Api()
api._bridge = Bridge(api._sessions)
check("bóveda nueva", api.create_vault("clave-de-prueba", "clave-de-prueba")["ok"])
check("contraseña incorrecta rechazada", not api.unlock("otra")["ok"])
check("desbloqueo", api.unlock("clave-de-prueba")["ok"])
info = api.info()
check("info", info["unlocked"] and info["vault_exists"], info["local_shell"])

r = api.open_local(100, 30)
check("abre shell local", r["ok"], r.get("title", ""))
bad = r["ws"].replace("?t=", "?t=x")
try:
    with connect(bad) as w:
        w.recv(timeout=3)
    check("puente rechaza token falso", False)
except Exception:  # noqa: BLE001
    check("puente rechaza token falso", True)

with connect(r["ws"]) as ws:
    ws.send(json.dumps({"t": "resize", "cols": 100, "rows": 30}))
    time.sleep(2.0 if IS_WINDOWS else 0.8)
    cmd = 'Write-Output ("NEXO-" + (6*7))\r' if IS_WINDOWS else "echo NEXO-$((6*7))\r"
    ws.send(cmd.encode())
    ok, out = read_until(ws, "NEXO-42")
    check("el shell ejecuta un comando", ok, "" if ok else repr(out[-300:]))
    size_cmd = "Write-Output ('SIZE-' + $Host.UI.RawUI.WindowSize.Width)\r" if IS_WINDOWS else "echo SIZE-$(tput cols)\r"
    ws.send(json.dumps({"t": "resize", "cols": 91, "rows": 25}))
    time.sleep(0.8)
    ws.send(size_cmd.encode())
    ok, out = read_until(ws, "SIZE-91")
    check("cambio de tamaño llega al shell", ok, "" if ok else repr(out[-300:]))

api.close_session(r["sid"])
check("cierra la sesión", r["sid"] not in api._sessions)

if IS_WINDOWS or os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"):
    marker = "nexo-portapapeles-ñ-42"
    set_ok = clipboard.set_text(marker)
    got = clipboard.get_text()
    if os.environ.get("CI") and not (set_ok and got == marker):
        print("AVISO portapapeles no disponible en este equipo de CI:", repr(got))
    else:
        check("portapapeles ida y vuelta", set_ok and got == marker, repr(got))

# --- importar de otras apps / exportar .nexo (sin ventana: el selector de archivos se simula) ---
class _FakeWindow:
    answer = None

    def create_file_dialog(self, *a, **kw):
        return self.answer


api._window = _FakeWindow()
IMP = os.path.join(TMP, "imp")
os.makedirs(IMP)
if IS_WINDOWS:
    import winreg  # noqa: E402

    kp = r"Software\SimonTatham\PuTTY\Sessions\Prueba%20Nexo"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, kp) as k:
        winreg.SetValueEx(k, "HostName", 0, winreg.REG_SZ, "deploy@203.0.113.77")
        winreg.SetValueEx(k, "PortNumber", 0, winreg.REG_DWORD, 2222)
        winreg.SetValueEx(k, "Protocol", 0, winreg.REG_SZ, "ssh")
    try:
        check("detecta PuTTY en el registro", "putty" in api.import_sources()["detected"])
        r = api.import_connections("putty")
        h = next((x for x in api._vault.hosts if x["host"] == "203.0.113.77"), None)
        check("importa PuTTY del registro", r.get("ok") and h and h["user"] == "deploy" and h["port"] == 2222
              and h["name"] == "Prueba Nexo" and h["group"] == "PuTTY", repr(r))
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, kp)
moba = os.path.join(IMP, "s.mxtsessions")
with open(moba, "w", encoding="cp1252") as f:
    f.write("[Bookmarks_1]\nSubRep=Clientes\\ACME\nImgNum=41\n"
            "web=#109#0%10.20.0.1%22%root%%#MobaFont%10#0# #-1\n"
            "escritorio=#91#4%10.20.0.2%3389%ACME\\admin%0#MobaFont%10#0# #-1\n")
api._window.answer = (moba,)
r = api.import_connections("file")
check("importa MobaXterm (adivina el formato)", r.get("ok") and r["added"] == 2 and r["source"] == "MobaXterm", repr(r))
w = next((x for x in api._vault.hosts if x["host"] == "10.20.0.2"), {})
check("MobaXterm: RDP con dominio y carpetas", w.get("protocol") == "rdp" and w["rdp"]["domain"] == "ACME"
      and api._vault.group_path(w["group"]) == "MobaXterm / Clientes / ACME", repr(w))
out = os.path.join(IMP, "todo")
api._window.answer = out
check("exportar sin contraseña con secretos se rechaza", not api.export_connections(None, True, None)["ok"])
r = api.export_connections(None, True, "exporta-123")
check("exporta .nexo cifrado", r.get("ok") and os.path.exists(out + ".nexo")
      and json.load(open(out + ".nexo"))["encrypted"], repr(r))
n_before = len(api._vault.hosts)
api._vault.data["hosts"], api._vault.data["groups"] = [], []
api._window.answer = [out + ".nexo"]
r = api.import_connections("nexo")
check(".nexo pide contraseña", r.get("need_password") and not r.get("wrong"), repr(r))
r = api.import_connections_password("mala-clave")
check(".nexo contraseña mala", r.get("need_password") and r.get("wrong"), repr(r))
r = api.import_connections_password("exporta-123")
check(".nexo restaura todo", r.get("ok") and len(api._vault.hosts) == n_before
      and any(x["host"] == "10.20.0.2" for x in api._vault.hosts), repr(r))

api.lock()
check("bloqueo", not api.info()["unlocked"])
api._bridge.shutdown()
import shutil  # noqa: E402

shutil.rmtree(TMP, ignore_errors=True)
print("RESUMEN:", "todo bien" if not failures else f"{len(failures)} fallas: {failures}")
sys.exit(1 if failures else 0)
