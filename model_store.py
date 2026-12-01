"""Manage the settings and Whisper files owned by Dictation."""
from dataclasses import dataclass
import json
from io import StringIO
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

# Keep model downloads in this application’s model directory.
os.environ["HF_HUB_DISABLE_XET"] = "1"

SOURCE_DIR = Path(__file__).resolve().parent
INSTALL_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Dictation"
APP_DIR = SOURCE_DIR / ".dictation-data" if (SOURCE_DIR / "build_installer.py").is_file() else INSTALL_DIR
MODELS_DIR = APP_DIR / "models"
SETTINGS_FILE = APP_DIR / "settings.json"
DEFAULT_MODEL = "small"


@dataclass(frozen=True)
class Model:
    name: str
    size: str
    summary: str
    cpu: str
    threads: int
    ram_gib: int
    speed_rating: int
    speed_hint: str


MODELS = {
    "base": Model("Whisper Base", "145 МБ", "Быстрая обработка",
                  "Intel Core i3-8100 / AMD Ryzen 3 1200", 4, 4, 5,
                  "Оценка скорости: лёгкая модель для коротких фраз."),
    "small": Model("Whisper Small", "480 МБ", "Баланс скорости и точности",
                   "Intel Core i5-10400 / AMD Ryzen 5 3600", 8, 8, 4,
                   "Оценка скорости: подходит для повседневной диктовки."),
    "medium": Model("Whisper Medium", "1,5 ГБ", "Для сложной речи",
                    "Intel Core i5-12400 / AMD Ryzen 5 5600", 12, 12, 2,
                    "Оценка скорости: тяжелее Whisper Small, особенно на длинных записях."),
    "large-v3": Model("Whisper Large v3", "3,1 ГБ", "Самая точная из доступных",
                      "Intel Core i7-12700 / AMD Ryzen 7 7700", 16, 16, 1,
                      "Оценка скорости: самая медленная из доступных моделей."),
}
REQUIRED_FILES = ("model.bin", "config.json", "tokenizer.json")
MODEL_DOWNLOAD_FILES = [*REQUIRED_FILES, "preprocessor_config.json", "vocabulary.*"]


def model_path(key):
    if key not in MODELS:
        raise ValueError(f"Unknown model: {key}")
    return MODELS_DIR / key


def incomplete_path(key):
    return model_path(key).with_name(f".download-{key}")


def model_ready(path):
    return all((path / name).is_file() and (path / name).stat().st_size
               for name in REQUIRED_FILES)


def installed_models():
    return [key for key in MODELS if model_ready(model_path(key))]


def preferred_model(selected):
    installed = installed_models()
    if selected in installed:
        return selected
    if DEFAULT_MODEL in installed:
        return DEFAULT_MODEL
    return next(iter(installed), None)


def download_with_progress(key, staging, progress):
    from huggingface_hub import hf_hub_download, snapshot_download
    from tqdm import tqdm

    class QuietProgress(tqdm):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **(kwargs | {"file": StringIO(), "disable": False}))

    repo = f"Systran/faster-whisper-{key}"
    options = {"local_dir": staging, "cache_dir": staging / ".cache", "tqdm_class": QuietProgress}
    files = snapshot_download(repo, allow_patterns=MODEL_DOWNLOAD_FILES, dry_run=True, **options)
    if not files:
        raise RuntimeError("На сервере не найдено файлов модели.")
    total = sum(file.file_size or 0 for file in files) if all(file.file_size is not None for file in files) else None
    downloaded = sum(file.file_size or 0 for file in files if file.is_cached)
    last_update = 0.0
    progress(downloaded, total)

    class FileProgress(QuietProgress):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.report()

        def report(self):
            nonlocal last_update
            now = time.monotonic()
            if self.unit == "B" and now - last_update >= 0.10:
                progress(downloaded + int(self.n), total)
                last_update = now

        def update(self, n=1):
            result = super().update(n)
            self.report()
            return result

    for file in files:
        path = hf_hub_download(repo, file.filename, revision=file.commit_hash,
                               **(options | {"tqdm_class": FileProgress}))
        if not file.is_cached:
            downloaded += file.file_size if file.file_size is not None else Path(path).stat().st_size
        progress(downloaded, total)


def fetch_model(key, *, import_existing=False, progress=None):
    from faster_whisper.utils import download_model

    destination = model_path(key)
    if model_ready(destination):
        return

    staging = incomplete_path(key)
    staging.mkdir(parents=True, exist_ok=True)
    if import_existing:
        from huggingface_hub.errors import LocalEntryNotFoundError

        try:
            cached = Path(download_model(key, local_files_only=True))
        except LocalEntryNotFoundError:
            pass
        else:
            if model_ready(cached):
                for name in ("preprocessor_config.json", "vocabulary.json", "vocabulary.txt",
                             "config.json", "tokenizer.json", "model.bin"):
                    if (cached / name).is_file():
                        temporary = staging / f".{name}.import"
                        shutil.copy2(cached / name, temporary)
                        temporary.replace(staging / name)

    if not model_ready(staging):
        if progress is None:
            download_model(key, output_dir=str(staging), cache_dir=str(staging / ".cache"))
        else:
            download_with_progress(key, staging, progress)
    if not model_ready(staging):
        raise RuntimeError("В загрузке отсутствуют обязательные файлы модели.")

    # Keep resumable partial downloads out of the list of usable models.
    if destination.exists():
        shutil.rmtree(destination)
    staging.rename(destination)


def remove_model(key):
    for path in (model_path(key), incomplete_path(key)):
        if path.exists():
            shutil.rmtree(path)


def load_settings():
    try:
        settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def save_settings(settings):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=APP_DIR,
                                     prefix="settings-", suffix=".tmp", delete=False) as file:
        path = Path(file.name)
        try:
            json.dump(settings, file, ensure_ascii=False)
        except Exception:
            file.close()
            path.unlink(missing_ok=True)
            raise
    try:
        path.replace(SETTINGS_FILE)
    finally:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["--provision"]:
        raise SystemExit("Usage: model_store.py --provision")
    if not installed_models():
        fetch_model(DEFAULT_MODEL, import_existing=True)
