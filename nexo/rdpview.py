"""Pestaña de escritorio remoto dentro de Nexo (RDP nativo, sin ventanas externas)."""
import os
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
import cairo  # noqa: E402
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import conn  # noqa: E402
from . import dialogs as D  # noqa: E402
from . import icons as I  # noqa: E402
from . import rdpnative as R  # noqa: E402

# keycode evdev (hardware_keycode - 8) → (scancode RDP, extendida). Los códigos 1..88
# coinciden con el scancode del teclado PC; el resto se traduce aquí.
EVDEV_EXT = {
    96: (0x1C, True),   # Enter del teclado numérico
    97: (0x1D, True),   # Ctrl derecho
    98: (0x35, True),   # / numérico
    99: (0x37, True),   # Impr Pant
    100: (0x38, True),  # Alt Gr
    102: (0x47, True), 103: (0x48, True), 104: (0x49, True),   # Inicio, ↑, RePág
    105: (0x4B, True), 106: (0x4D, True),                       # ←, →
    107: (0x4F, True), 108: (0x50, True), 109: (0x51, True),   # Fin, ↓, AvPág
    110: (0x52, True), 111: (0x53, True),                       # Insert, Supr
    125: (0x5B, True), 126: (0x5C, True), 127: (0x5D, True),   # Windows izq/der, Menú
    89: (0x73, False), 124: (0x7D, False),                      # teclas ABNT / japonesas
}


def scancode(hw_keycode):
    code = hw_keycode - 8
    if 1 <= code <= 88:
        return code, False
    return EVDEV_EXT.get(code, (None, False))


class RdpTab(Gtk.Box):
    """Una sesión RDP en una pestaña. `host` ya trae usuario, dominio y contraseña resueltos;
    `pending_creds` se guardan en la bóveda solo si el servidor acepta el inicio de sesión."""

    def __init__(self, app, host, pending_creds=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.app = app
        self.host = host
        self.title = host["name"]
        self.pending_creds = pending_creds
        self.engine = None
        self.tunnel = None
        self.alive = False
        self.connecting = False
        self.closed = False
        self.surface = None
        self.scale, self.ox, self.oy = 1.0, 0, 0
        self.pressed = set()
        self._motion = None
        self._motion_id = None
        self._redraw_id = None
        self._scroll_acc = 0.0
        self._clip_sig = None
        self._clip_from_remote = None
        self._key_sigs = []
        self._fullscreen = False
        self._started = False
        self._refit_id = None
        self._gen = 0
        opts = host.get("rdp") or {}
        self.opts = opts

        # --- barra
        bar = Gtk.Box(spacing=6)
        bar.get_style_context().add_class("enlace-toolbar")
        bar.set_border_width(6)
        self.bar = bar
        badge = Gtk.Label(label="RDP")
        badge.get_style_context().add_class("enlace-badge")
        bar.pack_start(badge, False, False, 4)
        who = host.get("user") or ""
        if opts.get("domain") and who and "\\" not in who and "@" not in who:
            who = f"{opts['domain']}\\{who}"
        self.info = Gtk.Label(label=f"{who + ' @ ' if who else ''}{host.get('host')}", xalign=0)
        self.info.get_style_context().add_class("nx-mono-sub")
        bar.pack_start(self.info, False, False, 4)

        def btn(icon, tip, cb, text=None):
            b = Gtk.Button()
            b.set_can_focus(False)
            box = Gtk.Box(spacing=6)
            box.pack_start(I.ui_image(icon, 14), False, False, 0)
            if text:
                box.pack_start(Gtk.Label(label=text), False, False, 0)
            b.add(box)
            b.set_tooltip_text(tip)
            b.connect("clicked", lambda *_: cb())
            bar.pack_end(b, False, False, 0)
            return b

        btn("power", "Desconectar", lambda: self.app.close_tab(self))
        self.b_full = btn("fullscreen", "Pantalla completa (Ctrl+Alt+Enter)", self.toggle_fullscreen)
        self.b_cad = btn("keyboard", "Enviar Ctrl+Alt+Supr", self._ctrl_alt_del, "Ctrl+Alt+Supr")
        self.pack_start(bar, False, False, 0)

        # --- escritorio
        self.da = Gtk.DrawingArea()
        self.da.set_can_focus(True)
        self.da.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK
                           | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.SCROLL_MASK
                           | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.KEY_PRESS_MASK
                           | Gdk.EventMask.KEY_RELEASE_MASK | Gdk.EventMask.FOCUS_CHANGE_MASK)
        self.da.connect("draw", self._draw)
        self.da.connect("size-allocate", self._on_alloc)
        self.da.connect("motion-notify-event", self._on_motion)
        self.da.connect("button-press-event", self._on_button, True)
        self.da.connect("button-release-event", self._on_button, False)
        self.da.connect("scroll-event", self._on_scroll)
        self.da.connect("focus-in-event", self._on_focus_in)
        self.da.connect("focus-out-event", self._on_focus_out)
        self.da.connect("realize", self._on_realize)

        # --- estado (conectando / error)
        self.status = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                              halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.status.get_style_context().add_class("nx-rdp-status")
        self.spinner = Gtk.Spinner()
        self.status_title = Gtk.Label(xalign=0.5)
        self.status_title.get_style_context().add_class("nx-rdp-title")
        self.status_text = Gtk.Label(xalign=0.5, wrap=True, max_width_chars=60, selectable=True)
        self.status_btns = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        for w in (self.spinner, self.status_title, self.status_text, self.status_btns):
            self.status.pack_start(w, False, False, 0)

        ov = Gtk.Overlay()
        ov.add(self.da)
        ov.add_overlay(self.status)
        self.pack_start(ov, True, True, 0)
        self.show_all()
        self._set_status("Conectando…", f"Escritorio remoto de {host.get('host')}", busy=True)

    # --- conexión ------------------------------------------------------------------
    def _on_alloc(self, *_):
        if not self._started:
            self._started = True
            GLib.idle_add(self._start)
            return
        # «Ajustar a la ventana»: si la ventana cambia de tamaño se reconecta al tamaño
        # nuevo (Windows retoma la misma sesión) en vez de dejar franjas negras a los lados.
        self._schedule_refit(900)

    def _schedule_refit(self, delay):
        if self.closed or (self.opts.get("resolution") or "auto") != "auto":
            return
        if self._refit_id:
            GLib.source_remove(self._refit_id)
        self._refit_id = GLib.timeout_add(delay, self._refit)

    def _target_size(self):
        res = self.opts.get("resolution") or "auto"
        if res != "auto":
            try:
                w, h = (int(v) for v in res.lower().split("x"))
                return w, h
            except ValueError:
                pass
        a = self.da.get_allocation()
        w, h = a.width, a.height
        if w < 400 or h < 300:
            w, h = 1280, 800
        return w, h

    def _start(self):
        if self.closed:
            return False
        self._set_status("Conectando…", f"Escritorio remoto de {self.host.get('host')}", busy=True)
        threading.Thread(target=self._prepare, daemon=True).start()
        return False

    def _prepare(self, accept=None):
        """Hilo: túnel por salto (si hay) y verificación del certificado."""
        h = self.host
        target_host, target_port = h["host"], int(h.get("port") or 3389)
        try:
            if h.get("jump") and self.tunnel is None:
                jump = self.app.vault.host(h["jump"])
                if not jump:
                    raise conn.ConnError("El host de salto ya no existe")
                lport = conn.free_port()
                fw = {"type": "L", "bind": "127.0.0.1", "port": lport,
                      "dest_host": target_host, "dest_port": target_port}
                self.tunnel = conn.Tunnel(self.app.builder, jump, [fw])
                self.tunnel.start()
                if not conn.wait_port(lport, timeout=20, proc=self.tunnel.proc):
                    raise conn.ConnError("No se pudo abrir el túnel por el salto: "
                                         + (self.tunnel.error or ""))
                self._via = ("127.0.0.1", lport)
            elif not h.get("jump"):
                self._via = (target_host, target_port)
            key = f"{target_host}:{target_port}"
            ok, fp, old = R.trust_check(key, *self._via, accept=accept)
            if not ok:
                GLib.idle_add(self._cert_changed, fp, old)
                return
            GLib.idle_add(self._launch)
        except Exception as e:  # noqa: BLE001
            kind, text = R.explain(e) if not isinstance(e, conn.ConnError) else ("fatal", str(e))
            GLib.idle_add(self._closed, kind, text)

    def _cert_changed(self, fp, old):
        if self.closed:
            return False
        msg = (f"El certificado de {self.host.get('host')} cambió desde la última conexión.\n\n"
               f"Antes: {old}\nAhora: {fp}\n\nPuede ser una reinstalación o renovación del "
               "servidor, o alguien interceptando la conexión. Confírmalo con quien lo administra.")
        if D.confirm(self.app.win, "El servidor RDP presenta otro certificado", msg,
                     ok="Confiar y conectar", destructive=True):
            threading.Thread(target=self._prepare, kwargs={"accept": fp}, daemon=True).start()
        else:
            self._closed("fatal", "Conexión cancelada: el certificado no coincide con el recordado.")
        return False

    def _launch(self):
        if self.closed:
            return False
        w, h = self._target_size()
        self._req_size = (w, h)   # lo pedido; el servidor puede ajustarlo
        o = self.opts
        user, domain = self.host.get("user") or "", o.get("domain") or ""
        if "\\" in user and not domain:
            domain, user = user.split("\\", 1)
        share = None
        if o.get("share_home"):
            share = conn.REAL_HOME
        self._gen += 1
        gen = self._gen

        def ui(fn, *a):
            # Avisos de un motor anterior (tras reconectar) se descartan.
            GLib.idle_add(lambda: (fn(*a) if gen == self._gen else None, False)[1])

        cb = {
            "on_resize": lambda *_: ui(self._on_resize),
            "on_damage": lambda *_: self._schedule_redraw(),
            "on_connected": lambda: ui(self._on_connected),
            "on_clipboard": lambda t: ui(self._on_remote_clip, t),
            "on_closed": lambda k, t: ui(self._closed, k, t),
        }
        guard = None
        if o.get("remote_guard"):
            # El nombre real del servidor (aunque se llegue por un túnel) es el del ticket.
            server = str(self.host.get("host") or "").strip()
            realm = R.rcg.realm_for(user, domain, server)
            guard = {"server": server, "realm": realm, "kdc": o.get("kdc") or realm.lower(),
                     "password": self.host.get("password") or "",
                     "ccache": R.rcg.default_ccache()}
        self.engine = R.RdpEngine(self._via[0], self._via[1], user, domain,
                                  self.host.get("password") or "", w, h,
                                  clipboard=o.get("clipboard", True), share_home=share, callbacks=cb,
                                  remote_guard=guard)
        self.engine.start()
        return False

    def _on_connected(self):
        if self.closed:
            return False
        self.alive = True
        self.connecting = False
        self.status.hide()
        self.app.tab_state_changed(self)
        self.da.grab_focus()
        self._schedule_refit(400)   # por si la ventana cambió mientras conectaba
        if self.pending_creds:
            self.app.save_rdp_creds(self.host["id"], self.pending_creds)
            self.pending_creds = None
        if self.opts.get("clipboard", True):
            cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            self._clip_sig = cb.connect("owner-change", self._on_local_clip)
            self._on_local_clip(cb)
        if self.opts.get("fullscreen") and not self._fullscreen:
            self.toggle_fullscreen()
        return False

    def _closed(self, kind, text):
        was_alive = self.alive
        self.alive = False
        self._release_all()
        if self.closed:
            return False
        self.app.tab_state_changed(self)
        if self._fullscreen:
            self.toggle_fullscreen()
        if kind is None:
            self._set_status("Sesión terminada",
                             "El servidor cerró la sesión." if was_alive else "",
                             retry=True)
        else:
            title = ("No se pudo iniciar sesión" if kind == "auth"
                     else "Se perdió la conexión" if was_alive else "No se pudo conectar")
            self._set_status(title, text or "", retry=True, creds=(kind == "auth"), error=True)
        self.engine = None
        return False

    def reconnect(self, creds=None):
        if creds:
            self.host["user"] = creds["user"]
            self.host["password"] = creds["password"]
            self.host.setdefault("rdp", {})["domain"] = creds["domain"]
            self.opts = self.host["rdp"]
            self.pending_creds = creds if creds.get("save") else None
            who = creds["user"] if not creds["domain"] else f"{creds['domain']}\\{creds['user']}"
            self.info.set_text(f"{who} @ {self.host.get('host')}")
        self._gen += 1                      # lo que avise el motor viejo ya no cuenta
        if self.engine is not None:
            self.engine.stop()
            self.engine = None
        self.alive = False
        self._release_all()
        if self._clip_sig is not None:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).disconnect(self._clip_sig)
            self._clip_sig = None
        self.surface = None
        self.da.queue_draw()
        self._start()

    def _change_creds(self):
        creds = D.rdp_credentials_dialog(self.app.win, self.host, self.status_text.get_text())
        if creds:
            self.reconnect(creds)

    def _set_status(self, title, text, busy=False, retry=False, creds=False, error=False):
        self.connecting = busy
        if getattr(self, "tab_label", None) is not None:
            self.app.tab_state_changed(self)
        self.status_title.set_text(title)
        self.status_text.set_text(text)
        self.status_text.set_visible(bool(text))
        ctx = self.status_title.get_style_context()
        (ctx.add_class if error else ctx.remove_class)("nx-rdp-error")
        if busy:
            self.spinner.start()
            self.spinner.show()
        else:
            self.spinner.stop()
            self.spinner.hide()
        for c in self.status_btns.get_children():
            c.destroy()
        if creds:
            b = Gtk.Button(label="Cambiar credenciales")
            b.get_style_context().add_class("suggested-action")
            b.connect("clicked", lambda *_: self._change_creds())
            self.status_btns.pack_start(b, False, False, 0)
        if retry:
            b = Gtk.Button(label="Reconectar")
            if not creds:
                b.get_style_context().add_class("suggested-action")
            b.connect("clicked", lambda *_: self.reconnect())
            self.status_btns.pack_start(b, False, False, 0)
            b = Gtk.Button(label="Cerrar pestaña")
            b.connect("clicked", lambda *_: self.app.close_tab(self))
            self.status_btns.pack_start(b, False, False, 0)
        self.status_btns.show_all()
        self.status.show()

    # --- dibujo ----------------------------------------------------------------------
    def _on_resize(self):
        e = self.engine
        if e is None or e.fb is None:
            return False
        with e.lock:
            self.surface = cairo.ImageSurface.create_for_data(e.fb, cairo.FORMAT_RGB24,
                                                              e.width, e.height, e.stride)
        self.da.queue_draw()
        return False

    def _schedule_redraw(self):
        if self._redraw_id is None:
            self._redraw_id = GLib.timeout_add(16, self._redraw)

    def _redraw(self):
        self._redraw_id = None
        self.da.queue_draw()
        return False

    def _geometry(self):
        e = self.engine
        a = self.da.get_allocation()
        if e is None or not e.width:
            return 1.0, 0, 0
        s = min(a.width / e.width, a.height / e.height)
        if 0.985 < s < 1.015:
            s = 1.0
        return s, (a.width - e.width * s) / 2, (a.height - e.height * s) / 2

    def _draw(self, _w, cr):
        cr.set_source_rgb(0.04, 0.05, 0.06)
        cr.paint()
        e = self.engine
        if self.surface is None or e is None:
            return False
        self.scale, self.ox, self.oy = self._geometry()
        cr.translate(self.ox, self.oy)
        cr.scale(self.scale, self.scale)
        with e.lock:
            self.surface.mark_dirty()
            cr.set_source_surface(self.surface, 0, 0)
            if self.scale != 1.0:
                cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.rectangle(0, 0, e.width, e.height)
            cr.fill()
        return False

    # --- mouse -----------------------------------------------------------------------
    def _remote_xy(self, x, y):
        e = self.engine
        rx = int((x - self.ox) / self.scale)
        ry = int((y - self.oy) / self.scale)
        return max(0, min(e.width - 1, rx)), max(0, min(e.height - 1, ry))

    def _on_motion(self, _w, ev):
        if not self.alive:
            return False
        self._motion = (ev.x, ev.y)
        if self._motion_id is None:
            self._motion_id = GLib.timeout_add(12, self._flush_motion)
        return True

    def _flush_motion(self):
        self._motion_id = None
        if self._motion and self.alive:
            self.engine.mouse(0, *self._remote_xy(*self._motion), False)
        return False

    def _on_button(self, _w, ev, down):
        if ev.type in (Gdk.EventType._2BUTTON_PRESS, Gdk.EventType._3BUTTON_PRESS):
            return True          # el servidor arma el doble clic con las pulsaciones sueltas
        self.da.grab_focus()
        if not self.alive:
            return False
        btn = {1: 1, 2: 2, 3: 3}.get(ev.button)
        if btn:
            self.engine.mouse(btn, *self._remote_xy(ev.x, ev.y), down)
        return True

    def _on_scroll(self, _w, ev):
        if not self.alive:
            return False
        x, y = self._remote_xy(ev.x, ev.y)
        if ev.direction == Gdk.ScrollDirection.UP:
            self.engine.wheel(x, y, True)
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            self.engine.wheel(x, y, False)
        elif ev.direction == Gdk.ScrollDirection.SMOOTH:
            ok, _dx, dy = ev.get_scroll_deltas()
            if ok:
                self._scroll_acc += dy
                while abs(self._scroll_acc) >= 1:
                    self.engine.wheel(x, y, self._scroll_acc < 0)
                    self._scroll_acc -= 1 if self._scroll_acc > 0 else -1
        return True

    # --- teclado ---------------------------------------------------------------------
    def _on_realize(self, *_):
        top = self.get_toplevel()
        if isinstance(top, Gtk.Window) and not self._key_sigs:
            # En la ventana, antes que los atajos de Nexo: con el escritorio enfocado,
            # Ctrl+K, Ctrl+L, F9… van al servidor remoto.
            self._key_sigs = [(top, top.connect("key-press-event", self._on_key, True)),
                              (top, top.connect("key-release-event", self._on_key, False))]

    def _on_key(self, _win, ev, down):
        if not self.da.has_focus() or not self.get_mapped():
            return False
        mods = ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK)
        if down and ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and \
                mods == (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
            self.toggle_fullscreen()
            return True
        if not self.alive:
            return True
        sc, ext = scancode(ev.hardware_keycode)
        if sc is not None:
            if down:
                self.pressed.add((sc, ext))
            else:
                self.pressed.discard((sc, ext))
            self.engine.key(sc, ext, down)
        else:
            ch = Gdk.keyval_to_unicode(ev.keyval)
            if ch:
                self.engine.unicode_char(ch, down)
        return True

    def _release_all(self):
        if self.engine is not None and self.alive:
            for sc, ext in list(self.pressed):
                self.engine.key(sc, ext, False)
        self.pressed.clear()

    def _on_focus_in(self, *_):
        if self.alive:
            km = Gdk.Keymap.get_for_display(self.get_display())
            self.engine.focus_in(caps=km.get_caps_lock_state(), num=km.get_num_lock_state(),
                                 scroll=km.get_scroll_lock_state())
        return False

    def _on_focus_out(self, *_):
        self._release_all()
        return False

    def _ctrl_alt_del(self):
        if self.alive:
            self.engine.ctrl_alt_del()
        self.da.grab_focus()

    # --- portapapeles ----------------------------------------------------------------
    def _on_local_clip(self, cb, *_):
        def got(_cb, text):
            if text and text != self._clip_from_remote and self.engine is not None:
                self.engine.set_clipboard(text)
        cb.request_text(got)

    def _on_remote_clip(self, text):
        self._clip_from_remote = text
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)
        return False

    # --- pantalla completa -------------------------------------------------------------
    def toggle_fullscreen(self):
        win = self.app.win
        self._fullscreen = not self._fullscreen
        if self._fullscreen:
            win.fullscreen()
        else:
            win.unfullscreen()
        if hasattr(win, "set_immersive"):
            win.set_immersive(self._fullscreen)
        self.da.grab_focus()
        # En «ajustar a la ventana» se reconecta con el tamaño nuevo en vez de estirar la
        # imagen; Windows retoma la misma sesión, con los programas abiertos.
        if self.alive:
            self._schedule_refit(700)

    def _refit(self):
        self._refit_id = None
        if self.closed or not self.alive or self.engine is None:
            return False
        a = self.da.get_allocation()
        if a.width < 400 or a.height < 300:
            return False                     # pestaña oculta o ventana minimizada
        w, h = self._target_size()
        rw, rh = getattr(self, "_req_size", (self.engine.width, self.engine.height))
        # se compara con lo pedido, no con lo que dio el servidor: si este limita el tamaño
        # no se entra en un bucle de reconexiones
        if abs(w - rw) > 24 or abs(h - rh) > 24:
            self.reconnect()
        return False

    # --- ciclo de vida -------------------------------------------------------------
    def close(self):
        self.closed = True
        self.alive = False
        if self._refit_id:
            GLib.source_remove(self._refit_id)
            self._refit_id = None
        if self._fullscreen:
            self.toggle_fullscreen()
        for obj, sig in self._key_sigs:
            try:
                obj.disconnect(sig)
            except TypeError:
                pass
        self._key_sigs = []
        if self._clip_sig is not None:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).disconnect(self._clip_sig)
            self._clip_sig = None
        if self.engine is not None:
            self.engine.stop()
            self.engine = None
        if self.tunnel is not None:
            self.tunnel.stop()
            self.tunnel = None

    def focus(self):
        self.da.grab_focus()


def native_enabled():
    return R.available() and os.environ.get("NEXO_RDP_EXTERNAL") != "1"
