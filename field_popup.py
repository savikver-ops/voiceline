"""Find editable Windows controls and show a microphone button without taking focus."""
import ctypes as C
from ctypes import wintypes as W
from functools import lru_cache
import os
from pathlib import Path
from struct import pack
import tkinter as tk
from PIL import Image, ImageDraw, ImageFont, ImageTk
from tray import bind

GA_ROOT = 2
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x80
WS_EX_LAYERED = 0x80000
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
UIA_EDIT = 50004
UIA_DOCUMENT = 50030
UIA_VALUE_PATTERN = 10002
POPUP_WIDTH = 84
POPUP_HEIGHT = 40
SURFACE_HEIGHT = 51
CURSOR_GAP = 20
EDGE_GAP = 8
POPUP_BACKGROUND = "#2D2D2D"
CONTROLS = {
    "idle": (("start", 24), ("language", 60)),
    "opening": (),
    "recording": (("cancel", 24), ("send", 60)),
}

gdi = C.WinDLL("gdi32")
create_dc = bind(gdi, "CreateCompatibleDC", W.HDC, W.HDC)
delete_dc = bind(gdi, "DeleteDC", W.BOOL, W.HDC)
create_dib = bind(gdi, "CreateDIBSection", W.HBITMAP, W.HDC, C.c_void_p, W.UINT,
                  C.POINTER(C.c_void_p), W.HANDLE, W.DWORD)
select_object = bind(gdi, "SelectObject", W.HANDLE, W.HDC, W.HANDLE)
delete_object = bind(gdi, "DeleteObject", W.BOOL, W.HANDLE)


def blend_popup(update_layer, handle, art):
    width, height = art.size
    header = pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    dc = create_dc(None)
    if not dc:
        return False
    pixels = C.c_void_p()
    bitmap = create_dib(dc, header, 0, C.byref(pixels), None, 0)
    if not bitmap:
        delete_dc(dc)
        return False
    previous = select_object(dc, bitmap)
    try:
        red, green, blue, alpha = art.convert("RGBa").split()
        data = Image.merge("RGBA", (blue, green, red, alpha)).tobytes()
        C.memmove(pixels, data, len(data))
        blend = (C.c_ubyte * 4)(0, 0, 255, 1)
        return bool(update_layer(handle, None, None, C.byref(W.SIZE(width, height)), dc,
                                 C.byref(W.POINT()), 0, blend, 2))
    finally:
        select_object(dc, previous)
        delete_object(bitmap)
        delete_dc(dc)


class MonitorInfo(C.Structure):
    _fields_ = [("size", W.DWORD), ("monitor", W.RECT), ("work", W.RECT), ("flags", W.DWORD)]


def popup_position(cursor, work, width=POPUP_WIDTH, height=POPUP_HEIGHT):
    x, y = cursor
    left = x + CURSOR_GAP
    top = y + CURSOR_GAP
    if left + width + EDGE_GAP > work.right:
        left = x - CURSOR_GAP - width
    if top + height + EDGE_GAP > work.bottom:
        top = y - CURSOR_GAP - height
    return (
        max(work.left + EDGE_GAP, min(left, work.right - EDGE_GAP - width)),
        max(work.top + EDGE_GAP, min(top, work.bottom - EDGE_GAP - height)),
    )


@lru_cache(maxsize=1)
def language_font(size):
    try:
        return ImageFont.truetype(str(Path(os.environ["SystemRoot"]) / "Fonts" / "seguisb.ttf"), size)
    except (OSError, KeyError):
        return ImageFont.load_default(size=size)


def popup_art(width, height, state, language, hovered):
    scale = 6
    image = Image.new("RGBA", (POPUP_WIDTH * scale, SURFACE_HEIGHT * scale))
    draw = ImageDraw.Draw(image)

    def box(*coordinates):
        return tuple(round(value * scale) for value in coordinates)

    visible_height = SURFACE_HEIGHT if state == "recording" else POPUP_HEIGHT
    draw.rounded_rectangle(box(0.5, 0.5, POPUP_WIDTH-0.5, visible_height-0.5),
                           radius=19 * scale, fill=POPUP_BACKGROUND)
    ink = "#F5F7FA"
    stroke = round(1.6 * scale)
    if state == "opening":
        draw.text(box(42, 20), "Подключение", font=language_font(10 * scale), anchor="mm", fill="#CFD6E4")
    for action, x in CONTROLS[state]:
        active = hovered == action
        fill = "#397BDF" if active else "#2D68CE"
        if action == "cancel":
            fill = "#444444" if active else POPUP_BACKGROUND
        elif action == "language":
            if language == "EN":
                fill = "#4A649A" if active else "#3A5180"
            else:
                fill = "#47536A" if active else "#383D49"
        draw.ellipse(box(x-14, 6, x+14, 34), fill=fill,
                     outline="#535353" if action == "cancel" else None, width=scale)
        if action == "start":
            draw.rounded_rectangle(box(x-3, 11, x+3, 21.5), radius=3 * scale, outline=ink, width=stroke)
            draw.arc(box(x-6, 14, x+6, 25.5), 0, 180, fill=ink, width=stroke)
            draw.line(box(x, 25, x, 28), fill=ink, width=stroke)
            draw.line(box(x-2.5, 28, x+2.5, 28), fill=ink, width=stroke)
        elif action == "language":
            draw.text(box(x, 20), language, font=language_font(11 * scale), anchor="mm", fill=ink)
        elif action == "cancel":
            draw.line(box(x-4, 16, x+4, 24), fill=ink, width=stroke)
            draw.line(box(x+4, 16, x-4, 24), fill=ink, width=stroke)
        elif action == "send":
            draw.line(box(x, 26, x, 14), fill=ink, width=stroke)
            draw.line([box(x-5, 19), box(x, 14), box(x+5, 19)], fill=ink, width=stroke, joint="curve")
    return image.resize((width, height), Image.Resampling.LANCZOS)


class FieldPopup:
    def __init__(self, app, win_api):
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.control = tk.Canvas(
            self.window, background=POPUP_BACKGROUND, highlightthickness=0, borderwidth=0,
            takefocus=False, cursor="hand2",
        )
        self.control.pack(fill="both", expand=True)
        self.control.bind("<ButtonPress-1>", self.press)
        self.control.bind("<ButtonRelease-1>", self.release)
        self.control.bind("<Enter>", self.hover_control)
        self.control.bind("<Motion>", self.hover_control)
        self.control.bind("<Leave>", lambda _: self.set_hover(None))
        self.hovered = None
        self.pressed = None
        self.images = {}
        self.width = round(POPUP_WIDTH * app.root.winfo_fpixels("1i") / 96)
        self.height = round(self.width * SURFACE_HEIGHT / POPUP_WIDTH)
        self.levels = [0.0] * 7
        self.picture = self.control.create_image(0, 0, anchor="nw")
        self.window.geometry(f"{self.width}x{self.height}")
        self.window.update_idletasks()
        self.root_window = win_api("GetAncestor", W.HWND, W.HWND, W.UINT)
        self.read_style = win_api("GetWindowLongPtrW", C.c_ssize_t, W.HWND, C.c_int)
        self.write_style = win_api("SetWindowLongPtrW", C.c_ssize_t, W.HWND, C.c_int, C.c_ssize_t)
        self.foreground = win_api("GetForegroundWindow", W.HWND)
        self.restore_foreground = win_api("SetForegroundWindow", W.BOOL, W.HWND)
        self.position_window = win_api("SetWindowPos", W.BOOL, W.HWND, W.HWND,
                                       C.c_int, C.c_int, C.c_int, C.c_int, W.UINT)
        self.monitor = win_api("MonitorFromPoint", W.HANDLE, W.POINT, W.DWORD)
        self.monitor_info = win_api("GetMonitorInfoW", W.BOOL, W.HANDLE, C.POINTER(MonitorInfo))
        self.set_region = win_api("SetWindowRgn", C.c_int, W.HWND, W.HANDLE, W.BOOL)
        self.update_layer = win_api("UpdateLayeredWindow", W.BOOL, W.HWND, W.HDC, C.c_void_p, C.c_void_p,
                                    W.HDC, C.c_void_p, W.DWORD, C.c_void_p, W.DWORD)
        self.layered = False
        self.rounded_region = gdi.CreateRoundRectRgn
        self.rounded_region.argtypes = (C.c_int,) * 6
        self.rounded_region.restype = W.HANDLE
        self.delete_region = gdi.DeleteObject
        self.delete_region.argtypes = (W.HANDLE,)
        self.delete_region.restype = W.BOOL
        self.target = None
        self.bounds = None
        self.timer = None
        self.refresh_button()

    @property
    def hwnd(self):
        return self.root_window(self.window.winfo_id(), GA_ROOT)

    def show(self, target, cursor):
        self.refresh_button()
        point = W.POINT(*cursor)
        info = MonitorInfo(size=C.sizeof(MonitorInfo))
        if not self.monitor_info(self.monitor(point, 2), C.byref(info)):
            return
        x, y = popup_position(cursor, info.work, self.width, self.height)
        handle = self.hwnd
        if not handle:
            return
        self.mark_nonactivating(handle)
        self.window.deiconify()
        self.window.update_idletasks()
        mapped_handle = self.hwnd
        if not mapped_handle:
            self.hide()
            return
        if mapped_handle != handle:
            handle = mapped_handle
            self.mark_nonactivating(handle)
        self.write_style(handle, GWL_EXSTYLE, self.read_style(handle, GWL_EXSTYLE) | WS_EX_LAYERED)
        self.layered = blend_popup(self.update_layer, handle, self.art)
        if not self.layered:
            self.write_style(handle, GWL_EXSTYLE, self.read_style(handle, GWL_EXSTYLE) & ~WS_EX_LAYERED)
            diameter = round(self.height * 0.9)
            region = self.rounded_region(0, 0, self.width + 1, self.height + 1, diameter, diameter)
            if region and not self.set_region(handle, region, True):
                self.delete_region(region)
        else:
            self.set_region(handle, None, False)
        if self.foreground() == handle:
            self.restore_foreground(target[0])
        if self.position_window(handle, W.HWND(-1), x, y, self.width, self.height,
                                SWP_NOACTIVATE | SWP_SHOWWINDOW):
            self.target = target
            self.bounds = x, y, x + self.width, y + self.height
            if self.app.popup_state == "recording":
                self.paint_signal()
            self.reset_timer()
        else:
            self.hide()

    def mark_nonactivating(self, handle):
        style = self.read_style(handle, GWL_EXSTYLE) | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
        self.write_style(handle, GWL_EXSTYLE, style)

    def contains(self, cursor):
        if self.bounds is None:
            return False
        x, y = cursor
        left, top, right, bottom = self.bounds
        visible_height = bottom - top if self.app.popup_state == "recording" else round(
            (bottom - top) * POPUP_HEIGHT / SURFACE_HEIGHT)
        return left <= x < right and top <= y < top + visible_height

    def refresh_button(self):
        language = "EN" if self.app.output_mode == "translate" else "RU"
        state = self.app.popup_state, language if self.app.popup_state == "idle" else "RU", self.hovered
        if state not in self.images:
            art = popup_art(self.width, self.height, *state)
            self.images[state] = art, ImageTk.PhotoImage(art, master=self.window)
        self.art, photo = self.images[state]
        self.control.itemconfigure(self.picture, image=photo)
        if self.layered and self.bounds:
            self.paint_signal()

    def update_signal(self, samples):
        if not self.bounds or self.app.popup_state != "recording":
            return
        before = tuple(round(level * 9) for level in self.levels)
        for i, current in enumerate(self.levels):
            part = samples[i*len(samples)//7:(i+1)*len(samples)//7]
            peak = max((abs(value) for value in part), default=0)
            target = min(1.0, max(0, peak - 240) / 5500) ** 0.6
            self.levels[i] = current + (target - current) * (0.68 if target > current else 0.32)
        if before != tuple(round(level * 9) for level in self.levels):
            self.paint_signal()

    def paint_signal(self):
        art = self.art
        if self.app.popup_state == "recording":
            meter = Image.new("RGBA", (self.width * 3, self.height * 3))
            draw = ImageDraw.Draw(meter)
            density = self.width * 3 / POPUP_WIDTH
            for i, level in enumerate(self.levels):
                intensity = round(level * 9)
                x, y = (27 + i*5) * density, 42 * density
                half = (1 + intensity * 0.47) * density
                draw.rounded_rectangle((x-density, y-half, x+density, y+half), radius=density,
                                       fill="#A6BEFF" if intensity else "#6B778F")
            art = Image.alpha_composite(art, meter.resize(art.size, Image.Resampling.LANCZOS))
        if self.layered:
            blend_popup(self.update_layer, self.hwnd, art)
        else:
            self.meter_photo = ImageTk.PhotoImage(art, master=self.window)
            self.control.itemconfigure(self.picture, image=self.meter_photo)

    def control_at(self, x, y):
        x = x * POPUP_WIDTH / self.width
        y = y * SURFACE_HEIGHT / self.height
        for action, center in CONTROLS[self.app.popup_state]:
            if (x-center)**2 + (y-20)**2 <= 15**2:
                return action
        return None

    def hover_control(self, event):
        self.set_hover(self.control_at(event.x, event.y))

    def set_hover(self, hovered):
        if self.hovered == hovered:
            return
        self.hovered = hovered
        self.control.configure(cursor="hand2" if hovered else "arrow")
        self.refresh_button()

    def reset_timer(self):
        if self.timer is not None:
            self.window.after_cancel(self.timer)
        self.timer = self.window.after(6500, self.timeout)

    def timeout(self):
        self.timer = None
        if self.app.stream is None and not self.app.opening_audio:
            self.hide()

    def hide(self):
        if self.timer is not None:
            self.window.after_cancel(self.timer)
            self.timer = None
        self.target = None
        self.bounds = None
        self.hovered = None
        self.pressed = None
        self.levels[:] = [0.0] * len(self.levels)
        self.window.withdraw()

    def press(self, event):
        self.pressed = self.control_at(event.x, event.y)

    def release(self, event):
        action, self.pressed = self.pressed, None
        if not action or action != self.control_at(event.x, event.y):
            return
        if action == "language":
            if self.target and not self.app.locked:
                mode = "translate" if self.app.output_mode == "transcribe" else "transcribe"
                self.app.change_output_mode(mode)
                self.reset_timer()
        elif action in ("cancel", "send"):
            self.app.stop_recording(cancel=action == "cancel")
        elif action == "start" and self.target and not self.app.locked:
            self.app.start_recording(self.target)
            if not self.app.opening_audio:
                self.hide()


def watch_fields(win_api, focused_window, events, enabled):
    from time import sleep

    key_state = win_api("GetAsyncKeyState", C.c_short, C.c_int)
    cursor_position = win_api("GetCursorPos", W.BOOL, C.POINTER(W.POINT))
    try:
        import comtypes
        import comtypes.client

        comtypes.CoInitialize()
    except Exception as error:
        events.put(("field_error", str(error)))
        return

    try:
        dll = Path(os.environ["SystemRoot"]) / "System32" / "UIAutomationCore.dll"
        uia = comtypes.client.GetModule(str(dll))
        automation = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
        was_down = False
        while True:
            if not enabled.is_set():
                was_down = False
                enabled.wait()
            down = bool(key_state(1) & 0x8000)
            if not down and was_down and enabled.is_set():
                point = W.POINT()
                if cursor_position(C.byref(point)):
                    cursor = (point.x, point.y)
                    target = focused_window()
                    bounds = None
                    if target:
                        try:
                            element = automation.GetFocusedElement()
                            bounds = edit_bounds(element, uia)
                        except (comtypes.COMError, OSError, ValueError):
                            pass
                    if bounds and bounds[0] <= cursor[0] < bounds[2] and bounds[1] <= cursor[1] < bounds[3]:
                        events.put(("field", (target, cursor)))
                    else:
                        events.put(("field_clear", cursor))
            was_down = down
            sleep(0.025)
    except Exception as error:
        events.put(("field_error", str(error)))
    finally:
        comtypes.CoUninitialize()


def edit_bounds(element, uia):
    if not element or not element.CurrentIsEnabled or element.CurrentIsPassword:
        return None
    if element.CurrentControlType not in (UIA_EDIT, UIA_DOCUMENT):
        return None
    pattern = element.GetCurrentPattern(UIA_VALUE_PATTERN)
    if pattern:
        if pattern.QueryInterface(uia.IUIAutomationValuePattern).CurrentIsReadOnly:
            return None
    elif element.CurrentControlType != UIA_EDIT:
        return None
    rect = element.CurrentBoundingRectangle
    return rect.left, rect.top, rect.right, rect.bottom
