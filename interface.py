"""Tk widgets and themes for Dictation."""
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk

from hardware import format_seconds, model_advice
from model_store import MODELS, incomplete_path


@dataclass(frozen=True)
class Palette:
    background: str
    surface: str
    foreground: str
    muted: str
    border: str
    control: str
    hover: str
    accent: str
    accent_ink: str
    success: str
    warning: str
    recording: str


@dataclass(frozen=True)
class ModelRow:
    summary: ttk.Label
    action: ttk.Button
    delete: ttk.Button
    timing: ttk.Label
    metrics: tk.Canvas
    transfer: ttk.Frame
    transfer_note: ttk.Label
    transfer_bar: ttk.Progressbar


THEMES = {
    "Тёмная": Palette("#12151D", "#1B202B", "#F1F4FC", "#AAB4C8", "#363F52", "#272E3E",
                     "#333E54", "#A6BEFF", "#14274D", "#90E2BB", "#FFCE94", "#FFADB7"),
    "Светлая": Palette("#F1F4FA", "#FFFFFF", "#202941", "#53627E", "#D7DFED", "#E9EEFA",
                      "#DCE6FA", "#2858BD", "#FFFFFF", "#186449", "#854B13", "#9D3247"),
    "Сиреневая": Palette("#1A1725", "#242034", "#F6F0FF", "#C0B5D3", "#453B5B", "#302844",
                         "#42365A", "#D2B9FF", "#31204B", "#9CDFBC", "#FFCB92", "#FFB1C5"),
}

FONT = "Segoe UI"
MODEL_IDLE_OPTIONS = {30: "30 секунд", 60: "1 минута", 180: "3 минуты", 0: "Не выгружать"}


def configure_styles(style, colors):
    style.theme_use("clam")
    style.configure("TFrame", background=colors.background)
    style.configure("Soft.Card.TFrame", background=colors.surface, borderwidth=0, relief="flat")
    style.configure("Surface.TFrame", background=colors.surface)
    style.configure("TLabel", background=colors.background, foreground=colors.foreground,
                    font=(FONT, 10))
    for name, background in (("", colors.background), ("Surface.", colors.surface)):
        style.configure(name + "Muted.TLabel", foreground=colors.muted, background=background)
        style.configure(name + "Heading.TLabel", background=background, font=(FONT, 13, "bold"))
    style.configure("Language.TLabel", background=colors.surface, font=(FONT, 11, "bold"))
    style.configure("Language.Result.TLabel", background=colors.surface, foreground=colors.accent,
                    font=(FONT, 11, "bold"))
    style.configure("TCheckbutton", background=colors.background, foreground=colors.foreground,
                    indicatorbackground=colors.surface, indicatorforeground=colors.accent)
    style.map("TCheckbutton", background=[("active", colors.background)],
              foreground=[("disabled", colors.muted)])
    style.configure("Title.TLabel", font=(FONT, 19, "bold"))
    style.configure("SettingsTitle.TLabel", font=(FONT, 20, "bold"))
    for name, foreground in (("accent", colors.accent), ("success", colors.success),
                             ("warning", colors.warning), ("recording", colors.recording)):
        style.configure(f"{name}.Status.TLabel", background=colors.surface,
                        foreground=colors.foreground if name == "accent" else foreground,
                        font=(FONT, 22, "bold"))

    for name, foreground in (("success", colors.success), ("warning", colors.warning)):
        style.configure(f"{name}.Compatibility.TFrame", background=colors.surface,
                        borderwidth=1, relief="solid", bordercolor=foreground,
                        lightcolor=foreground, darkcolor=foreground)
        style.configure(f"{name}.Compatibility.TLabel", background=colors.surface,
                        foreground=foreground, font=(FONT, 10, "bold"))

    for name, background, foreground in (
        ("TButton", colors.control, colors.foreground),
        ("Primary.TButton", colors.accent, colors.accent_ink),
        ("Record.TButton", colors.recording, colors.accent_ink),
        ("Nav.TButton", colors.background, colors.foreground),
        ("Quiet.TButton", colors.surface, colors.muted),
        ("Outline.TButton", colors.background, colors.foreground),
        ("Danger.TButton", colors.background, colors.recording),
    ):
        border = colors.border if name in ("TButton", "Quiet.TButton", "Outline.TButton") else background
        style.configure(name, background=background, foreground=foreground, bordercolor=border,
                        lightcolor=background, darkcolor=background, relief="flat", borderwidth=1,
                        padding=(13, 8), font=(FONT, 10, "bold"))
        hover = background if name in ("Primary.TButton", "Record.TButton") else colors.hover
        style.map(name, background=[("disabled", colors.surface), ("active", hover)],
                  foreground=[("disabled", colors.muted),
                              ("!disabled", foreground)])
    style.configure("Primary.TButton", padding=(17, 10))
    style.configure("Record.TButton", padding=(17, 10))
    style.configure("Divider.TFrame", background=colors.border)
    style.configure("Surface.TCheckbutton", background=colors.surface, focuscolor=colors.accent,
                    bordercolor=colors.border, lightcolor=colors.border, darkcolor=colors.border,
                    padding=(0, 4))
    style.map("Surface.TCheckbutton", background=[("active", colors.surface)],
              indicatorbackground=[("selected", colors.accent), ("!selected", colors.control)],
              indicatorforeground=[("selected", colors.accent_ink)])
    style.configure("TCombobox", fieldbackground=colors.surface, foreground=colors.foreground,
                    background=colors.control, arrowcolor=colors.foreground, padding=4)
    style.map("TCombobox", fieldbackground=[("readonly", colors.surface)],
              foreground=[("readonly", colors.foreground)],
              selectbackground=[("readonly", colors.control)],
              selectforeground=[("readonly", colors.foreground)])
    style.layout("Soft.TCombobox", [
        ("Combobox.field", {"sticky": "nswe", "children": [
            ("Combobox.downarrow", {"side": "right", "sticky": "ns"}),
            ("Combobox.padding", {"sticky": "nswe", "children": [
                ("Combobox.textarea", {"sticky": "nswe"})]})]})])
    style.configure("Soft.TCombobox", background=colors.control, bordercolor=colors.control,
                    lightcolor=colors.control, darkcolor=colors.control, arrowcolor=colors.muted,
                    arrowsize=13, padding=(10, 7), relief="flat")
    style.map("Soft.TCombobox", fieldbackground=[("readonly", colors.control)],
              bordercolor=[("focus", colors.accent), ("!focus", colors.control)],
              selectbackground=[("readonly", colors.control)])
    style.configure("Vertical.TScrollbar", background=colors.control, troughcolor=colors.surface,
                    bordercolor=colors.surface, arrowcolor=colors.foreground)
    style.configure("Soft.Vertical.TScrollbar", troughcolor=colors.background,
                    bordercolor=colors.background)
    style.configure("Horizontal.TProgressbar", background=colors.accent,
                    troughcolor=colors.control, bordercolor=colors.border)


class SettingsPage(ttk.Frame):
    def __init__(self, app):
        super().__init__(app.root, padding=(22, 17))
        self.app = app
        heading = ttk.Frame(self)
        heading.pack(fill="x", pady=(0, 15))
        ttk.Label(heading, text="Настройки", style="SettingsTitle.TLabel").pack(side="left")
        ttk.Button(heading, text="К диктовке", style="Soft.Outline.TButton",
                   command=app.show_main).pack(side="right")
        developer_tab = ttk.Button(heading, text="Разработчикам",
                                   command=lambda: self.show_page("developer"))
        developer_tab.pack(side="right", padx=(0, 5))
        tabs = ttk.Frame(self)
        tabs.pack(fill="x", pady=(0, 12))
        panel = ttk.Frame(self)
        panel.pack(fill="both", expand=True)
        panel.rowconfigure(0, weight=1)
        panel.columnconfigure(0, weight=1)
        self.pages = {}
        self.tabs = {}
        self.model_rows = {}
        self.metric_values = {}
        self.scroll_timer = None
        self.scroll_target = None
        sections = [("general", " Основные", "sliders"), ("models", " Модели", "layers")]
        if app.installed_copy:
            sections.append(("application", " Приложение", "settings"))
        for page, title, icon in sections:
            button = ttk.Button(tabs, text=title, width=11,
                                command=lambda page=page: self.show_page(page))
            button.pack(side="left", padx=(0, 6))
            self.tabs[page] = button, icon
            self.pages[page] = ttk.Frame(panel)
            self.pages[page].grid(row=0, column=0, sticky="nsew")
        self.tabs["developer"] = developer_tab, "settings"
        developer = self.pages["developer"] = ttk.Frame(panel)
        developer.grid(row=0, column=0, sticky="nsew")
        diagnostic = ttk.Frame(developer, style="Soft.Card.TFrame", padding=(17, 15))
        diagnostic.pack(fill="x")
        ttk.Label(diagnostic, text="Технический журнал", style="Surface.Heading.TLabel").pack(anchor="w")
        self.developer_log_note = tk.StringVar()
        ttk.Label(diagnostic, textvariable=self.developer_log_note, style="Surface.Muted.TLabel",
                  wraplength=355).pack(anchor="w", pady=(5, 10))
        self.developer_log_button = ttk.Button(diagnostic, style="Soft.TButton",
                                               command=app.toggle_developer_logging)
        self.developer_log_button.pack(anchor="w")
        self.refresh_developer_log()
        self.page = None

        general = self.pages["general"]
        look = ttk.Frame(general, style="Soft.Card.TFrame", padding=(17, 15))
        look.pack(fill="x")
        ttk.Label(look, text="Цветовая тема", style="Surface.Heading.TLabel").pack(anchor="w")
        swatches = ttk.Frame(look, style="Surface.TFrame")
        swatches.pack(fill="x", pady=(8, 0))
        self.tiles = {}
        for i, name in enumerate(THEMES):
            swatches.columnconfigure(i, weight=1, uniform="swatches")
            button = ttk.Button(swatches, text=name, command=lambda name=name: app.change_theme(name))
            button.grid(row=0, column=i, padx=(0 if i == 0 else 6, 0), sticky="ew")
            self.tiles[name] = button

        audio = ttk.Frame(general, style="Soft.Card.TFrame", padding=(17, 15))
        audio.pack(fill="x", before=look, pady=(0, 10))
        ttk.Label(audio, text="Микрофон", style="Surface.Heading.TLabel").pack(anchor="w", pady=(0, 8))
        self.microphone = ttk.Combobox(audio, style="Soft.TCombobox", state="readonly",
                                       postcommand=app.refresh_microphones)
        self.set_microphones(app.microphones)
        self.microphone.pack(fill="x")
        self.microphone.bind("<<ComboboxSelected>>", lambda _: app.change_microphone(self.microphone.get()))
        self.popup = tk.BooleanVar(self, value=app.popup_enabled.is_set())
        self.popup_toggle = ttk.Checkbutton(audio, style="Surface.TCheckbutton",
                                           text="Показывать миниатюру рядом с полем ввода",
                                           variable=self.popup, command=lambda: app.change_field_popup(self.popup.get()))
        self.popup_toggle.pack(anchor="w", pady=(9, 0))
        self.popup_note = ttk.Label(audio, style="Surface.Muted.TLabel",
                                   text="Плавающая кнопка недоступна на этом компьютере.")

        hotkeys = ttk.Frame(general, style="Soft.Card.TFrame", padding=(17, 15))
        hotkeys.pack(fill="x", before=look, pady=(0, 10))
        hotkey_row = ttk.Frame(hotkeys, style="Surface.TFrame")
        hotkey_row.pack(fill="x")
        self.hotkey_row = hotkey_row
        ttk.Label(hotkey_row, text="Горячая клавиша", style="Surface.Heading.TLabel").pack(side="left")
        self.capturing_hotkey = False
        self.hotkey_draft = None
        self.hotkey_note = tk.StringVar()
        self.current_hotkey = tk.StringVar()
        ttk.Label(hotkey_row, textvariable=self.current_hotkey, style="Surface.Muted.TLabel").pack(side="right")
        self.hotkey_choices = ttk.Frame(hotkeys, style="Surface.TFrame")
        self.hotkey_choices.pack(fill="x", pady=(8, 0))
        self.preset_buttons = {}
        for combo, label in app.hotkey_presets:
            button = ttk.Button(self.hotkey_choices, text=label, style="Soft.Quiet.TButton",
                                command=lambda combo=combo: self.submit_hotkey(combo))
            button.pack(side="left", padx=(0, 5))
            self.preset_buttons[combo] = button
        self.custom_hotkey_button = ttk.Button(self.hotkey_choices, text="Своё…", style="Soft.Outline.TButton",
                                               command=self.start_hotkey_capture)
        self.custom_hotkey_button.pack(side="left")
        self.hotkey_editor = ttk.Frame(hotkeys, style="Surface.TFrame")
        self.hotkey_button = ttk.Button(self.hotkey_editor, style="Soft.TButton")
        self.hotkey_button.configure(command=self.hotkey_button.focus_set)
        self.hotkey_button.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.hotkey_button.bind("<KeyPress>", self.read_hotkey)
        self.save_hotkey_button = ttk.Button(self.hotkey_editor, text="Сохранить", style="Soft.Primary.TButton",
                                              command=self.save_hotkey_draft)
        self.save_hotkey_button.pack(side="left", padx=(0, 5))
        self.cancel_hotkey_button = ttk.Button(self.hotkey_editor, text="Отмена", style="Soft.Quiet.TButton",
                                                command=self.cancel_hotkey)
        self.cancel_hotkey_button.pack(side="left")
        app.root.bind("<Escape>", self.escape_hotkey, add="+")
        ttk.Label(hotkeys, textvariable=self.hotkey_note, style="Surface.Muted.TLabel",
                  wraplength=415).pack(anchor="w", pady=(5, 0))
        self.show_hotkey(app.hotkey_label.get().strip(), "")

        self.uninstall = None
        if app.installed_copy:
            management = ttk.Frame(self.pages["application"], style="Soft.Card.TFrame", padding=(17, 15))
            management.pack(fill="x")
            ttk.Label(management, text="Удаление", style="Surface.Heading.TLabel").pack(anchor="w")
            ttk.Label(management, text="Вместе с приложением удалятся скачанные модели, настройки и ярлык.",
                      style="Surface.Muted.TLabel", wraplength=380).pack(anchor="w", pady=(5, 12))
            self.uninstall = app.art.attach(ttk.Button(management, text=" Удалить приложение…",
                                                       style="Soft.Danger.TButton", command=app.uninstall),
                                             "trash", "danger")
            self.uninstall.pack(anchor="w")

        models = self.pages["models"]
        host = ttk.Frame(models, style="Soft.Card.TFrame", padding=(15, 12))
        host.pack(fill="x", pady=(0, 10))
        model_header = ttk.Frame(host, style="Surface.TFrame")
        model_header.pack(fill="x")
        app.art.attach(ttk.Label(model_header, text=" Ваш компьютер", style="Surface.Heading.TLabel"),
                       "chip", "accent").pack(side="left")
        self.restart_model_button = ttk.Button(model_header, text="Перезапустить модель",
                                               style="Soft.TButton", command=app.restart_model)
        self.restart_model_button.pack(side="right")
        machine = ttk.Label(host, text=app.hardware.summary, style="Surface.Muted.TLabel", wraplength=450)
        machine.pack(fill="x", pady=(3, 0))
        memory = ttk.Frame(host, style="Surface.TFrame")
        memory.pack(fill="x", pady=(9, 0))
        ttk.Label(memory, text="Выгрузка при простое", style="Surface.Muted.TLabel").pack(side="left")
        self.model_idle = ttk.Combobox(memory, values=list(MODEL_IDLE_OPTIONS.values()), width=15,
                                       style="Soft.TCombobox", state="readonly")
        self.model_idle.set(MODEL_IDLE_OPTIONS[app.model_idle_seconds])
        self.model_idle.pack(side="right")
        self.model_idle.bind("<<ComboboxSelected>>", self.change_model_idle)
        self.model_memory_note = tk.StringVar()
        ttk.Label(host, textvariable=self.model_memory_note, style="Surface.Muted.TLabel").pack(
            anchor="w", pady=(3, 0))
        self.progress = ttk.Progressbar(models, mode="indeterminate")
        self.operation_text = tk.StringVar(value="")
        ttk.Label(models, textvariable=self.operation_text, style="Muted.TLabel",
                  wraplength=560).pack(side="bottom", anchor="w", pady=(3, 0))
        viewport = ttk.Frame(models)
        viewport.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(viewport, highlightthickness=0, borderwidth=0, yscrollincrement=1)
        scrollbar = ttk.Scrollbar(viewport, orient="vertical", style="Soft.Vertical.TScrollbar",
                                  command=self.scrollbar_moved)
        scrollbar.pack(side="right", fill="y", padx=(2, 0))
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.models = ttk.Frame(self.canvas)
        self.model_window = self.canvas.create_window((0, 0), window=self.models, anchor="nw")
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(self.model_window, width=event.width))
        self.models.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox(self.model_window)))
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            app.root.bind(sequence, self.scroll_models, add="+")
        self.build_models()
        self.show_page("general")
        self.apply_theme()

    def show_page(self, page):
        if self.page != page:
            if page != "general":
                self.cancel_hotkey()
            self.stop_scroll()
            self.page = page
            self.pages[page].tkraise()
            self.update_tabs()
        if self.app.showing_settings:
            self.tabs[page][0].focus_set()
        self.sync_progress()

    def update_tabs(self):
        for key, (button, icon) in self.tabs.items():
            active = key == self.page
            button.configure(style="Soft.Tab.Primary.TButton" if active else "Soft.Nav.TButton")
            self.app.art.attach(button, icon, "ink" if active else "normal")

    def apply_theme(self):
        app = self.app
        self.canvas.configure(background=app.colors.background)
        for name, button in self.tiles.items():
            button.configure(style="Soft.Primary.TButton" if name == app.theme else "Soft.Quiet.TButton")
        self.update_tabs()
        for key in self.model_rows:
            self.draw_model_metrics(key)

    def set_microphones(self, devices):
        current = self.app.preferences.get("microphone")
        self.microphone.configure(values=list(devices))
        self.microphone.set(current if current in devices else self.app.default_microphone)

    def refresh_developer_log(self):
        enabled = self.app.developer_logging
        self.developer_log_button.configure(text="Выключить запись логов" if enabled else "Включить запись логов")
        self.developer_log_note.set(
            "Запись включена. Технические события сохраняются локально в developer.log."
            if enabled else "Запись выключена.")

    def show_hotkey(self, combo, note):
        self.current_hotkey.set(combo)
        self.hotkey_note.set(note)
        self.refresh_hotkey()

    def refresh_hotkey(self):
        app = self.app
        state = "disabled" if app.locked or app.hotkey_pending else "normal"
        for combo, button in self.preset_buttons.items():
            button.configure(style="Soft.TButton" if combo == app.hotkey else "Soft.Quiet.TButton", state=state)
        self.custom_hotkey_button.configure(state=state)

    def start_hotkey_capture(self):
        if self.app.locked or self.app.hotkey_pending:
            return
        self.capturing_hotkey = True
        self.hotkey_draft = None
        self.hotkey_button.configure(text="Нажмите клавиши…")
        self.save_hotkey_button.configure(state="disabled")
        self.hotkey_choices.pack_forget()
        self.hotkey_editor.pack(fill="x", pady=(8, 0), after=self.hotkey_row)
        self.hotkey_note.set("Ctrl, Alt или Shift + буква, цифра, F-клавиша или пробел.")
        self.hotkey_button.focus_set()

    def cancel_hotkey(self):
        if self.capturing_hotkey:
            self.capturing_hotkey = False
            self.hotkey_draft = None
            self.hotkey_editor.pack_forget()
            self.hotkey_choices.pack(fill="x", pady=(8, 0), after=self.hotkey_row)
            self.show_hotkey(self.app.hotkey_label.get().strip(), "")
            if self.app.showing_settings and self.page == "general":
                self.custom_hotkey_button.focus_set()

    def escape_hotkey(self, _event):
        if self.capturing_hotkey:
            self.cancel_hotkey()
            return "break"

    def set_hotkey_draft(self, combo):
        self.hotkey_draft = combo
        self.hotkey_button.configure(text=self.app.describe_hotkey(combo))
        self.save_hotkey_button.configure(state="normal")
        self.hotkey_note.set("Нажмите «Сохранить» или «Отмена».")

    def save_hotkey_draft(self):
        if self.hotkey_draft is not None:
            self.submit_hotkey(self.hotkey_draft)

    def submit_hotkey(self, combo):
        self.cancel_hotkey()
        note = "Проверяем сочетание…" if self.app.request_hotkey(combo) else "Попробуйте ещё раз."
        self.show_hotkey(self.app.hotkey_label.get().strip(), note)

    def read_hotkey(self, event):
        if not self.capturing_hotkey:
            return
        if event.keysym == "Escape":
            self.cancel_hotkey()
        elif event.keysym in ("Tab", "ISO_Left_Tab"):
            return
        elif event.keysym == "Return" and self.hotkey_draft is not None:
            self.save_hotkey_draft()
        elif not event.keysym.startswith(("Control_", "Alt_", "Shift_")):
            combo = self.app.capture_hotkey(event.keycode, event.state)
            if combo is None:
                self.hotkey_note.set("Удерживайте Ctrl, Alt или Shift и нажмите вторую клавишу.")
            else:
                self.set_hotkey_draft(combo)
        return "break"

    def scroll_models(self, event):
        if self.page != "models" or not self.app.showing_settings:
            return
        x, y = self.canvas.winfo_rootx(), self.canvas.winfo_rooty()
        if not (x <= event.x_root < x + self.canvas.master.winfo_width()
                and y <= event.y_root < y + self.canvas.winfo_height()):
            return
        wheel = {4: 120, 5: -120}.get(event.num, event.delta)
        if not wheel:
            return
        height, maximum = self.scroll_extent()
        start = self.canvas.yview()[0] * height if self.scroll_target is None else self.scroll_target
        self.scroll_target = min(maximum, max(0, start - 54 * wheel / 120))
        if self.scroll_timer is None:
            self.advance_scroll()
        return "break"

    def scroll_extent(self):
        bounds = self.canvas.bbox(self.model_window)
        height = max(1, bounds[3] - bounds[1]) if bounds else 1
        return height, max(0, height - self.canvas.winfo_height())

    def advance_scroll(self):
        self.scroll_timer = None
        height, maximum = self.scroll_extent()
        target = min(self.scroll_target, maximum)
        current = self.canvas.yview()[0] * height
        remaining = target - current
        if abs(remaining) <= 3:
            self.canvas.yview_moveto(target / height)
            self.scroll_target = None
        else:
            self.canvas.yview_moveto((current + remaining * 0.6) / height)
            self.scroll_timer = self.after(12, self.advance_scroll)

    def stop_scroll(self):
        if self.scroll_timer is not None:
            self.after_cancel(self.scroll_timer)
        self.scroll_timer = None
        self.scroll_target = None

    def scrollbar_moved(self, *args):
        self.stop_scroll()
        if args[0] == "scroll" and args[2] == "units":
            self.canvas.yview_scroll(18 * int(args[1]), "units")
        else:
            self.canvas.yview(*args)

    def refresh(self):
        app = self.app
        if app.locked:
            self.cancel_hotkey()
        self.refresh_hotkey()
        if self.uninstall is not None:
            self.uninstall.configure(state="disabled" if app.locked else "normal")
        self.microphone.configure(state="disabled" if app.locked else "readonly")
        self.restart_model_button.configure(
            state="normal" if not app.locked and app.selected_model in app.available_models else "disabled")
        self.model_memory_note.set("Модель в памяти" if app.model is not None else "Модель не загружена в память")
        self.popup_toggle.configure(state="disabled" if app.field_error else "normal")
        if app.field_error and not self.popup_note.winfo_manager():
            self.popup_note.pack(anchor="w", pady=(5, 0))
        self.operation_text.set(app.model_message)
        self.sync_progress()
        self.update_download_progress()

        for key, row in self.model_rows.items():
            self.draw_model_metrics(key)
            present = key in app.available_models
            active = key == app.selected_model
            state = "Используется" if active else ("Скачана" if present else "Доступна для скачивания")
            row.summary.configure(text=f"{MODELS[key].summary} · {state}")
            row.delete.configure(state="disabled" if app.locked else "normal")
            if present or incomplete_path(key).exists():
                if not row.delete.winfo_manager():
                    row.delete.pack(side="right", padx=(5, 0), before=row.action)
            else:
                row.delete.pack_forget()
            action = "Выбрана" if active else ("Выбрать" if present else "Скачать")
            row.action.configure(text=f" {action}", style="Soft.TButton" if present else "Soft.Primary.TButton",
                                 state="disabled" if active or app.locked else "normal")
            icon = "download" if not present else ("check" if active else "arrow")
            app.art.attach(row.action, icon, "muted" if present else "ink")
            timing = app.model_timings.get(key)
            if timing:
                duration, processing = timing
                row.timing.configure(text=f"Последняя диктовка  {format_seconds(duration)} с записи → "
                                          f"{format_seconds(processing)} с обработки")
                if not row.timing.winfo_manager():
                    row.timing.pack(anchor="w")

    def sync_progress(self):
        visible = self.progress.winfo_manager()
        if (self.app.model_job and self.app.model_job[0] != "download"
                and self.app.showing_settings and self.page == "models"):
            if not visible:
                self.progress.pack(fill="x", side="bottom", pady=(3, 0), before=self.canvas.master)
                self.progress.start(36)
        elif visible:
            self.progress.stop()
            self.progress.pack_forget()

    def update_download_progress(self):
        job = self.app.model_job
        active = job[1] if job and job[0] == "download" else None
        for key, row in self.model_rows.items():
            if key != active:
                if row.transfer.winfo_manager():
                    row.transfer_bar.stop()
                    row.transfer_bar.configure(mode="determinate", value=0)
                    row.transfer.pack_forget()
                continue
            if not row.transfer.winfo_manager():
                row.transfer.pack(fill="x", pady=(5, 0), before=row.metrics.master)
            downloaded, total = self.app.download_progress or (0, None)
            if total:
                percent = min(99, downloaded * 100 // total)
                text = (f"Проверяем файлы · {total/1e6:.1f} МБ" if downloaded >= total
                        else f"{percent}% · {downloaded/1e6:.1f} из {total/1e6:.1f} МБ")
                if str(row.transfer_bar.cget("mode")) != "determinate":
                    row.transfer_bar.stop()
                row.transfer_bar.configure(mode="determinate", value=percent)
            else:
                text = f"Загружено {downloaded/1e6:.1f} МБ" if downloaded else "Подключаемся к серверу…"
                if str(row.transfer_bar.cget("mode")) != "indeterminate":
                    row.transfer_bar.configure(mode="indeterminate")
                    row.transfer_bar.start(45)
            row.transfer_note.configure(text=text.replace(".", ","))

    def build_models(self):
        app = self.app
        for key, model in MODELS.items():
            row = ttk.Frame(self.models, style="Soft.Card.TFrame", padding=(14, 10))
            row.pack(fill="x", pady=(0, 7))
            top = ttk.Frame(row, style="Surface.TFrame")
            top.pack(fill="x")
            info = ttk.Frame(top, style="Surface.TFrame")
            ttk.Label(info, text=f"{model.name}  ·  {model.size}", style="Surface.Heading.TLabel",
                      wraplength=215).pack(fill="x")
            summary = ttk.Label(info, style="Surface.Muted.TLabel", wraplength=215)
            summary.pack(fill="x")
            ttk.Label(info, text="Русский текст · Перевод на английский",
                      style="Surface.Muted.TLabel", wraplength=215).pack(fill="x", pady=(3, 0))
            delete = app.art.attach(ttk.Button(top, text=" Удалить", style="Soft.Danger.TButton",
                                               command=lambda key=key: app.confirm_model_removal(key)),
                                    "trash", "danger")
            button = ttk.Button(top, command=lambda key=key: self.select_model(key))
            button.pack(side="right")
            info.pack(side="left", fill="x", expand=True, padx=(0, 7))

            transfer = ttk.Frame(row, style="Surface.TFrame")
            transfer_note = ttk.Label(transfer, style="Surface.Muted.TLabel")
            transfer_note.pack(anchor="w", pady=(0, 4))
            transfer_bar = ttk.Progressbar(transfer, mode="determinate")
            transfer_bar.pack(fill="x")
            lower = ttk.Frame(row, style="Surface.TFrame")
            lower.pack(fill="x", pady=(5, 0))
            toggle = ttk.Button(lower, text="Подробнее", style="Soft.Quiet.TButton")
            toggle.pack(side="left")
            metrics = tk.Canvas(lower, width=150, height=65, highlightthickness=0, borderwidth=0,
                                takefocus=False)
            metrics.pack(side="right")
            details = ttk.Frame(row, style="Surface.TFrame")
            toggle.configure(command=lambda details=details, toggle=toggle:
                             self.toggle_model_details(details, toggle))
            ttk.Label(details, text=f"Рекомендуемый CPU  {model.cpu}",
                      style="Surface.Muted.TLabel").pack(anchor="w")
            ttk.Label(details, text=f"Ориентир  {model.threads}+ потоков · {model.ram_gib} ГиБ ОЗУ · AVX2",
                      style="Surface.Muted.TLabel").pack(anchor="w")
            ttk.Label(details, text="Совместимость  Windows x64 · CTranslate2 CPU INT8",
                      style="Surface.Muted.TLabel").pack(anchor="w")
            tone, message, estimate = model_advice(app.hardware, model)
            outline = ttk.Frame(details, style=f"{tone}.Compatibility.TFrame", padding=(7, 3))
            outline.pack(anchor="w", pady=(6, 3))
            badge = ttk.Label(outline, text=f" {message}", style=f"{tone}.Compatibility.TLabel")
            app.art.attach(badge, "check" if tone == "success" else "warning",
                           "success" if tone == "success" else "normal").pack()
            ttk.Label(details, text=estimate, style="Surface.Muted.TLabel",
                      wraplength=515).pack(anchor="w")
            timing = ttk.Label(details, style="Surface.Muted.TLabel", wraplength=430)
            self.model_rows[key] = ModelRow(summary, button, delete, timing, metrics,
                                            transfer, transfer_note, transfer_bar)

    def draw_model_metrics(self, key):
        colors = self.app.colors
        milliseconds = self.app.model_speed.get(key)
        state = colors, milliseconds
        if self.metric_values.get(key) == state:
            return
        self.metric_values[key] = state
        canvas = self.model_rows[key].metrics
        canvas.configure(background=colors.surface)
        canvas.delete("all")
        for x, value, unit, caption, ink in (
            (34, f"{MODELS[key].speed_rating}/5", "", "Скорость", colors.accent),
            (110, str(milliseconds) if milliseconds is not None else "—", "мс",
             "на 1 с речи" if milliseconds is not None else "Нет замера", colors.foreground),
        ):
            canvas.create_oval(x-22, 1, x+22, 45, fill=colors.control, outline=colors.border)
            size = 8 if len(value) > 4 else 10
            canvas.create_text(x, 19 if unit else 23, text=value, fill=ink, font=(FONT, size, "bold"))
            if unit:
                canvas.create_text(x, 33, text=unit, fill=colors.muted, font=(FONT, 8))
            canvas.create_text(x, 56, text=caption, fill=colors.muted, font=(FONT, 8))

    def select_model(self, key):
        if key in self.app.available_models:
            self.app.choose_model(key)
        else:
            self.app.start_model_job("download", key)

    @staticmethod
    def toggle_model_details(details, button):
        if details.winfo_manager():
            details.pack_forget()
            button.configure(text="Подробнее")
        else:
            details.pack(fill="x", pady=(8, 0))
            button.configure(text="Скрыть детали")
    def change_model_idle(self, _event):
        index = self.model_idle.current()
        if index >= 0:
            self.app.change_model_idle(tuple(MODEL_IDLE_OPTIONS)[index])

