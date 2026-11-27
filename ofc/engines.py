"""All conversions happen here, 100% locally.

Images  -> Pillow (+ pillow-heif for iPhone HEIC)
PDF     -> pypdfium2 (render pages), pypdf (text, merge)
Docs    -> LibreOffice in headless mode (if installed / bundled)
Audio   -> FFmpeg
Video   -> FFmpeg
"""
from __future__ import annotations

import io
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from . import tools

ProgressFn = Callable[[float], None]


class ConversionError(Exception):
    pass


class Cancelled(Exception):
    pass


# --------------------------------------------------------------------------- formats

KIND_INPUTS: dict[str, set[str]] = {
    "image": {"jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff", "gif", "ico", "heic", "heif"},
    "pdf": {"pdf"},
    "doc": {"doc", "docx", "odt", "rtf", "txt", "wpd"},
    "sheet": {"xls", "xlsx", "ods", "csv"},
    "slide": {"ppt", "pptx", "odp"},
    "audio": {"mp3", "wav", "aac", "m4a", "flac", "ogg", "opus", "wma", "aiff", "aif", "amr"},
    "video": {"mp4", "mkv", "avi", "mov", "webm", "wmv", "flv", "m4v", "mpeg", "mpg", "3gp", "ts", "mts"},
}

KIND_OUTPUTS: dict[str, list[str]] = {
    "image": ["png", "jpg", "webp", "bmp", "tiff", "gif", "ico", "pdf"],
    "pdf": ["png", "jpg", "txt", "docx"],
    "doc": ["pdf", "docx", "odt", "rtf", "txt"],
    "sheet": ["pdf", "xlsx", "ods", "csv"],
    "slide": ["pdf", "pptx", "odp"],
    "audio": ["mp3", "wav", "m4a", "flac", "ogg", "opus"],
    "video": ["mp4", "mkv", "webm", "avi", "mov", "gif", "mp3", "wav", "m4a"],
}

# What the user sees in the "defaults" bar.
CATEGORY_OF_KIND = {
    "image": "Images", "pdf": "PDF", "doc": "Documents", "sheet": "Documents",
    "slide": "Documents", "audio": "Audio", "video": "Video",
}
CATEGORY_OUTPUTS = {
    "Images": KIND_OUTPUTS["image"],
    "PDF": KIND_OUTPUTS["pdf"],
    "Documents": ["pdf", "docx", "xlsx", "pptx", "odt", "ods", "odp", "rtf", "txt", "csv"],
    "Audio": KIND_OUTPUTS["audio"],
    "Video": KIND_OUTPUTS["video"],
}
CATEGORY_DEFAULT = {"Images": "jpg", "PDF": "png", "Documents": "pdf", "Audio": "mp3", "Video": "mp4"}

NEEDS_LIBREOFFICE = {"doc", "sheet", "slide"}
QUALITIES = ("high", "balanced", "small")


def kind_of(path: Path) -> str | None:
    ext = path.suffix.lower().lstrip(".")
    for kind, exts in KIND_INPUTS.items():
        if ext in exts:
            return kind
    return None


def outputs_for(kind: str) -> list[str]:
    outs = list(KIND_OUTPUTS[kind])
    if kind == "pdf" and not tools.find_soffice():
        outs.remove("docx")  # PDF -> Word needs LibreOffice
    return outs


def supported_extensions() -> set[str]:
    return set().union(*KIND_INPUTS.values())


# --------------------------------------------------------------------------- helpers

_name_lock = threading.Lock()
_reserved: set[str] = set()


def unique_path(folder: Path, stem: str, ext: str) -> Path:
    """Never overwrite anything: 'photo.jpg' -> 'photo (1).jpg' if it exists.

    Paths handed out are reserved so parallel jobs can't pick the same name.
    """
    folder.mkdir(parents=True, exist_ok=True)
    with _name_lock:
        n = 0
        while True:
            name = f"{stem}.{ext}" if n == 0 else f"{stem} ({n}).{ext}"
            p = folder / name
            key = str(p).lower()
            if not p.exists() and key not in _reserved:
                _reserved.add(key)
                return p
            n += 1


def unique_dir(folder: Path, name: str) -> Path:
    with _name_lock:
        n = 0
        while True:
            p = folder / (name if n == 0 else f"{name} ({n})")
            if not p.exists():
                p.mkdir(parents=True)
                return p
            n += 1


def _watch_cancel(proc: subprocess.Popen, cancel: threading.Event) -> None:
    def loop():
        while proc.poll() is None:
            if cancel.wait(0.2):
                try:
                    proc.kill()
                except OSError:
                    pass
                return

    threading.Thread(target=loop, daemon=True).start()


def _check(cancel: threading.Event) -> None:
    if cancel.is_set():
        raise Cancelled()


# --------------------------------------------------------------------------- entry point

def convert(src: Path, target: str, out_dir: Path, quality: str = "balanced",
            progress: ProgressFn = lambda f: None,
            cancel: threading.Event | None = None) -> list[Path]:
    """Convert one file. Returns the created file(s)/folder. Raises ConversionError / Cancelled."""
    cancel = cancel or threading.Event()
    _check(cancel)
    src = Path(src)
    if not src.is_file():
        raise ConversionError("File not found")
    kind = kind_of(src)
    if kind is None:
        raise ConversionError(f"Unsupported file type: {src.suffix}")
    if target not in KIND_OUTPUTS[kind]:
        raise ConversionError(f"Can't convert {kind} to {target}")

    if kind == "image":
        return _image(src, target, out_dir, quality, progress, cancel)
    if kind == "pdf":
        if target in ("png", "jpg"):
            return _pdf_to_images(src, target, out_dir, quality, progress, cancel)
        if target == "txt":
            return _pdf_to_text(src, out_dir, progress, cancel)
        return _libreoffice(src, kind, target, out_dir, progress, cancel)
    if kind in NEEDS_LIBREOFFICE:
        return _libreoffice(src, kind, target, out_dir, progress, cancel)
    return _ffmpeg(src, target, out_dir, quality, progress, cancel)


# --------------------------------------------------------------------------- images

_heif_ready = False


def _register_heif() -> None:
    global _heif_ready
    if not _heif_ready:
        try:
            from pillow_heif import register_heif_opener

            register_heif_opener()
        except Exception:
            pass
        _heif_ready = True


PIL_FORMAT = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "bmp": "BMP", "tiff": "TIFF",
              "gif": "GIF", "ico": "ICO", "pdf": "PDF"}
IMG_QUALITY = {"high": 95, "balanced": 85, "small": 70}


def _flatten(im, background=(255, 255, 255)):
    """Drop transparency onto white (for formats that can't store alpha)."""
    from PIL import Image

    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, background)
        bg.paste(im, mask=im.getchannel("A"))
        return bg
    return im.convert("RGB") if im.mode != "RGB" else im


def _prepare(im, target: str):
    if target in ("jpg", "bmp", "pdf"):
        return _flatten(im)
    if im.mode not in ("RGB", "RGBA", "L", "LA", "P"):
        has_alpha = "A" in im.getbands()
        im = im.convert("RGBA" if has_alpha else "RGB")
    return im


def _image(src, target, out_dir, quality, progress, cancel) -> list[Path]:
    from PIL import Image, ImageOps

    _register_heif()
    q = IMG_QUALITY[quality]
    dest = unique_path(out_dir, src.stem, target)
    try:
        with Image.open(src) as im:
            progress(0.2)
            if getattr(im, "n_frames", 1) > 1 and target in ("gif", "webp"):
                # keep animations animated
                im.save(dest, PIL_FORMAT[target], save_all=True, quality=q,
                        loop=im.info.get("loop", 0))
            else:
                im = ImageOps.exif_transpose(im)  # respect phone rotation
                im = _prepare(im, target)
                kw: dict = {}
                if target == "jpg":
                    kw = dict(quality=q, optimize=True, progressive=True)
                elif target == "webp":
                    kw = dict(quality=q, method=4)
                elif target == "png":
                    kw = dict(optimize=quality == "small")
                elif target == "tiff":
                    kw = dict(compression="tiff_lzw")
                elif target == "ico":
                    kw = dict(sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
                elif target == "pdf":
                    kw = dict(resolution=150.0)
                im.save(dest, PIL_FORMAT[target], **kw)
    except Cancelled:
        raise
    except Exception as e:
        dest.unlink(missing_ok=True)
        raise ConversionError(f"Image conversion failed: {e}") from e
    progress(1.0)
    return [dest]


# --------------------------------------------------------------------------- pdf

PDF_SCALE = {"high": 3.0, "balanced": 2.0, "small": 1.25}  # 1.0 = 72 dpi


def _pdf_to_images(src, target, out_dir, quality, progress, cancel) -> list[Path]:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(str(src))
    except Exception as e:
        raise ConversionError(f"Can't open PDF (damaged or password-protected?): {e}") from e
    try:
        n = len(pdf)
        if n == 0:
            raise ConversionError("PDF has no pages")
        if n == 1:
            dests = [unique_path(out_dir, src.stem, target)]
            result = dests
        else:
            folder = unique_dir(out_dir, f"{src.stem}_pages")
            width = len(str(n))
            dests = [folder / f"{src.stem}_page{i + 1:0{width}}.{target}" for i in range(n)]
            result = [folder]
        for i in range(n):
            _check(cancel)
            page = pdf[i]
            img = page.render(scale=PDF_SCALE[quality]).to_pil()
            page.close()
            if target == "jpg":
                img.convert("RGB").save(dests[i], "JPEG", quality=IMG_QUALITY[quality])
            else:
                img.save(dests[i], "PNG")
            progress((i + 1) / n)
        return result
    finally:
        pdf.close()


def _pdf_to_text(src, out_dir, progress, cancel) -> list[Path]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(src))
        if reader.is_encrypted:
            reader.decrypt("")
        n = len(reader.pages)
        parts = []
        for i, page in enumerate(reader.pages):
            _check(cancel)
            parts.append(f"----- Page {i + 1} -----\n{page.extract_text() or ''}")
            progress((i + 1) / max(n, 1))
    except Cancelled:
        raise
    except Exception as e:
        raise ConversionError(f"Can't read PDF text: {e}") from e
    dest = unique_path(out_dir, src.stem, "txt")
    dest.write_text("\n\n".join(parts), encoding="utf-8")
    return [dest]


def merge_to_pdf(files: Iterable[Path], dest: Path, progress: ProgressFn = lambda f: None,
                 cancel: threading.Event | None = None) -> Path:
    """Combine images, PDFs (and documents, if LibreOffice exists) into one PDF, in order."""
    from PIL import Image, ImageOps
    from pypdf import PdfReader, PdfWriter

    _register_heif()
    cancel = cancel or threading.Event()
    files = list(files)
    writer = PdfWriter()
    with tempfile.TemporaryDirectory() as tmp:
        for i, f in enumerate(files):
            _check(cancel)
            kind = kind_of(f)
            if kind == "pdf":
                writer.append(str(f))
            elif kind == "image":
                with Image.open(f) as im:
                    buf = io.BytesIO()
                    _flatten(ImageOps.exif_transpose(im)).save(buf, "PDF", resolution=150.0)
                buf.seek(0)
                writer.append(PdfReader(buf))
            elif kind in NEEDS_LIBREOFFICE:
                pdf = _libreoffice(f, kind, "pdf", Path(tmp), lambda _: None, cancel)[0]
                writer.append(str(pdf))
            else:
                raise ConversionError(f"Can't put {f.name} into a PDF")
            progress((i + 1) / len(files))
        with open(dest, "wb") as fh:
            writer.write(fh)
    return dest


# --------------------------------------------------------------------------- LibreOffice
#
# Starting LibreOffice costs ~3-4 s, so documents are converted in *batches*: one soffice
# process converts many files. Up to LO_INSTANCES batches run side by side, each with its
# own private profile. If a batch dies (a file crashes or hangs LibreOffice), the files it
# did not finish are retried one at a time, so one bad file can't sink the rest.

LO_INSTANCES = 2
LO_CHUNK = 40            # files per soffice launch
LO_IDLE_TIMEOUT = 300    # seconds without finishing a file -> treat as hung
LO_MISSING = ("Needs LibreOffice (free). Install it from libreoffice.org, "
              "or use the Full build of Offline File Converter.")
LO_FAILED = "LibreOffice couldn't convert this file (damaged, password-protected or unsupported?)"

_lo_slots: "queue.Queue[int]" = queue.Queue()
for _slot in range(LO_INSTANCES):
    _lo_slots.put(_slot)

_LO_CONVERT = re.compile(r"^convert .* -> (.+?) using filter", re.I)


@dataclass
class DocItem:
    src: Path
    kind: str
    target: str
    out_dir: Path


def is_libreoffice_job(kind: str, target: str) -> bool:
    return kind in NEEDS_LIBREOFFICE or (kind == "pdf" and target == "docx")


def _lo_filter(kind: str, target: str) -> tuple[str, str | None]:
    if kind == "pdf":
        return "docx:MS Word 2007 XML", "writer_pdf_import"
    if target == "txt":
        return "txt:Text (encoded):UTF8", None
    if target == "csv":
        return "csv:Text - txt - csv (StarCalc):44,34,76", None
    return target, None


@contextmanager
def _lo_slot(cancel: threading.Event):
    while True:
        _check(cancel)
        try:
            slot = _lo_slots.get(timeout=0.2)
            break
        except queue.Empty:
            continue
    try:
        yield slot
    finally:
        _lo_slots.put(slot)


def libreoffice_batch(items: list[DocItem],
                      on_start: Callable[[int], None],
                      on_done: Callable[[int, list[Path], str | None], None],
                      cancel: threading.Event) -> None:
    """Convert many documents with as few LibreOffice launches as possible.

    on_start(i) when item i begins, on_done(i, outputs, error) exactly once per finished item
    (error is None on success). Raises Cancelled; items without on_done were not finished.
    """
    soffice = tools.find_soffice()
    if not soffice:
        for i in range(len(items)):
            on_done(i, [], LO_MISSING)
        return
    groups: dict[tuple[str, str | None], list[int]] = {}
    for i, it in enumerate(items):
        groups.setdefault(_lo_filter(it.kind, it.target), []).append(i)

    for (filt, infilter), pending in groups.items():
        while pending:
            chunk, rest, stems = [], [], set()
            for i in pending:  # output names come from the input name, so keep them unique
                stem = items[i].src.stem.lower()
                if stem in stems or len(chunk) >= LO_CHUNK:
                    rest.append(i)
                else:
                    chunk.append(i)
                    stems.add(stem)
            unfinished = _lo_run(soffice, items, chunk, filt, infilter, on_start, on_done, cancel)
            if len(chunk) > 1:
                for i in unfinished:  # retry stragglers alone
                    for j in _lo_run(soffice, items, [i], filt, infilter, on_start, on_done, cancel):
                        on_done(j, [], LO_FAILED)
            else:
                for j in unfinished:
                    on_done(j, [], LO_FAILED)
            pending = rest


def _lo_run(soffice, items, chunk, filt, infilter, on_start, on_done, cancel) -> list[int]:
    """One soffice launch for `chunk`. Returns the item indexes that produced no output."""
    with _lo_slot(cancel) as slot, tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        cmd = [soffice, f"-env:UserInstallation={tools.lo_profile_uri(slot)}",
               "--headless", "--norestore", "--nolockcheck", "--nodefault"]
        if infilter:
            cmd.append(f"--infilter={infilter}")
        cmd += ["--convert-to", filt, "--outdir", tmp, *[str(items[i].src) for i in chunk]]
        pos_of_stem = {items[i].src.stem.lower(): pos for pos, i in enumerate(chunk)}
        finished = [False] * len(chunk)

        def collect(upto: int) -> None:
            """Files before position `upto` are complete: move their outputs into place."""
            for pos in range(upto):
                if finished[pos]:
                    continue
                i = chunk[pos]
                it = items[i]
                produced = tmpdir / f"{it.src.stem}.{it.target}"
                if produced.exists():
                    finished[pos] = True
                    dest = unique_path(it.out_dir, it.src.stem, it.target)
                    shutil.move(str(produced), dest)
                    on_done(i, [dest], None)

        on_start(chunk[0])
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, creationflags=tools.NO_WINDOW,
                                text=True, encoding="utf-8", errors="replace")
        _watch_cancel(proc, cancel)
        last_activity = [time.monotonic()]

        def watchdog() -> None:
            while proc.poll() is None:
                if time.monotonic() - last_activity[0] > LO_IDLE_TIMEOUT:
                    proc.kill()
                    return
                time.sleep(1)

        threading.Thread(target=watchdog, daemon=True).start()
        assert proc.stdout is not None
        for line in proc.stdout:
            m = _LO_CONVERT.match(line.strip())
            if m:
                last_activity[0] = time.monotonic()
                pos = pos_of_stem.get(Path(m[1]).stem.lower())
                if pos is not None:
                    collect(pos)
                    on_start(chunk[pos])
        proc.wait()
        if cancel.is_set():
            raise Cancelled()
        collect(len(chunk))
        return [chunk[pos] for pos in range(len(chunk)) if not finished[pos]]


def _libreoffice(src, kind, target, out_dir, progress, cancel) -> list[Path]:
    """Single-file wrapper around libreoffice_batch."""
    result: dict = {}
    progress(0.05)
    libreoffice_batch([DocItem(Path(src), kind, target, Path(out_dir))],
                      on_start=lambda i: progress(0.2),
                      on_done=lambda i, outs, err: result.update(outs=outs, err=err),
                      cancel=cancel)
    if result.get("err"):
        raise ConversionError(result["err"])
    progress(1.0)
    return result["outs"]


# --------------------------------------------------------------------------- FFmpeg

_VQ = {"high": 18, "balanced": 23, "small": 28}
_AB = {"high": "192k", "balanced": "160k", "small": "96k"}


def ffmpeg_args(target: str, quality: str) -> list[str]:
    crf, ab = _VQ[quality], _AB[quality]
    even = ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]  # x264 needs even width/height
    x264 = ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", *even]
    if target in ("mp4", "mov"):
        return [*x264, "-c:a", "aac", "-b:a", ab, "-movflags", "+faststart"]
    if target == "mkv":
        return [*x264, "-c:a", "aac", "-b:a", ab]
    if target == "webm":
        vp9 = {"high": 31, "balanced": 35, "small": 41}[quality]
        return ["-c:v", "libvpx-vp9", "-crf", str(vp9), "-b:v", "0", "-row-mt", "1",
                "-deadline", "good", "-cpu-used", "2", "-c:a", "libopus", "-b:a", ab]
    if target == "avi":
        q = {"high": 2, "balanced": 4, "small": 7}[quality]
        return ["-c:v", "mpeg4", "-q:v", str(q), "-c:a", "libmp3lame", "-b:a", ab]
    if target == "gif":
        w, fps = {"high": (720, 15), "balanced": (480, 12), "small": (320, 10)}[quality]
        vf = (f"fps={fps},scale={w}:-1:flags=lanczos,split[a][b];"
              f"[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5")
        return ["-vf", vf, "-an", "-loop", "0"]
    if target == "mp3":
        return ["-vn", "-c:a", "libmp3lame", "-q:a", {"high": "0", "balanced": "2", "small": "5"}[quality]]
    if target == "wav":
        return ["-vn", "-c:a", "pcm_s16le"]
    if target == "flac":
        return ["-vn", "-c:a", "flac"]
    if target == "m4a":
        return ["-vn", "-c:a", "aac", "-b:a", ab]
    if target == "ogg":
        return ["-vn", "-c:a", "libvorbis", "-q:a", {"high": "7", "balanced": "5", "small": "3"}[quality]]
    if target == "opus":
        return ["-vn", "-c:a", "libopus", "-b:a", {"high": "160k", "balanced": "128k", "small": "64k"}[quality]]
    raise ConversionError(f"No FFmpeg recipe for {target}")


_DUR = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_OUT = re.compile(r"out_time=(\d+):(\d+):(\d+(?:\.\d+)?)")


def _secs(m: re.Match) -> float:
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def _ffmpeg(src, target, out_dir, quality, progress, cancel) -> list[Path]:
    ff = tools.find_ffmpeg()
    if not ff:
        raise ConversionError("FFmpeg is missing from the app folder (bin/ffmpeg.exe)")
    dest = unique_path(out_dir, src.stem, target)
    tmp = dest.with_name(f"{dest.stem}.converting{dest.suffix}")
    cmd = [ff, "-hide_banner", "-nostdin", "-y", "-i", str(src), "-map_metadata", "0",
           *ffmpeg_args(target, quality), "-progress", "pipe:1", "-nostats", str(tmp)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=tools.NO_WINDOW,
                            text=True, encoding="utf-8", errors="replace")
    _watch_cancel(proc, cancel)
    duration = 0.0
    tail: deque[str] = deque(maxlen=25)
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if not duration and (m := _DUR.search(line)):
            duration = _secs(m)
        elif duration and (m := _OUT.match(line)):
            progress(min(_secs(m) / duration, 0.99))
        if line and not line.startswith(("frame=", "fps=", "stream_", "bitrate=", "total_size=",
                                         "out_time", "dup_frames", "drop_frames", "speed=", "progress=")):
            tail.append(line)
    code = proc.wait()
    if cancel.is_set():
        tmp.unlink(missing_ok=True)
        raise Cancelled()
    if code != 0 or not tmp.exists():
        tmp.unlink(missing_ok=True)
        errs = [l for l in tail if "rror" in l or "nvalid" in l or "not" in l.lower()]
        raise ConversionError("FFmpeg failed: " + (errs[-1] if errs else (tail[-1] if tail else f"exit {code}")))
    os.replace(tmp, dest)
    progress(1.0)
    return [dest]
