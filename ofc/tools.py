"""Locate the bundled conversion engines (FFmpeg, LibreOffice).

Nothing here touches the network: we only look on the local disk.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

# Hide console windows when launching ffmpeg/soffice from the GUI on Windows.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def app_dir() -> Path:
    """Folder that contains the app (the .exe when packaged, the project root in dev)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _bundle_dirs() -> list[Path]:
    dirs = [app_dir()]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(Path(meipass))
    return dirs


@lru_cache(maxsize=1)
def find_ffmpeg() -> str | None:
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for d in _bundle_dirs():
        p = d / "bin" / exe
        if p.exists():
            return str(p)
    try:  # dev mode: binary shipped inside the imageio-ffmpeg wheel
        import imageio_ffmpeg

        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and Path(p).exists():
            return p
    except Exception:
        pass
    return shutil.which("ffmpeg")


@lru_cache(maxsize=1)
def find_soffice() -> str | None:
    exe = "soffice.exe" if os.name == "nt" else "soffice"
    cands: list[Path] = []
    if os.environ.get("OFC_SOFFICE"):  # developer override
        cands.append(Path(os.environ["OFC_SOFFICE"]))
    for d in _bundle_dirs():
        cands.append(d / "LibreOffice" / "program" / exe)
        cands.append(d / "LibreOfficePortable" / "App" / "libreoffice" / "program" / exe)
    for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands.append(Path(base) / "LibreOffice" / "program" / exe)
            cands.append(Path(base) / "Programs" / "LibreOffice" / "program" / exe)
    if sys.platform == "darwin":
        cands.append(Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"))
    for c in cands:
        if c.exists():
            return str(c)
    return shutil.which("soffice") or shutil.which("libreoffice")


def lo_profile_uri(slot: int = 0) -> str:
    """Private LibreOffice profile (one per parallel instance), so we never clash with
    each other or with a LibreOffice window the user has open."""
    p = Path(tempfile.gettempdir()) / f"OfflineFileConverter-LibreOffice-{slot}"
    p.mkdir(parents=True, exist_ok=True)
    return p.as_uri()
