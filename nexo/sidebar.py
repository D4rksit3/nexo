"""Barra lateral: secciones de grupo plegables con sus hosts."""
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from . import icons as I  # noqa: E402
from .terminal import DRAG_HOST, T_HOST  # noqa: E402

UNGROUPED = ""
T_GROUP = 9
DRAG_GROUP = Gtk.TargetEntry.new("application/x-nexo-group", Gtk.TargetFlags.SAME_APP, T_GROUP)
INDENT = 14


class GroupSection(Gtk.Box):
    """Encabezado (clic = plegar/desplegar, soltar un host o carpeta = moverlo aquí),
    subcarpetas (otras GroupSection, más a la derecha) y lista de hosts."""

    def __init__(self, win, group, hosts, depth=0, total=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.app = win.app
        self.group = group
        self.name = group["name"]
        self.org_id = group.get("org")
        self.hosts = hosts
        self.depth = depth
        self.child_sections = []
        self._dragging = False

        # --- encabezado
        self.header = Gtk.EventBox()
        self.header.get_style_context().add_class("enlace-group-header")
        if depth:
            self.header.get_style_context().add_class("nx-subgroup")
        hb = Gtk.Box(spacing=6)
        hb.set_border_width(4)
        hb.set_margin_start(4 + depth * INDENT)
        self.arrow = Gtk.Image()
        hb.pack_start(self.arrow, False, False, 2)
        hb.pack_start(I.image(group.get("icon") if self.name else "box", 14, fallback="folder"), False, False, 0)
        title = Gtk.Label(label=(self.name or "Sin grupo") if depth else (self.name or "Sin grupo").upper(), xalign=0, ellipsize=Pango.EllipsizeMode.END)
        title.get_style_context().add_class("enlace-group-title")
        hb.pack_start(title, True, True, 0)
        self.count = Gtk.Label(label=str(len(hosts) if total is None else total))
        self.count.get_style_context().add_class("enlace-count")
        hb.pack_start(self.count, False, False, 0)
        acts = Gtk.Box()
        acts.get_style_context().add_class("nx-row-actions")
        hb.pack_start(acts, False, False, 0)

        def small(icon, tip, cb):
            b = Gtk.Button()
            b.add(I.ui_image(icon, 13))
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_tooltip_text(tip)
            b.set_focus_on_click(False)
            b.connect("clicked", lambda *_: cb())
            acts.pack_start(b, False, False, 0)
            return b

        if self.org_id:
            small("refresh", "Actualizar hosts de la organización", lambda: self.app.refresh_orgs(quiet=False))
        else:
            small("plus", "Nuevo host en este grupo", lambda: self.app.new_host(group=self.name or None))
            if self.name:
                small("folder-plus", "Nueva subcarpeta", lambda: self.app.new_group(parent=self.name))
        more = small("more", "Opciones del grupo", lambda: None)
        more.connect("clicked", lambda b: self._menu_at(b))
        self.header.add(hb)
        self.header.set_tooltip_text("Clic: plegar / desplegar · Arrastra un host o una carpeta aquí para "
                                     "moverlo dentro · Arrastra el encabezado para mover la carpeta")
        self.header.connect("button-release-event", self._on_header_click)
        if self.org_id:
            org = self.app.vault.org(self.org_id) or {}
            self.header.set_tooltip_text(f"Organización · {org.get('url', '')} · como {org.get('username', '')}\n"
                                         "Clic: plegar / desplegar · clic derecho: opciones")
            if org.get("expired"):
                self.count.set_text("sesión expirada")
        self.header.drag_dest_set(Gtk.DestDefaults.ALL, [DRAG_HOST] if self.org_id else [DRAG_HOST, DRAG_GROUP],
                                  Gdk.DragAction.COPY)
        if self.name and not self.org_id:
            # la carpeta se arrastra desde su encabezado y se suelta en otra (o en «Sin grupo» = raíz)
            self.header.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [DRAG_GROUP], Gdk.DragAction.COPY)
            self.header.connect("drag-begin", self._on_drag_begin)
            self.header.connect("drag-end", lambda *_: GLib.timeout_add(50, self._drag_done))
            self.header.connect("drag-data-get", lambda w, c, data, i, t: data.set(
                data.get_target(), 8, self.name.encode()))
        self.header.connect("drag-motion", lambda *_: self._hl(True) or False)
        self.header.connect("drag-leave", lambda *_: self._hl(False))
        self.header.connect("drag-data-received", self._on_drop)
        self.pack_start(self.header, False, False, 0)

        # --- hosts
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.listbox.set_activate_on_single_click(False)
        self.listbox.set_filter_func(lambda row: self.win._filter(row))
        self.listbox.set_sort_func(lambda a, b: (a.host["name"].lower() > b.host["name"].lower()) -
                                   (a.host["name"].lower() < b.host["name"].lower()))
        self.listbox.connect("row-activated", lambda lb, row: self.app.connect_host(row.host))
        for h in hosts:
            self.listbox.add(win._host_row(h))
        has_sub = bool(self.name) and not self.org_id and bool(self.app.vault.children(self.name))
        if not hosts and not has_sub:            # con subcarpetas no hace falta «Vacío»
            text = "Vacío — arrastra hosts aquí"
            if self.org_id:
                org = self.app.vault.org(self.org_id) or {}
                text = ("Sesión expirada — clic derecho → Volver a ingresar" if org.get("expired")
                        else "Sin hosts asignados por tu organización")
            empty = Gtk.Label(label=text, xalign=0)
            empty.get_style_context().add_class("enlace-sub")
            empty.set_margin_start(40 + depth * INDENT)
            empty.set_margin_bottom(6)
            self.listbox.set_placeholder(empty)
            empty.show()
        # también se puede soltar sobre la lista del grupo
        self.listbox.drag_dest_set(Gtk.DestDefaults.ALL, [DRAG_HOST], Gdk.DragAction.COPY)
        self.listbox.connect("drag-data-received", self._on_drop)
        self.revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN,
                                     transition_duration=150)
        self.listbox.set_margin_start(depth * INDENT)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.children_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        inner.pack_start(self.children_box, False, False, 0)
        inner.pack_start(self.listbox, False, False, 0)
        self.revealer.add(inner)
        self.pack_start(self.revealer, False, False, 0)
        self.collapsed = bool(group.get("collapsed"))
        self._apply_collapsed(animate=False)
        self.show_all()

    # --- plegar ------------------------------------------------------------
    def _apply_collapsed(self, animate=True, force_open=False):
        open_ = force_open or not self.collapsed
        self.arrow.set_from_icon_name(I.ui_name("chevron-down" if open_ else "chevron-right"), Gtk.IconSize.MENU)
        self.arrow.set_pixel_size(11)
        if not animate:
            dur = self.revealer.get_transition_duration()
            self.revealer.set_transition_duration(0)
            self.revealer.set_reveal_child(open_)
            self.revealer.set_transition_duration(dur)
        else:
            self.revealer.set_reveal_child(open_)

    def toggle(self):
        self.collapsed = not self.collapsed
        self._apply_collapsed()
        if self.org_id:
            self.app.ui.setdefault("org_collapsed", {})[self.org_id] = self.collapsed
            self.app.save_ui()
        elif self.name:
            self.app.vault.set_collapsed(self.name, self.collapsed)
        else:
            self.app.ui["ungrouped_collapsed"] = self.collapsed
            self.app.save_ui()

    def _on_drag_begin(self, w, ctx):
        self._dragging = True
        Gtk.drag_set_icon_name(ctx, I.icon_name(self.group.get("icon"), "folder"), 0, 0)

    def _drag_done(self):
        self._dragging = False
        return False

    def _on_header_click(self, w, ev):
        if self._dragging:
            return True
        if ev.button == 1:
            self.toggle()
            return True
        if ev.button == 3:
            self._menu_at(None, ev)
            return True
        return False

    # --- búsqueda ----------------------------------------------------------
    def add_child(self, sec):
        self.child_sections.append(sec)
        self.children_box.pack_start(sec, False, False, 0)

    def match_count(self):
        """Hosts visibles con el filtro actual, contando las subcarpetas."""
        return (sum(1 for r in self.listbox.get_children() if self.win._filter(r))
                + sum(c.match_count() for c in self.child_sections))

    def apply_search(self, query):
        self.listbox.invalidate_filter()
        if not query:
            self.set_visible(True)
            self._apply_collapsed(animate=False)
            return
        self.set_visible(self.match_count() > 0)
        self._apply_collapsed(animate=False, force_open=True)

    def visible_rows(self):
        return [r for r in self.listbox.get_children() if self.win._filter(r)]

    # --- soltar hosts ------------------------------------------------------
    def _hl(self, on):
        ctx = self.header.get_style_context()
        (ctx.add_class if on else ctx.remove_class)("drop-target")

    def _on_drop(self, w, ctx, x, y, data, info, time_):
        self._hl(False)
        if self.org_id:
            return
        raw = data.get_data()
        if not raw:
            return
        value = bytes(raw).decode()
        if info == T_GROUP:
            if value != self.name:
                GLib.idle_add(lambda: (self.app.move_group_into(value, self.name), False)[1])
            return
        if info == T_HOST:
            GLib.idle_add(lambda: (self.app.move_host_to_group(value, self.name), False)[1])

    # --- menú ----------------------------------------------------------------
    def _menu_at(self, widget, ev=None):
        menu = Gtk.Menu()

        def item(text, cb, sensitive=True):
            mi = Gtk.MenuItem(label=text)
            mi.set_sensitive(sensitive)
            mi.connect("activate", lambda *_: cb())
            menu.append(mi)

        if self.org_id:
            oid = self.org_id
            item("Actualizar hosts", lambda: self.app.refresh_orgs(quiet=False))
            item("Volver a ingresar…", lambda: self.app.add_org(self.app.vault.org(oid)))
            menu.append(Gtk.SeparatorMenuItem())
            item("Cerrar sesión", lambda: self.app.org_logout(oid))
            item("Quitar organización…", lambda: self.app.org_logout(oid, remove=True))
            menu.show_all()
            self._menu = menu
            if ev is not None:
                menu.popup_at_pointer(ev)
            else:
                menu.popup_at_widget(widget, Gdk.Gravity.SOUTH_EAST, Gdk.Gravity.NORTH_EAST, None)
            return
        item("Nuevo host en este grupo…", lambda: self.app.new_host(group=self.name or None))
        item("Abrir todos sus hosts juntos", lambda: self.app.connect_group(self.name),
             any(h["protocol"] == "ssh" for h in self.hosts))
        if self.name:
            item("Nueva subcarpeta…", lambda: self.app.new_group(parent=self.name))
            menu.append(Gtk.SeparatorMenuItem())
            item("Editar nombre e icono…", lambda: self.app.edit_group(self.name))
            item("Subir", lambda: self.app.move_group(self.name, -1))
            item("Bajar", lambda: self.app.move_group(self.name, 1))
            v = self.app.vault
            banned = {self.name, *v.descendants(self.name)}
            parent = self.group.get("parent") or ""
            sub = Gtk.Menu()
            mv = Gtk.MenuItem(label="Mover a")
            mv.set_submenu(sub)
            menu.append(mv)

            def target(label, dest):
                mi = Gtk.MenuItem(label=label)
                mi.set_sensitive(dest != parent)
                mi.connect("activate", lambda *_: self.app.move_group_into(self.name, dest))
                sub.append(mi)

            target("(Raíz)", "")
            for g, d in v.group_tree():
                if g["name"] not in banned:
                    target("    " * d + g["name"], g["name"])
            menu.append(Gtk.SeparatorMenuItem())
            item("Eliminar grupo…", lambda: self.app.delete_group(self.name))
        menu.append(Gtk.SeparatorMenuItem())
        item("Nuevo grupo…", lambda: self.app.new_group())
        menu.show_all()
        self._menu = menu
        if ev is not None:
            menu.popup_at_pointer(ev)
        else:
            menu.popup_at_widget(widget, Gdk.Gravity.SOUTH_EAST, Gdk.Gravity.NORTH_EAST, None)
