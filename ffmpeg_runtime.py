import os
from pathlib import Path
import sys


def find_ffmpeg(allow_bundled=False):
    name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for directory in os.get_exec_path():
        if directory:
            folder = os.path.expandvars(directory.strip('"'))
            candidate = Path(folder, name)
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate.absolute())
    if allow_bundled:
        bundled = Path(getattr(sys, "_MEIPASS", Path(__file__).parent), name)
        if bundled.is_file():
            return str(bundled)
    return None
