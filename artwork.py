"""Small Tk image atlas shared by the recorder, settings and floating button."""
from pathlib import Path
import tkinter as tk
from weakref import WeakKeyDictionary
from PIL import Image, ImageColor, ImageDraw, ImageTk

from interface import THEMES

ASSETS = Path(__file__).resolve().parent
GLYPHS = ("mic", "stop", "settings", "copy", "text", "chip", "download", "trash",
          "check", "sliders", "layers", "keyboard", "arrow", "warning")
ROLES = ("normal", "accent", "ink", "muted", "danger", "success")
THEME_ORDER = ("Тёмная", "Светлая", "Сиреневая")
SURFACES = ("surface", "control", "hover", "primary", "primary_hover", "record", "blank")
TILE = 24
CELL = 40
SIGNAL_SIZE = 284, 118


class Artwork:
    def __init__(self, root, theme):
        self.root = root
        self.theme = theme
        self.bindings = WeakKeyDictionary()
        self.cache = {}
        # Tk builds transparency regions for every icon in an atlas.
        # Crop each tile before creating its Tk image.
        with Image.open(ASSETS / "voice-icons.png") as atlas:
            self.sheet = atlas.convert("RGBA")
        self.brand = self.load("dictation.png")
        root.iconphoto(True, self.brand)
        if root.tk.call("tk", "windowingsystem") == "win32":
            root.iconbitmap(str(ASSETS / "dictation.ico"))

    def load(self, name):
        return tk.PhotoImage(master=self.root, file=str(ASSETS / name))

    def glyph(self, name, role):
        key = self.theme, name, role
        if key not in self.cache:
            colors = THEMES[self.theme]
            ink = {
                "normal": colors.foreground, "accent": colors.accent, "ink": colors.accent_ink,
                "muted": colors.muted, "danger": colors.recording, "success": colors.success,
            }[role]
            x = GLYPHS.index(name) * CELL
            size = max(18, min(CELL, round(self.root.winfo_fpixels("1i") * 18 / 96)))
            alpha = self.sheet.crop((x, 0, x + CELL, CELL)).getchannel("A")
            tile = Image.new("RGBA", (size, size), ink)
            tile.putalpha(alpha.resize((size, size), Image.Resampling.LANCZOS))
            self.cache[key] = ImageTk.PhotoImage(tile, master=self.root)
        return self.cache[key]

    def rounded_tile(self, fill, border, radius, size=None, matte=None):
        size = size or (2 * radius + 8,) * 2
        key = fill, border, radius, size, matte
        if key not in self.cache:
            width, height = size
            scale = 6
            image = Image.new("RGBA", (width * scale, height * scale), matte)
            ImageDraw.Draw(image).rounded_rectangle(
                (0, 0, width * scale - 1, height * scale - 1), radius=radius * scale,
                fill=fill, outline=border, width=scale,
            )
            tile = image.resize(size, Image.Resampling.LANCZOS)
            self.cache[key] = ImageTk.PhotoImage(tile, master=self.root)
        return self.cache[key]

    def style_surfaces(self, style):
        """Share the same rounded controls between the main screen and settings."""
        row = THEME_ORDER.index(self.theme)
        colors = THEMES[self.theme]
        # A wide central slice avoids tiling dozens of tiny images during each paint.
        for variant, fill, hover, matte in (
            ("", colors.control, colors.hover, colors.surface),
            ("Primary.", colors.accent, self.lift(colors.accent), colors.surface),
            ("Record.", colors.recording, self.lift(colors.recording), colors.surface),
            ("Tab.Primary.", colors.accent, self.lift(colors.accent), colors.background),
            ("Nav.", colors.background, colors.control, colors.background),
            ("Quiet.", colors.surface, colors.control, colors.surface),
            ("Outline.", colors.control, colors.hover, colors.background),
            ("Danger.", colors.surface, colors.control, colors.surface),
        ):
            element = f"SoftButton{variant[:-1]}{row}"
            if element not in style.element_names():
                size = (96, 29)
                style.element_create(
                    element, "image", self.rounded_tile(fill, None, 9, size, matte),
                    ("disabled", self.rounded_tile(matte, None, 9, size, matte)),
                    ("focus", self.rounded_tile(fill, colors.accent, 9, size, matte)),
                    ("active", self.rounded_tile(hover, None, 9, size, matte)),
                    border=(10, 10, 10, 10), padding=0,
                )
            style.layout("Soft." + variant + "TButton", [
                (element, {"sticky": "nswe", "children": [
                    ("Button.padding", {"sticky": "nswe", "children": [
                        ("Button.label", {"sticky": "nswe"})]})]})])

        thumb = f"SoftScroll{row}.thumb"
        if thumb not in style.element_names():
            style.element_create(
                thumb, "image", self.rounded_tile(colors.border, None, 4, (8, 24), colors.background),
                ("active", self.rounded_tile(colors.muted, None, 4, (8, 24), colors.background)),
                border=(0, 5, 0, 5),
            )
        style.layout("Soft.Vertical.TScrollbar", [
            ("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [(thumb, {"sticky": "nswe"})]})])

    @staticmethod
    def lift(color):
        return tuple(round(channel + (255 - channel) * 0.13) for channel in ImageColor.getrgb(color))

    def attach(self, widget, name, role="normal", compound="left"):
        self.bindings[widget] = name, role, compound
        widget.configure(image=self.glyph(name, role), compound=compound)
        return widget

    def use_theme(self, theme):
        if self.theme == theme:
            return
        self.theme = theme
        for widget, spec in list(self.bindings.items()):
            if widget.winfo_exists():
                self.attach(widget, *spec)
