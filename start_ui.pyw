"""Двойной щелчок по файлу запускает интерфейс из локальной копии репозитория."""

import sys
from pathlib import Path


def main():
    if sys.version_info < (3, 11):
        raise RuntimeError("Установите Python 3.11 или новее с python.org.")
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    from drc.ui.server import launch

    launch()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        if sys.stderr is not None:
            raise
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, str(error), "DRC — ошибка запуска", 16)
