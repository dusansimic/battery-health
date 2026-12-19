"""Main window: overview of all battery devices."""

from __future__ import annotations

from ._gi import Adw, Gio, GObject, Gtk
from .model import is_battery_device
from .upower import DeviceProxy, UPowerClient
from .widgets.detail_page import DetailPage
from .widgets.device_card import DeviceCard

CARD_WIDTH = 560
MAX_COLUMNS = 3


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, client: UPowerClient) -> None:
        super().__init__(application=app, title="Battery Health")
        self.set_default_size(960, 700)
        self.set_size_request(360, 400)
        self.client: UPowerClient = client
        self.cards: dict[str, DeviceCard] = {}

        self.nav: Adw.NavigationView = Adw.NavigationView()
        self.set_content(self.nav)

        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh (Ctrl+R)")
        refresh.set_action_name("win.refresh")
        header.pack_start(refresh)

        menu = Gtk.MenuButton(
            icon_name="open-menu-symbolic", primary=True, tooltip_text="Main Menu"
        )
        model = Gtk.Builder.new_from_string(
            """<interface><menu id="m"><section>
            <item><attribute name="label">_Refresh</attribute>
                  <attribute name="action">win.refresh</attribute></item>
            <item><attribute name="label">_About Battery Health</attribute>
                  <attribute name="action">app.about</attribute></item>
            </section></menu></interface>""",
            -1,
        ).get_object("m")
        if isinstance(model, Gio.MenuModel):
            menu.set_menu_model(model)
        header.pack_end(menu)

        self.ac: Gtk.Label = Gtk.Label()
        self.ac.add_css_class("ac-indicator")
        header.pack_end(self.ac)
        view.add_top_bar(header)

        # content states
        self.stack: Gtk.Stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        spinner = Adw.Spinner(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        spinner.set_size_request(48, 48)
        self.stack.add_named(spinner, "loading")

        self.stack.add_named(
            Adw.StatusPage(
                icon_name="battery-missing-symbolic",
                title="No Batteries Found",
                description="UPower does not report any battery devices on this system.",
            ),
            "empty",
        )

        retry = Gtk.Button(label="Retry", halign=Gtk.Align.CENTER)
        retry.add_css_class("pill")
        retry.add_css_class("suggested-action")
        retry.connect("clicked", lambda *_: self._retry())
        self.stack.add_named(
            Adw.StatusPage(
                icon_name="dialog-error-symbolic",
                title="UPower Is Not Available",
                description="The <tt>org.freedesktop.UPower</tt> service is not running "
                + "on the system bus.",
                child=retry,
            ),
            "error",
        )

        self.flow: Gtk.FlowBox = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            homogeneous=True,
            min_children_per_line=1,
            max_children_per_line=MAX_COLUMNS,
            column_spacing=16,
            row_spacing=16,
            valign=Gtk.Align.START,
        )
        self.flow.set_sort_func(self._sort)
        clamp = Adw.Clamp(maximum_size=CARD_WIDTH, child=self.flow)
        self.clamp: Adw.Clamp = clamp
        clamp.set_margin_top(24)
        clamp.set_margin_bottom(24)
        clamp.set_margin_start(16)
        clamp.set_margin_end(16)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=clamp)
        self.stack.add_named(scroller, "list")
        self.stack.set_visible_child_name("loading")

        view.set_content(self.stack)
        self.nav.add(Adw.NavigationPage(title="Battery Health", tag="overview", child=view))

        # actions
        action = Gio.SimpleAction(name="refresh")
        action.connect("activate", lambda *_: self.client.refresh_all())
        self.add_action(action)

        # client
        self._handlers: list[int] = [
            client.connect("device-added", self._on_device_added),
            client.connect("device-removed", self._on_device_removed),
            client.connect("ac-changed", self._on_ac_changed),
            client.connect("status-changed", lambda *_: self._update_stack()),
        ]
        for device in client.devices.values():
            self._on_device_added(client, device)
        self._update_ac(client.ac_online)
        self._update_stack()

    # --- device list ---------------------------------------------------------

    def _sort(self, a: Gtk.FlowBoxChild, b: Gtk.FlowBoxChild) -> int:
        ka, kb = (self._card_of(child).device.snapshot.sort_key for child in (a, b))
        return (ka > kb) - (ka < kb)

    @staticmethod
    def _card_of(child: Gtk.FlowBoxChild) -> DeviceCard:
        card = child.get_child()
        assert isinstance(card, DeviceCard)
        return card

    def _on_device_added(self, _client: UPowerClient, device: GObject.Object) -> None:
        assert isinstance(device, DeviceProxy)
        if device.path in self.cards or not is_battery_device(device.snapshot):
            return
        card = DeviceCard(device)
        card.connect("open", self._on_card_open)
        self.cards[device.path] = card
        self.flow.append(card)
        self._update_stack()

    def _on_device_removed(self, _client: UPowerClient, path: str) -> None:
        card = self.cards.pop(path, None)
        if card is not None:
            card.disconnect_device()
            child = card.get_parent()
            if child is not None:
                self.flow.remove(child)
        visible = self.nav.get_visible_page()
        if isinstance(visible, DetailPage) and visible.device.path == path:
            self.nav.pop_to_tag("overview")
        self._update_stack()

    def _on_card_open(self, card: DeviceCard) -> None:
        self.nav.push(DetailPage(card.device))

    # --- states --------------------------------------------------------------

    def _on_ac_changed(self, _client: UPowerClient, online: bool) -> None:
        self._update_ac(online)

    def _update_ac(self, online: bool) -> None:
        self.ac.set_label("⚡ On AC power" if online else "On battery")
        self.ac.set_visible(self.client.available)
        if online:
            self.ac.add_css_class("ac-online")
        else:
            self.ac.remove_css_class("ac-online")

    def _update_stack(self) -> None:
        # keep cards at a readable width when only one or two devices exist
        columns = max(1, min(MAX_COLUMNS, len(self.cards)))
        self.clamp.set_maximum_size(columns * CARD_WIDTH + (columns - 1) * 16)
        status = self.client.status
        self.ac.set_visible(status == "ready")
        if status == "connecting":
            self.stack.set_visible_child_name("loading")
        elif status == "unavailable":
            self.stack.set_visible_child_name("error")
        else:
            self.stack.set_visible_child_name("list" if self.cards else "empty")

    def _retry(self) -> None:
        self.client.stop()
        self.client.start()
