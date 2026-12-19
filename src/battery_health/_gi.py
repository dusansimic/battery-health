"""Single place that pins GObject Introspection namespace versions.

Import ``Gtk``, ``Adw`` and friends from here, never from ``gi.repository``.
``model`` and ``format`` must stay free of ``gi`` so tests can import them
without a display stack.
"""

from __future__ import annotations

import gi

gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango, PangoCairo

__all__ = ["Adw", "GLib", "GObject", "Gdk", "Gio", "Gtk", "Pango", "PangoCairo"]
