"""Windows notification icon for the running Dictation application."""
import ctypes as C
from ctypes import wintypes as W

NIM_ADD, NIM_DELETE, NIM_SETVERSION = 0, 2, 4
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_SHOWTIP = 1, 2, 4, 0x80
TRAY_MESSAGE = 0x8002
NOTIFYICON_VERSION_4 = 4
ICON_ID = 1
APP_ID = "Dictation.Desktop.App"
APP_NAME = "VoiceLine"


class NotifyIconData(C.Structure):
    _fields_ = [
        ("size", W.DWORD), ("window", W.HWND), ("id", W.UINT), ("flags", W.UINT),
        ("callback", W.UINT), ("icon", W.HICON), ("tip", W.WCHAR * 128), ("state", W.DWORD),
        ("mask", W.DWORD), ("info", W.WCHAR * 256), ("version", W.UINT),
        ("title", W.WCHAR * 64), ("info_flags", W.DWORD), ("guid", C.c_ubyte * 16),
        ("balloon_icon", W.HICON),
    ]


SubclassProc = C.WINFUNCTYPE(
    C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM, C.c_size_t, C.c_size_t,
)


def bind(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = arguments
    return function


shell = C.WinDLL("shell32")
controls = C.WinDLL("comctl32")
windows = C.WinDLL("user32")
identify_app = bind(shell, "SetCurrentProcessExplicitAppUserModelID", C.c_long, W.LPCWSTR)
notify = bind(shell, "Shell_NotifyIconW", W.BOOL, W.DWORD, C.POINTER(NotifyIconData))
load_image = bind(windows, "LoadImageW", W.HANDLE, W.HINSTANCE, W.LPCWSTR,
                  W.UINT, C.c_int, C.c_int, W.UINT)
destroy_icon = bind(windows, "DestroyIcon", W.BOOL, W.HICON)
metrics = bind(windows, "GetSystemMetricsForDpi", C.c_int, C.c_int, W.UINT)
window_dpi = bind(windows, "GetDpiForWindow", W.UINT, W.HWND)
register_message = bind(windows, "RegisterWindowMessageW", W.UINT, W.LPCWSTR)
set_subclass = bind(controls, "SetWindowSubclass", W.BOOL, W.HWND, SubclassProc, C.c_size_t, C.c_size_t)
remove_subclass = bind(controls, "RemoveWindowSubclass", W.BOOL, W.HWND, SubclassProc, C.c_size_t)
default_subclass = bind(controls, "DefSubclassProc", C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
send_message = bind(windows, "SendMessageW", C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)


def install_window_icons(window, icon_path):
    """Set separate native icons for the caption and the app's taskbar button."""
    dpi = window_dpi(window) or 96
    result = []
    for kind, design_size in ((0, 16), (1, 24)):
        size = round(design_size * dpi / 96)
        icon = load_image(None, str(icon_path), 1, size, size, 0x0010)
        if icon:
            send_message(window, 0x0080, kind, icon)
            result.append(icon)
    return result


class TrayIcon:
    def __init__(self, window, icon_path, events):
        self.window = window
        self.events = events
        self.ready = False
        self.hooked = False
        self.taskbar_created = register_message("TaskbarCreated")
        dpi = window_dpi(window) or 96
        self.icon = load_image(None, str(icon_path), 1, metrics(49, dpi), metrics(50, dpi), 0x0010)
        self.callback = SubclassProc(self.handle_message)
        self.data = NotifyIconData(
            size=C.sizeof(NotifyIconData), window=window, id=ICON_ID,
            flags=NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP,
            callback=TRAY_MESSAGE, icon=self.icon, tip=APP_NAME, version=NOTIFYICON_VERSION_4,
        )
        if self.icon:
            self.hooked = bool(set_subclass(window, self.callback, ICON_ID, 0))
            if self.hooked:
                self.add()

    def add(self):
        self.ready = bool(notify(NIM_ADD, C.byref(self.data)))
        if self.ready:
            notify(NIM_SETVERSION, C.byref(self.data))

    def handle_message(self, window, message, wparam, lparam, subclass_id, ref_data):
        if message == TRAY_MESSAGE:
            event = lparam & 0xFFFF
            if event in (0x0202, 0x0400, 0x0401):  # Mouse activation, NIN_SELECT, NIN_KEYSELECT
                self.events.put(("tray_open", None))
            return 0
        if message == self.taskbar_created:
            self.add()
        return default_subclass(window, message, wparam, lparam)

    def close(self):
        if self.ready:
            notify(NIM_DELETE, C.byref(self.data))
            self.ready = False
        if self.hooked:
            remove_subclass(self.window, self.callback, ICON_ID)
            self.hooked = False
        if self.icon:
            destroy_icon(self.icon)
            self.icon = None
