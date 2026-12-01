"""Read local CPU capabilities and give per-model performance guidance."""
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import os
import platform

GIB = 1024 ** 3
PF_AVX2_INSTRUCTIONS_AVAILABLE = 40


class MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.DWORD), ("load", wintypes.DWORD),
        ("total_physical", ctypes.c_uint64), ("available_physical", ctypes.c_uint64),
        ("total_page_file", ctypes.c_uint64), ("available_page_file", ctypes.c_uint64),
        ("total_virtual", ctypes.c_uint64), ("available_virtual", ctypes.c_uint64),
        ("available_extended_virtual", ctypes.c_uint64),
    ]


@dataclass(frozen=True)
class Hardware:
    name: str
    architecture: str
    threads: int | None
    ram_bytes: int | None
    avx2: bool | None
    supports_int8: bool | None

    @property
    def summary(self):
        parts = [self.name]
        if self.threads:
            parts.append(f"{self.threads} потоков")
        if self.ram_bytes:
            ram = f"{self.ram_bytes / GIB:.1f}".replace(".", ",").removesuffix(",0")
            parts.append(f"{ram} ГиБ ОЗУ")
        if self.avx2:
            parts.append("AVX2")
        return " · ".join(parts)


def detect_hardware():
    threads = os.cpu_count()
    architecture = platform.machine().upper()
    name = os.environ.get("PROCESSOR_IDENTIFIER") or architecture or "Процессор не определён"
    ram_bytes = avx2 = supports_int8 = None

    if os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                name = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip() or name
        except OSError:
            pass

        kernel = ctypes.WinDLL("kernel32")
        feature = kernel.IsProcessorFeaturePresent
        feature.argtypes = (wintypes.DWORD,)
        feature.restype = wintypes.BOOL
        avx2 = bool(feature(PF_AVX2_INSTRUCTIONS_AVAILABLE))

        query_memory = kernel.GlobalMemoryStatusEx
        query_memory.argtypes = (ctypes.POINTER(MemoryStatus),)
        query_memory.restype = wintypes.BOOL
        memory = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
        if query_memory(ctypes.byref(memory)):
            ram_bytes = memory.total_physical

        if architecture in {"AMD64", "X86_64"}:
            try:
                from ctranslate2 import get_supported_compute_types

                supports_int8 = "int8" in get_supported_compute_types("cpu")
            except (ImportError, RuntimeError, OSError):
                pass
        elif architecture:
            supports_int8 = False

    return Hardware(name, architecture, threads, ram_bytes, avx2, supports_int8)


def model_advice(hardware, model):
    if hardware.supports_int8 is False:
        return ("warning", "Ваш процессор несовместим с этой моделью",
                "Эта сборка требует Windows x64 и поддержку CTranslate2 CPU INT8.")
    if hardware.supports_int8 is None:
        return ("warning", "Совместимость процессора не проверена",
                "Не удалось определить поддержку CPU INT8.")

    badge = "Ваш процессор совместим с этой моделью"
    # Allow for installed RAM reserved by firmware and integrated graphics.
    low_memory = hardware.ram_bytes is not None and hardware.ram_bytes < (model.ram_gib - 0.5) * GIB
    if low_memory:
        return ("success", badge,
                "ОЗУ меньше рекомендуемого. Возможны задержки или нехватка памяти.")
    if hardware.avx2 is False or (hardware.threads is not None and hardware.threads < model.threads):
        return "success", badge, "Оценка скорости: может обрабатывать медленнее записи."
    if hardware.ram_bytes is None or hardware.threads is None or hardware.avx2 is None:
        return "success", badge, "Скорость уточнится после первой диктовки."
    return "success", badge, model.speed_hint


def format_seconds(seconds):
    return f"{seconds:.1f}".replace(".", ",")
