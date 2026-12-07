"""
paths.py
路徑解析：EXE / 原始碼兩種執行模式的基準目錄、輸出資料夾建立。
完全不依賴 tkinter。
"""

import os
import sys

# ── Base directories ───────────────────────────────────────────
if getattr(sys, "frozen", False):
    # Output / save location: beside the EXE.
    base_dir = os.path.dirname(sys.executable)
else:
    base_dir = os.path.dirname(os.path.abspath(__file__))


def create_output_folder(folder_name: str, parent: str | None = None) -> str | None:
    """
    Create the output folder and verify it is writable.

    Default parent is the EXE folder; returns the folder path on success,
    or None when the location is not writable (e.g. EXE under Program Files),
    so the caller can ask the user for another location.
    """
    parent = parent or base_dir
    folder_path = os.path.join(parent, folder_name)
    probe = os.path.join(folder_path, ".write_test")
    try:
        os.makedirs(folder_path, exist_ok=True)
        with open(probe, "w") as f:
            f.write("")
        os.remove(probe)
    except OSError:
        return None
    return folder_path
