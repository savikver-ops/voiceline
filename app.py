import ctypes as C
from ctypes import wintypes as W
from io import BytesIO
import os
from pathlib import Path
import subprocess
from queue import Empty, SimpleQueue
import sys
from threading import Event, Lock, Thread
from tempfile import NamedTemporaryFile
import time
import tkinter as tk
from tkinter import messagebox, ttk
import wave

if sys.platform != "win32":
    raise SystemExit("Для запуска нужна Windows 11.")

import sounddevice as sd

from artwork import Artwork
from field_popup import FieldPopup, watch_fields
from hardware import detect_hardware, format_seconds
from interface import FONT, MODEL_IDLE_OPTIONS, THEMES, SettingsPage, configure_styles
from model_store import (
    APP_DIR, MODELS, fetch_model, installed_models, load_settings, model_path,
    preferred_model, remove_model, save_settings,
)
from tray import APP_ID, APP_NAME, TrayIcon, destroy_icon, identify_app, install_window_icons

APP_VERSION = "0.3.20"
OUTPUT_MODES = {
    "transcribe": ("Русский текст", "«Доброе утро»"),
    "translate": ("Английский текст", "“Good morning”"),
}
WM_HOTKEY = 0x0312
WM_CHANGE_HOTKEY, WM_QUIT = 0x8001, 0x0012
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 1, 2, 4, 0x4000
DEFAULT_HOTKEY = (MOD_CONTROL | MOD_ALT, 0x78)
HOTKEY_PRESETS = (DEFAULT_HOTKEY, (MOD_CONTROL | MOD_SHIFT, 0x79))
HOTKEY_MODIFIERS = ((MOD_CONTROL, 0x11, "Ctrl"), (MOD_ALT, 0x12, "Alt"), (MOD_SHIFT, 0x10, "Shift"))
HOTKEY_KEYS = {ord(key): key for key in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}
HOTKEY_KEYS.update({0x6F + i: f"F{i}" for i in range(1, 25)})
HOTKEY_KEYS[0x20] = "Пробел"
KEYUP, UNICODE = 2, 4
MAX_RECORDING_MS = 120_000
SIGNAL_REFRESH_MS = 33

user32 = C.WinDLL("user32", use_last_error=True)
kernel32 = C.WinDLL("kernel32", use_last_error=True)
create_mutex = kernel32.CreateMutexW
create_mutex.argtypes = (W.LPVOID, W.BOOL, W.LPCWSTR)
create_mutex.restype = W.HANDLE
close_handle = kernel32.CloseHandle
close_handle.argtypes = (W.HANDLE,)
close_handle.restype = W.BOOL


def win_api(name, restype, *argtypes):
    function = getattr(user32, name)
    function.restype = restype
    function.argtypes = argtypes
    return function


class MouseInput(C.Structure):
    _fields_ = [
        ("dx", W.LONG), ("dy", W.LONG), ("data", W.DWORD),
        ("flags", W.DWORD), ("time", W.DWORD), ("extra", C.c_size_t),
    ]


class KeyboardInput(C.Structure):
    _fields_ = [
        ("virtual_key", W.WORD), ("scan", W.WORD), ("flags", W.DWORD),
        ("time", W.DWORD), ("extra", C.c_size_t),
    ]


class HardwareInput(C.Structure):
    _fields_ = [("message", W.DWORD), ("low", W.WORD), ("high", W.WORD)]


class InputData(C.Union):
    _fields_ = [("mouse", MouseInput), ("keyboard", KeyboardInput), ("hardware", HardwareInput)]


class Input(C.Structure):
    _fields_ = [("type", W.DWORD), ("data", InputData)]


class GuiThreadInfo(C.Structure):
    _fields_ = [
        ("size", W.DWORD), ("flags", W.DWORD), ("active", W.HWND),
        ("focus", W.HWND), ("capture", W.HWND), ("menu", W.HWND),
        ("move_size", W.HWND), ("caret", W.HWND), ("caret_rect", W.RECT),
    ]


foreground_window = win_api("GetForegroundWindow", W.HWND)
set_foreground = win_api("SetForegroundWindow", W.BOOL, W.HWND)
gui_thread_info = win_api("GetGUIThreadInfo", W.BOOL, W.DWORD, C.POINTER(GuiThreadInfo))
key_state = win_api("GetAsyncKeyState", C.c_short, C.c_int)
send_input = win_api("SendInput", W.UINT, W.UINT, C.POINTER(Input), C.c_int)
register_hotkey = win_api("RegisterHotKey", W.BOOL, W.HWND, C.c_int, W.UINT, W.UINT)
unregister_hotkey = win_api("UnregisterHotKey", W.BOOL, W.HWND, C.c_int)
peek_message = win_api("PeekMessageW", W.BOOL, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT)
post_thread_message = win_api("PostThreadMessageW", W.BOOL, W.DWORD, W.UINT, W.WPARAM, W.LPARAM)
get_message = win_api("GetMessageW", W.BOOL, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
get_thread_id = kernel32.GetCurrentThreadId
get_thread_id.argtypes = ()
get_thread_id.restype = W.DWORD
root_window = win_api("GetAncestor", W.HWND, W.HWND, W.UINT)
dwm_set_window_attribute = C.WinDLL("dwmapi").DwmSetWindowAttribute
dwm_set_window_attribute.argtypes = (W.HWND, W.DWORD, C.c_void_p, W.DWORD)
dwm_set_window_attribute.restype = C.c_long


def focused_window():
    window = foreground_window()
    info = GuiThreadInfo(size=C.sizeof(GuiThreadInfo))
    if window and gui_thread_info(0, C.byref(info)) and info.active == window:
        return window, info.focus
    return None


def valid_hotkey(value):
    return (isinstance(value, (tuple, list)) and len(value) == 2
            and all(type(part) is int for part in value)
            and 1 <= value[0] <= (MOD_ALT | MOD_CONTROL | MOD_SHIFT) and value[1] in HOTKEY_KEYS)


def hotkey_text(hotkey):
    modifiers, key = hotkey
    parts = [name for flag, _, name in HOTKEY_MODIFIERS if modifiers & flag]
    return " + ".join([*parts, HOTKEY_KEYS[key]])


def listen_for_hotkey(events, hotkey):
    message = W.MSG()
    peek_message(C.byref(message), None, 0, 0, 0)
    active_id = 1
    active = hotkey if register_hotkey(None, active_id, hotkey[0] | MOD_NOREPEAT, hotkey[1]) else None
    events.put(("hotkey_listener", (get_thread_id(), 0 if active else C.get_last_error())))
    try:
        while (result := get_message(C.byref(message), None, 0, 0)) > 0:
            if message.message == WM_HOTKEY and active and message.wParam == active_id:
                events.put(("hotkey", focused_window()))
            elif message.message == WM_CHANGE_HOTKEY:
                candidate = message.wParam, message.lParam
                replacement = 3 - active_id
                error = 0
                if candidate != active:
                    if register_hotkey(None, replacement, candidate[0] | MOD_NOREPEAT, candidate[1]):
                        if active:
                            unregister_hotkey(None, active_id)
                        active_id, active = replacement, candidate
                    else:
                        error = C.get_last_error()
                events.put(("hotkey_changed", (candidate, error)))
        if result < 0:
            events.put(("hotkey_error", C.get_last_error()))
    finally:
        if active:
            unregister_hotkey(None, active_id)


def type_unicode(text):
    encoded = text.encode("utf-16-le")
    inputs = (Input * len(encoded))()
    for offset in range(0, len(encoded), 2):
        unit = int.from_bytes(encoded[offset:offset + 2], "little")
        for index, flags in ((offset, UNICODE), (offset + 1, UNICODE | KEYUP)):
            inputs[index].type = 1
            inputs[index].data.keyboard = KeyboardInput(0, unit, flags, 0, 0)
    return send_input(len(inputs), inputs, C.sizeof(Input)) == len(inputs)


def warm_recognition():
    try:
        from faster_whisper.vad import get_vad_model

        get_vad_model()
    except Exception:
        # If preparation fails, the transcription worker reports the actual error.
        return


class Dictation:
    describe_hotkey = staticmethod(hotkey_text)

    def __init__(self, root):
        self.root = root
        self.events = SimpleQueue()
        self.stream = None
        self.opening_audio = False
        self.tray = None
        self.window_icons = []
        self.audio_lock = Lock()
        self.closing = Event()
        self.model = None
        self.model_idle_timer = None
        self.model_prefetch = None
        self.model_prefetch_error = None
        self.recognition_warmup = None
        self.signal_bars = []
        self.signal_levels = []
        self.hardware = detect_hardware()
        self.model_timings = {}
        self.busy = False
        self.model_job = None
        self.download_progress = None
        self.model_message = ""
        self.settings_page = None
        self.showing_settings = False
        self.recording_timer = None
        self.recording_started = 0
        self.elapsed_timer = None
        self.preferences = load_settings()
        idle = self.preferences.get("model_idle_seconds")
        self.model_idle_seconds = idle if type(idle) is int and idle in MODEL_IDLE_OPTIONS else 60
        self.developer_logging = self.preferences.get("developer_logging") is True
        self.log_path = APP_DIR / "developer.log"
        stored_hotkey = self.preferences.get("hotkey")
        self.hotkey = tuple(stored_hotkey) if valid_hotkey(stored_hotkey) else DEFAULT_HOTKEY
        self.hotkey_thread = None
        self.hotkey_pending = False
        self.hotkey_label = tk.StringVar(value=f" {hotkey_text(self.hotkey)}")
        self.hotkey_presets = tuple((combo, hotkey_text(combo)) for combo in HOTKEY_PRESETS)
        speed = self.preferences.get("model_speed")
        self.model_speed = {key: value for key, value in speed.items()
                            if key in MODELS and type(value) is int and value >= 0} if isinstance(speed, dict) else {}
        mode = self.preferences.get("output_mode")
        self.output_mode = mode if isinstance(mode, str) and mode in OUTPUT_MODES else "transcribe"
        self.available_models = installed_models()
        self.selected_model = preferred_model(self.preferences.get("model"))
        self.theme = self.preferences.get("theme")
        if not isinstance(self.theme, str) or self.theme not in THEMES:
            self.theme = "Тёмная"
        self.installed_copy = (Path(__file__).resolve().parent == APP_DIR.resolve()
                               and (APP_DIR / "Uninstall.ps1").is_file())
        self.default_microphone = "По умолчанию в Windows"
        self.microphones = {self.default_microphone: None}
        self.scanning_microphones = False
        self.popup_enabled = Event()
        if self.preferences.get("field_popup", True):
            self.popup_enabled.set()
        self.popup = None
        self.field_error = None

        self.status = tk.StringVar()
        self.status_title = tk.StringVar()
        self.elapsed = tk.StringVar()
        self.model_label = tk.StringVar()
        self.style = ttk.Style(root)

        root.title(f"{APP_NAME} {APP_VERSION}")
        root.geometry("680x670")
        root.minsize(500, 610)
        root.bind("<Map>", self.main_window_mapped)
        self.colors = THEMES[self.theme]
        self.art = Artwork(root, self.theme)
        self.build_interface()
        self.apply_theme()
        self.settings_page = SettingsPage(self)
        self.settings_page.grid(row=0, column=0, sticky="nsew")
        self.main_view.tkraise()
        self.prepare_keyboard_navigation()
        self.refresh_controls()
        self.set_status("Запуск", "Регистрируем сочетание клавиш…")

        root.protocol("WM_DELETE_WINDOW", self.close)
        Thread(target=listen_for_hotkey, args=(self.events, self.hotkey), daemon=True).start()
        Thread(target=watch_fields, args=(win_api, focused_window, self.events, self.popup_enabled),
               daemon=True).start()
        self.refresh_microphones()
        root.after(30, self.poll)

    def build_interface(self):
        content = ttk.Frame(self.root, padding=(24, 18))
        self.main_view = content
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        content.grid(row=0, column=0, sticky="nsew")
        header = ttk.Frame(content)
        header.pack(fill="x", pady=(0, 14))
        ttk.Label(header, text=APP_NAME, style="Title.TLabel").pack(side="left")
        self.art.attach(ttk.Button(header, text=" Настройки", style="Soft.Outline.TButton",
                                    command=self.open_settings),
                        "settings").pack(side="right")

        card = ttk.Frame(content, style="Soft.Card.TFrame", padding=(22, 16))
        card.pack(fill="x")
        self.signal = tk.Canvas(card, highlightthickness=0, borderwidth=0, width=230, height=49)
        self.signal.pack()
        self.signal.bind("<Configure>", lambda _: self.draw_signal())
        self.status_label = ttk.Label(card, textvariable=self.status_title, anchor="center", justify="center",
                                      wraplength=400)
        self.status_label.pack(fill="x", pady=(2, 0))
        description = ttk.Label(card, textvariable=self.status, style="Surface.Muted.TLabel",
                                justify="center", anchor="center", wraplength=400)
        description.pack(fill="x", pady=(3, 12))
        def resize_message(event):
            wrap = max(100, event.width - 44)
            for label in (self.status_label, description):
                if int(label.cget("wraplength")) != wrap:
                    label.configure(wraplength=wrap)

        card.bind("<Configure>", resize_message)
        flow = ttk.Frame(card, style="Surface.TFrame")
        flow.pack(pady=(0, 3))
        ttk.Label(flow, text="Русская речь", style="Language.TLabel").pack(side="left")
        self.art.attach(ttk.Label(flow, style="Surface.Muted.TLabel"), "arrow", "accent").pack(
            side="left", padx=8)
        self.output_language = tk.StringVar()
        self.output_example = tk.StringVar()
        ttk.Label(flow, textvariable=self.output_language, style="Language.Result.TLabel").pack(side="left")
        ttk.Label(card, textvariable=self.output_example, style="Surface.Muted.TLabel").pack(pady=(0, 8))

        modes = ttk.Frame(card, style="Surface.TFrame")
        modes.pack(pady=(0, 10))
        self.mode_buttons = {}
        for mode, (label, _) in OUTPUT_MODES.items():
            button = ttk.Button(modes, text=label, command=lambda mode=mode: self.change_output_mode(mode))
            button.pack(side="left", padx=3)
            self.mode_buttons[mode] = button
        record_actions = ttk.Frame(card, style="Surface.TFrame")
        record_actions.pack()
        self.record_button = ttk.Button(record_actions, text=" Проверить микрофон", style="Soft.Primary.TButton",
                                        command=self.toggle_test)
        self.record_button.pack(side="right")
        shortcuts = ttk.Frame(card, style="Surface.TFrame")
        shortcuts.pack(pady=(9, 0))
        self.art.attach(ttk.Label(shortcuts, textvariable=self.hotkey_label, style="Surface.Muted.TLabel"),
                        "keyboard", "muted").pack(side="left")
        ttk.Label(shortcuts, textvariable=self.elapsed, style="Surface.Muted.TLabel").pack(side="left", padx=(9, 0))

        result_box = ttk.Frame(content, style="Soft.Card.TFrame", padding=(17, 12))
        result_box.pack(fill="both", expand=True, pady=(12, 0))
        toolbar = ttk.Frame(result_box, style="Surface.TFrame")
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Расшифровка", style="Surface.Heading.TLabel").pack(side="left")
        self.copy_button = ttk.Button(toolbar, text=" Скопировать", style="Soft.Quiet.TButton",
                                      command=self.copy_result, state="disabled")
        self.art.attach(self.copy_button, "copy", "muted").pack(side="right")
        ttk.Frame(result_box, height=1, style="Divider.TFrame").pack(fill="x", pady=(7, 5))
        paper = ttk.Frame(result_box, style="Surface.TFrame")
        paper.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(paper)

        def scroll_changed(first, last):
            scroll.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                scroll.pack_forget()
            elif not scroll.winfo_manager():
                scroll.pack(side="right", fill="y", before=self.result)

        self.result = tk.Text(paper, height=3, width=1, wrap="word", undo=True,
                              relief="flat", padx=4, pady=9, font=(FONT, 13),
                              highlightthickness=0, spacing1=2, spacing3=3)
        self.result.configure(yscrollcommand=scroll_changed)
        self.result.pack(fill="both", expand=True)
        scroll.configure(command=self.result.yview)
        self.placeholder = ttk.Label(paper, text="Здесь появится распознанная речь…",
                                     style="Surface.Muted.TLabel")
        self.placeholder.bind("<Button-1>", lambda _: self.result.focus_set())
        self.result.bind("<<Modified>>", self.result_changed)
        self.result.bind("<FocusIn>", lambda _: self.placeholder.place_forget())
        self.result.bind("<FocusOut>", lambda _: self.result_changed())
        self.words = tk.StringVar()
        footer = ttk.Frame(content)
        footer.pack(fill="x", side="bottom", before=result_box, pady=(10, 0))
        self.art.attach(ttk.Button(footer, textvariable=self.model_label, style="Soft.Outline.TButton",
                                   command=lambda: self.open_settings("models")), "chip", "accent").pack(side="left")
        ttk.Label(footer, textvariable=self.words, style="Muted.TLabel").pack(side="right")
        self.result_changed()

    def result_changed(self, event=None):
        if event is not None and not self.result.edit_modified():
            return
        self.result.edit_modified(False)
        content = self.result.get("1.0", "end-1c")
        self.copy_button.configure(state="normal" if content else "disabled")
        count = len(content.split())
        ending = "слов"
        if count % 10 == 1 and count % 100 != 11:
            ending = "слово"
        elif 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
            ending = "слова"
        self.words.set(f"{count} {ending}" if content else "")
        if content or self.root.focus_get() == self.result:
            self.placeholder.place_forget()
        else:
            self.placeholder.place(x=5, y=11)

    def draw_signal(self):
        canvas = self.signal
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if self.stream is None:
            if self.signal_bars:
                canvas.delete("meter")
                self.signal_bars.clear()
                self.signal_levels.clear()
            canvas.delete("idle")
            heights = (5, 8, 12, 19, 13, 26, 34, 24, 15, 31, 40, 27, 16, 23, 30, 19, 12, 8, 5)
            for i, size in enumerate(heights):
                x = w / 2 + (i - len(heights) // 2) * 9
                color = self.colors.accent if 5 <= i <= 14 else self.colors.border
                canvas.create_line(x, (h-size)/2, x, (h+size)/2, width=4, fill=color,
                                   capstyle="round", tags="idle")
            return
        canvas.delete("idle")
        audio = memoryview(self.frames[-1]).cast("h") if self.frames else ()
        bars = max(1, w // 6)
        if len(self.signal_bars) != bars:
            canvas.delete("meter")
            self.signal_bars = [
                canvas.create_line(0, 0, 0, 0, width=3, capstyle="round", tags="meter")
                for _ in range(bars)
            ]
            self.signal_levels = [0.0] * bars
        canvas.itemconfigure("meter", fill=self.colors.recording)
        for i, bar in enumerate(self.signal_bars):
            section = audio[i*len(audio)//bars:(i+1)*len(audio)//bars]
            peak = max((abs(n) for n in section), default=0) / 32768
            target = peak ** 0.6
            previous = self.signal_levels[i]
            level = previous + (target - previous) * (0.72 if target > previous else 0.3)
            self.signal_levels[i] = level
            height = max(2, level * (h - 12) / 2)
            x = i * 6 + 3
            canvas.coords(bar, x, h/2-height, x, h/2+height)

    def apply_theme(self):
        self.colors = THEMES[self.theme]
        colors = self.colors
        configure_styles(self.style, colors)
        self.art.use_theme(self.theme)
        self.art.style_surfaces(self.style)
        self.signal.configure(background=colors.surface)
        self.draw_signal()
        self.root.configure(background=colors.background)
        self.style_caption(self.root)
        self.root.option_add("*TCombobox*Listbox.background", colors.surface)
        self.root.option_add("*TCombobox*Listbox.foreground", colors.foreground)
        self.root.option_add("*TCombobox*Listbox.selectBackground", colors.accent)
        self.root.option_add("*TCombobox*Listbox.selectForeground", colors.accent_ink)
        self.result.configure(background=colors.surface, foreground=colors.foreground,
                              selectbackground=colors.accent, selectforeground=colors.accent_ink,
                              insertbackground=colors.foreground)
        if self.settings_page:
            self.settings_page.apply_theme()

    def style_caption(self, window):
        handle = root_window(window.winfo_id(), 2)
        if not handle:
            return
        for attribute, color in ((34, self.colors.border), (35, self.colors.background),
                                 (36, self.colors.foreground)):
            red, green, blue = (int(color[i:i + 2], 16) for i in (1, 3, 5))
            value = W.DWORD(red | green << 8 | blue << 16)
            dwm_set_window_attribute(handle, attribute, C.byref(value), C.sizeof(value))

    def main_window_mapped(self, event):
        if event.widget is not self.root:
            return
        self.style_caption(self.root)
        handle = root_window(self.root.winfo_id(), 2)
        if handle and self.tray is None:
            directory = Path(__file__).resolve().parent
            self.window_icons = install_window_icons(handle, directory / "dictation.ico")
            path = directory / "dictation-tray.ico"
            self.tray = TrayIcon(handle, path, self.events)

    def restore_from_tray(self):
        self.root.deiconify()
        self.root.lift()
        set_foreground(root_window(self.root.winfo_id(), 2))

    def set_status(self, title, detail, tone="accent"):
        self.status_title.set(title)
        self.status.set(detail)
        self.status_label.configure(style=f"{tone}.Status.TLabel")
        self.write_developer_log(title)

    def toggle_developer_logging(self):
        self.developer_logging = not self.developer_logging
        self.save_preferences(developer_logging=self.developer_logging)
        self.settings_page.refresh_developer_log()
        if self.developer_logging:
            self.write_developer_log("Запись технических событий включена")

    def write_developer_log(self, event):
        if not self.developer_logging:
            return
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            mode = "w" if self.log_path.exists() and self.log_path.stat().st_size >= 262_144 else "a"
            with self.log_path.open(mode, encoding="utf-8") as file:
                file.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {event}\n")
        except OSError:
            if self.settings_page is not None:
                self.settings_page.developer_log_note.set("Не удалось записать локальный журнал.")

    @property
    def locked(self):
        return bool(self.model_job or self.stream is not None or self.opening_audio or self.busy)

    @property
    def popup_state(self):
        if self.stream is not None:
            return "recording"
        return "opening" if self.opening_audio else "idle"

    def refresh_controls(self):
        language, example = OUTPUT_MODES[self.output_mode]
        if self.output_language.get() != language:
            self.output_language.set(language)
            self.output_example.set(f"«Доброе утро»  →  {example}")
        label = MODELS[self.selected_model].name if self.selected_model else "Модель не выбрана"
        self.model_label.set(f" {label}")
        recording = self.stream is not None
        self.art.attach(self.record_button, "stop" if recording else "mic", "ink")
        self.record_button.configure(
            text=" Остановить запись" if recording else " Проверить микрофон",
            style="Soft.Record.TButton" if recording else "Soft.Primary.TButton",
            state="disabled" if self.busy or self.model_job or self.opening_audio else "normal",
        )
        for mode, button in self.mode_buttons.items():
            selected = mode == self.output_mode
            button.configure(style="Soft.TButton" if selected else "Soft.Quiet.TButton",
                             state="disabled" if self.locked else "normal")
        self.draw_signal()
        if self.settings_page:
            self.settings_page.refresh()

    def ready_status(self):
        if not self.selected_model:
            self.set_status("Нужна модель", "Откройте настройки и скачайте модель распознавания.", "warning")
        else:
            self.set_status("Готово к диктовке", "Поставьте курсор в поле ввода и нажмите сочетание клавиш.")

    def open_settings(self, page="general"):
        self.showing_settings = True
        self.settings_page.tkraise()
        self.settings_page.show_page(page)

    def show_main(self):
        self.showing_settings = False
        self.settings_page.cancel_hotkey()
        self.settings_page.stop_scroll()
        self.settings_page.sync_progress()
        self.main_view.tkraise()
        self.record_button.focus_set()

    def prepare_keyboard_navigation(self):
        controls = (ttk.Button, ttk.Checkbutton, ttk.Combobox, ttk.Scrollbar, tk.Text)
        command = self.root.register(self.can_tab_to)

        def bind_view(container, view):
            for widget in container.winfo_children():
                if isinstance(widget, controls):
                    widget.configure(takefocus=(command, view))
                bind_view(widget, view)

        bind_view(self.main_view, "main")
        bind_view(self.settings_page, "settings")
        for page, frame in self.settings_page.pages.items():
            bind_view(frame, page)

    def can_tab_to(self, view, widget_path):
        if view == "main":
            visible = not self.showing_settings
        else:
            visible = self.showing_settings and (view == "settings" or view == self.settings_page.page)
        widget = self.root.nametowidget(widget_path)
        return int(visible and (not isinstance(widget, ttk.Widget) or not widget.instate(["disabled"])))

    def save_preferences(self, **changes):
        preferences = self.preferences | changes
        try:
            save_settings(preferences)
        except OSError as error:
            messagebox.showwarning("Настройки", f"Не удалось сохранить настройки. {error}", parent=self.root)
        self.preferences = preferences

    def change_theme(self, theme):
        if theme in THEMES:
            self.theme = theme
            self.apply_theme()
            self.save_preferences(theme=theme)

    def change_microphone(self, name):
        self.save_preferences(microphone=name)

    def request_hotkey(self, combo):
        if not valid_hotkey(combo) or self.locked or self.hotkey_pending or not self.hotkey_thread:
            return False
        self.hotkey_pending = bool(post_thread_message(self.hotkey_thread, WM_CHANGE_HOTKEY, *combo))
        return self.hotkey_pending

    def assign_hotkey(self, combo, error):
        self.hotkey_pending = False
        if error:
            self.settings_page.show_hotkey(self.hotkey_label.get().strip(),
                                           "Сочетание занято или зарезервировано Windows.")
            return
        self.hotkey = combo
        self.hotkey_label.set(f" {hotkey_text(combo)}")
        self.save_preferences(hotkey=combo)
        self.settings_page.show_hotkey(hotkey_text(combo), "Сочетание сохранено.")
        if not self.locked:
            self.ready_status()

    @staticmethod
    def capture_hotkey(key, state=0):
        flags = sum(flag for flag, vk, _ in HOTKEY_MODIFIERS if key_state(vk) & 0x8000)
        for flag, mask in ((MOD_CONTROL, 0x4), (MOD_SHIFT, 0x1), (MOD_ALT, 0x20008)):
            if state & mask:
                flags |= flag
        combo = flags, key
        return combo if valid_hotkey(combo) else None

    def change_output_mode(self, mode):
        if self.locked or mode == self.output_mode or mode not in OUTPUT_MODES:
            return
        self.output_mode = mode
        self.save_preferences(output_mode=mode)
        self.refresh_controls()
        if self.popup:
            self.popup.refresh_button()

    def change_field_popup(self, enabled):
        if enabled:
            self.popup_enabled.set()
        else:
            self.popup_enabled.clear()
            if self.popup:
                self.popup.hide()
        self.save_preferences(field_popup=enabled)

    def microphone_options(self):
        devices = {self.default_microphone: None}
        try:
            hosts = sd.query_hostapis()
            for index, info in enumerate(sd.query_devices()):
                if info["max_input_channels"]:
                    label = f"{info['name']} · {hosts[info['hostapi']]['name']}"
                    devices.setdefault(label, index)
        except sd.PortAudioError:
            pass
        return devices

    def refresh_microphones(self):
        if self.scanning_microphones:
            return
        self.scanning_microphones = True
        Thread(target=self.scan_microphones, daemon=True).start()

    def scan_microphones(self):
        with self.audio_lock:
            devices = self.microphone_options()
        self.events.put(("microphones", devices))

    def choose_model(self, key):
        if self.locked or key == self.selected_model or key not in self.available_models:
            return
        self.cancel_model_unload()
        self.model = None
        self.selected_model = key
        self.save_preferences(model=key)
        self.refresh_controls()
        self.ready_status()

    def confirm_model_removal(self, key):
        if self.locked:
            return
        if messagebox.askyesno("Удалить модель?",
                              f"Удалить файлы {MODELS[key].name} с этого компьютера?",
                              parent=self.root):
            self.start_model_job("delete", key)

    def start_model_job(self, operation, key):
        if self.locked:
            return
        self.cancel_model_unload()
        if key == self.selected_model:
            self.model = None
        self.model_job = operation, key
        self.download_progress = None
        activity = {"download": "Загружаем", "delete": "Удаляем", "reload": "Перезапускаем"}[operation]
        self.model_message = f"{activity} {MODELS[key].name}…"
        self.set_status("Модели распознавания", self.model_message)
        if self.popup:
            self.popup.hide()
        self.refresh_controls()
        Thread(target=self.run_model_job, args=(operation, key), daemon=True).start()

    def run_model_job(self, operation, key):
        error = None
        try:
            if operation == "download":
                fetch_model(key, progress=lambda downloaded, total:
                            self.events.put(("model_progress", (key, downloaded, total))))
            elif operation == "reload":
                self.model = self.load_recognition_model(key)
            else:
                remove_model(key)
        except Exception as failure:
            error = str(failure)
        self.events.put(("model_done", (operation, key, error)))

    def finish_model_job(self, operation, key, error):
        self.model_job = None
        self.download_progress = None
        self.available_models = installed_models()
        selected = preferred_model(self.selected_model)
        if selected != self.selected_model:
            self.model = None
            self.selected_model = selected
            self.save_preferences(model=selected)
        name = MODELS[key].name
        if error is not None:
            action = {"download": "скачать", "delete": "удалить", "reload": "перезапустить"}[operation]
            self.model_message = f"Не удалось {action} {name}. {error}"
            self.set_status("Ошибка модели", self.model_message, "warning")
        else:
            status = {"download": "скачана", "delete": "удалена", "reload": "перезапущена"}[operation]
            self.model_message = f"{name} {status}."
            self.ready_status()
        self.refresh_controls()
        self.schedule_model_unload()

    def restart_model(self):
        if self.selected_model in self.available_models:
            self.start_model_job("reload", self.selected_model)

    def change_model_idle(self, seconds):
        if seconds == self.model_idle_seconds or seconds not in MODEL_IDLE_OPTIONS:
            return
        self.model_idle_seconds = seconds
        self.save_preferences(model_idle_seconds=seconds)
        self.schedule_model_unload()

    def cancel_model_unload(self):
        if self.model_idle_timer is not None:
            self.root.after_cancel(self.model_idle_timer)
            self.model_idle_timer = None

    def schedule_model_unload(self):
        self.cancel_model_unload()
        if self.model_idle_seconds and self.model is not None and not self.locked:
            self.model_idle_timer = self.root.after(self.model_idle_seconds * 1000, self.unload_idle_model)

    def unload_idle_model(self):
        self.model_idle_timer = None
        if self.locked or self.model is None:
            return
        self.model = None
        self.write_developer_log("Модель выгружена после простоя")
        self.settings_page.refresh()

    def uninstall(self):
        if not self.installed_copy or self.locked:
            return
        if not messagebox.askyesno(
            f"Удалить приложение «{APP_NAME}»?",
            "Будут удалены приложение, все его модели, настройки и ярлык. Продолжить?",
            parent=self.root, icon="warning", default=messagebox.NO,
        ):
            return
        temp_path = None
        try:
            script = (APP_DIR / "Uninstall.ps1").read_bytes()
            with NamedTemporaryFile(prefix="Dictation-Uninstall-", suffix=".ps1", delete=False) as file:
                temp_path = Path(file.name)
                file.write(script)
            powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            env = os.environ | {"DICTATION_UNINSTALL_SCRIPT": str(temp_path),
                                "DICTATION_UNINSTALL_PID": str(os.getpid())}
            subprocess.Popen(
                [str(powershell), "-NoLogo", "-NoProfile", "-Command",
                 "& ([ScriptBlock]::Create([IO.File]::ReadAllText($env:DICTATION_UNINSTALL_SCRIPT)))"],
                env=env, cwd=Path(os.environ["TEMP"]), creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
        except (OSError, KeyError) as error:
            if temp_path:
                temp_path.unlink(missing_ok=True)
            messagebox.showerror("Удаление", str(error), parent=self.root)
            return
        self.close()

    def toggle_test(self):
        if self.stream is not None:
            self.stop_recording()
        elif not self.locked:
            self.start_recording(None, test=True)

    def update_elapsed(self):
        if self.stream is None:
            return
        duration = time.monotonic() - self.recording_started
        minutes, seconds = divmod(min(MAX_RECORDING_MS // 1000, int(duration)), 60)
        elapsed = f"{minutes:02d}:{seconds:02d} / 02:00"
        if self.elapsed.get() != elapsed:
            self.elapsed.set(elapsed)
        if not self.showing_settings and self.main_view.winfo_ismapped():
            self.draw_signal()
        if self.popup and self.popup.bounds:
            recent = self.frames and time.monotonic() - self.latest_audio_at < 0.2
            self.popup.update_signal(memoryview(self.frames[-1]).cast("h") if recent else ())
        self.elapsed_timer = self.root.after(SIGNAL_REFRESH_MS, self.update_elapsed)

    def poll(self):
        while True:
            try:
                event, value = self.events.get_nowait()
            except Empty:
                break
            if event == "hotkey_listener":
                self.hotkey_thread, error = value
                if error:
                    self.settings_page.show_hotkey(hotkey_text(self.hotkey), "Сочетание недоступно. Выберите другое.")
                    self.set_status("Клавиша недоступна", "Выберите другое сочетание в настройках.", "warning")
                elif not self.locked:
                    self.ready_status()
            elif event == "hotkey_changed":
                self.assign_hotkey(*value)
            elif event == "tray_open":
                self.restore_from_tray()
            elif event == "hotkey_error":
                self.set_status("Клавиша недоступна",
                                f"Сочетание может быть занято. Код Windows {value}.", "warning")
            elif event == "hotkey":
                if self.settings_page.capturing_hotkey:
                    if value and value[0] in self.own_windows():
                        self.settings_page.set_hotkey_draft(self.hotkey)
                        continue
                    self.settings_page.cancel_hotkey()
                if self.hotkey_pending:
                    continue
                if self.stream is not None:
                    self.stop_recording()
                elif not self.locked:
                    self.start_recording(value)
            elif event == "field":
                self.show_field_popup(*value)
            elif event == "field_clear":
                if self.popup and self.stream is None and not self.opening_audio and not self.popup.contains(value):
                    self.popup.hide()
            elif event == "field_error":
                self.field_error = value
                if self.settings_page:
                    self.settings_page.refresh()
            elif event == "microphones":
                self.scanning_microphones = False
                self.microphones = value
                if self.settings_page:
                    self.settings_page.set_microphones(value)
            elif event == "audio_opened":
                self.begin_capture(*value)
            elif event == "audio_cancelled":
                self.finish_processing()
                self.set_status("Запись отменена", "Можно начать новую запись.")
            elif event == "audio_failed":
                self.opening_audio = False
                if self.popup:
                    self.popup.hide()
                self.finish_processing()
                self.set_status(*value)
            elif event == "model_done":
                self.finish_model_job(*value)
            elif event == "model_progress":
                key, downloaded, total = value
                if self.model_job == ("download", key):
                    self.download_progress = downloaded, total
                    self.settings_page.update_download_progress()
            elif event == "text":
                key, duration, processing, text = value
                if text:
                    self.model_timings[key] = (duration, processing)
                    if duration > 0:
                        self.model_speed[key] = round(1000 * processing / duration)
                        self.root.after_idle(lambda: self.save_preferences(model_speed=self.model_speed.copy()))
                    self.elapsed.set(f"{format_seconds(processing)} с обработки")
                self.show_result(text)
            elif event == "error":
                self.finish_processing()
                self.set_status("Ошибка распознавания", value, "warning")
        self.root.after(30, self.poll)

    def own_windows(self):
        handles = {root_window(self.root.winfo_id(), 2)}
        if self.popup:
            handles.add(self.popup.hwnd)
        return handles

    def show_field_popup(self, target, cursor):
        if self.locked or not self.popup_enabled.is_set():
            return
        if target[0] in self.own_windows() or focused_window() != target:
            if self.popup and not self.popup.contains(cursor):
                self.popup.hide()
            return
        if self.popup is None:
            self.popup = FieldPopup(self, win_api)
        self.popup.show(target, cursor)

    def start_recording(self, target, *, test=False):
        if not self.selected_model:
            self.ready_status()
            self.open_settings("models")
            return
        if self.hardware.supports_int8 is False:
            self.set_status("Процессор несовместим", "Эта сборка требует поддержку CPU INT8.", "warning")
            return
        if not test and (target is None or target[0] in self.own_windows() or focused_window() != target):
            self.set_status("Выберите поле ввода", "Поставьте курсор в другом приложении.")
            return

        self.target = target
        self.cancel_model_unload()
        self.frames = []
        self.latest_audio_at = 0.0
        self.audio_status = []
        self.opening_audio = True
        self.set_status("Подключаем микрофон", "Ждём ответа от аудиоустройства.")
        self.refresh_controls()
        if self.popup:
            self.popup.refresh_button()
        Thread(target=self.open_microphone, args=(self.preferences.get("microphone"),), daemon=True).start()

    def open_microphone(self, name):
        stream = None

        def on_audio(data, frames, timing, status):
            if status:
                self.audio_status.append(str(status))
            self.frames.append(bytes(data))
            self.latest_audio_at = time.monotonic()

        try:
            with self.audio_lock:
                microphone = self.microphone_options().get(name) if name and name != self.default_microphone else None
                sample_rate = round(sd.query_devices(device=microphone, kind="input")["default_samplerate"])
                stream = sd.RawInputStream(
                    device=microphone, samplerate=sample_rate, channels=1, dtype="int16", callback=on_audio,
                )
                stream.start()
                if self.closing.is_set():
                    stream.close()
                    return
        except (sd.PortAudioError, ValueError) as error:
            if stream is not None:
                try:
                    stream.close()
                except sd.PortAudioError:
                    pass
            self.events.put(("audio_failed", ("Микрофон недоступен", str(error), "warning")))
            return
        self.events.put(("audio_opened", (stream, sample_rate)))

    def begin_capture(self, stream, sample_rate):
        self.opening_audio = False
        self.stream = stream
        self.sample_rate = sample_rate
        self.recording_started = time.monotonic()
        self.model_prefetch_error = None
        if self.model is None:
            self.model_prefetch = Thread(target=self.prefetch_recognition_model,
                                         args=(self.selected_model,), daemon=True)
            self.model_prefetch.start()
        if self.recognition_warmup is None:
            self.recognition_warmup = Thread(target=warm_recognition, daemon=True)
            self.recognition_warmup.start()
        self.refresh_controls()
        if self.target and self.popup_enabled.is_set() and focused_window() == self.target:
            if self.popup is None:
                self.popup = FieldPopup(self, win_api)
            if self.popup.target == self.target:
                self.popup.refresh_button()
            else:
                self.popup.show(self.target, self.root.winfo_pointerxy())
        elif self.popup:
            self.popup.hide()
        self.set_status("Идёт запись", f"Нажмите {hotkey_text(self.hotkey)} ещё раз или остановите запись кнопкой.",
                        "recording")
        self.update_elapsed()
        self.recording_timer = self.root.after(MAX_RECORDING_MS, self.stop_recording)

    def stop_recording(self, *, cancel=False):
        stream, self.stream = self.stream, None
        if stream is None:
            return
        if cancel:
            self.target = None
        if self.recording_timer is not None:
            self.root.after_cancel(self.recording_timer)
        self.recording_timer = None
        if self.elapsed_timer is not None:
            self.root.after_cancel(self.elapsed_timer)
        self.elapsed_timer = None
        self.elapsed.set("")
        if self.popup:
            self.popup.hide()
        self.busy = True
        self.refresh_controls()
        if cancel:
            self.set_status("Отменяем запись", "Останавливаем микрофон.")
        elif self.output_mode == "translate":
            self.set_status("Перевод на английский", "Обрабатываем запись на этом компьютере.")
        else:
            self.set_status("Распознавание", "Обрабатываем запись на этом компьютере.")
        Thread(target=self.finish_capture, args=(stream, self.sample_rate, cancel), daemon=True).start()

    def finish_capture(self, stream, sample_rate, cancel=False):
        close_error = None
        try:
            with self.audio_lock:
                stream.close()
        except sd.PortAudioError as error:
            close_error = str(error)
        if self.model_prefetch is not None:
            self.model_prefetch.join()
            self.model_prefetch = None
        if cancel:
            self.frames.clear()
            self.audio_status.clear()
            if close_error is None:
                self.events.put(("audio_cancelled", None))
                return
        if close_error is not None:
            self.events.put(("audio_failed", ("Ошибка микрофона", close_error, "warning")))
            return

        pcm = b"".join(self.frames)
        self.frames.clear()
        if len(pcm) < sample_rate // 2:
            self.events.put(("audio_failed", ("Запись слишком короткая", "Повторите диктовку.", "accent")))
            return
        if self.audio_status:
            self.events.put(("audio_failed", ("Запись прервалась", "Проверьте микрофон и повторите диктовку.",
                                              "warning")))
            return

        if self.model_prefetch_error is not None:
            self.events.put(("error", self.model_prefetch_error))
        else:
            self.transcribe(pcm, sample_rate)

    def prefetch_recognition_model(self, key):
        try:
            self.model = self.load_recognition_model(key)
        except Exception as error:
            self.model_prefetch_error = str(error)

    def load_recognition_model(self, key):
        from faster_whisper import WhisperModel

        try:
            return WhisperModel(str(model_path(key)), device="cpu", compute_type="int8",
                                local_files_only=True,
                                cpu_threads=min(8, max(1, (self.hardware.threads or 8) // 2)))
        except (OSError, RuntimeError) as error:
            raise RuntimeError(
                f"Не удалось открыть локальную модель. Скачайте её заново в настройках. {error}"
            ) from error

    def transcribe(self, pcm, sample_rate):
        try:
            started = time.monotonic()
            key = self.selected_model
            if self.recognition_warmup is not None:
                self.recognition_warmup.join()
            audio = BytesIO()
            with wave.open(audio, "wb") as wav:
                wav.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
                wav.writeframes(pcm)
            audio.seek(0)
            if self.model is None:
                self.model = self.load_recognition_model(key)
            segments, _ = self.model.transcribe(
                audio, language="ru", task=self.output_mode, vad_filter=True,
                beam_size=1, condition_on_previous_text=False,
            )
            text = " ".join(" ".join(segment.text.split()) for segment in segments if segment.text.strip())
            duration = len(pcm) / (sample_rate * 2)
            self.events.put(("text", (key, duration, time.monotonic() - started, text)))
        except Exception as error:
            self.events.put(("error", str(error)))

    def finish_processing(self):
        self.busy = False
        self.refresh_controls()
        self.schedule_model_unload()

    def show_result(self, text):
        if not text:
            self.finish_processing()
            self.set_status("Речь не распознана", "Проверьте микрофон и повторите диктовку.")
            return
        self.result.delete("1.0", "end")
        self.result.insert("1.0", text)
        self.copy_button.configure(state="normal")
        if self.target is None:
            self.set_status("Текст готов", "Расшифровку можно скопировать из этого окна.", "success")
            self.finish_processing()
        else:
            self.insert_result(text, time.monotonic() + 1)

    def insert_result(self, text, deadline):
        if focused_window() != self.target:
            self.set_status("Фокус изменился", "Скопируйте результат из этого окна.")
        elif any(key_state(key) & 0x8000 for key in (0x10, 0x11, 0x12, 0x5B, 0x5C, self.hotkey[1])):
            if time.monotonic() < deadline:
                self.root.after(30, self.insert_result, text, deadline)
                return
            self.set_status("Клавиши остались зажаты", "Скопируйте результат из этого окна.")
        elif focused_window() == self.target and type_unicode(text):
            self.set_status("Текст отправлен", "Проверьте результат в выбранном поле.", "success")
        else:
            self.set_status("Автоввод не завершился", "Проверьте поле. Полный текст доступен ниже.", "warning")
        self.finish_processing()

    def copy_result(self):
        text = self.result.get("1.0", "end-1c")
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.copy_button.configure(text=" Скопировано")
            self.root.after(1200, lambda: self.copy_button.configure(text=" Скопировать"))

    def close(self):
        self.closing.set()
        self.cancel_model_unload()
        if self.hotkey_thread:
            post_thread_message(self.hotkey_thread, WM_QUIT, 0, 0)
        if self.tray:
            self.tray.close()
        try:
            if self.stream is not None:
                with self.audio_lock:
                    self.stream.close()
        finally:
            self.root.destroy()
            for icon in self.window_icons:
                destroy_icon(icon)


if __name__ == "__main__":
    identify_app(APP_ID)
    window = tk.Tk()
    window.withdraw()
    C.set_last_error(0)
    mutex = create_mutex(None, False, "Local\\Dictation.App")
    already_open = C.get_last_error() == 183
    try:
        if not mutex or already_open:
            messagebox.showinfo(APP_NAME, "Приложение уже открыто или его сейчас обновляют.")
            window.destroy()
        else:
            Dictation(window)
            window.deiconify()
            window.mainloop()
    finally:
        if mutex:
            close_handle(mutex)
