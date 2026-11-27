"""Generate sample files and push them through every conversion.

Usage:  python tests/smoke_test.py <work_dir>
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ofc import engines, tools  # noqa: E402


def make_samples(d: Path) -> dict[str, Path]:
    from PIL import Image, ImageDraw

    d.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (641, 401), (30, 120, 220, 255))  # odd size on purpose
    ImageDraw.Draw(img).ellipse((100, 50, 400, 350), fill=(255, 200, 0, 128))
    img.save(d / "sample.png")
    frames = [Image.new("RGB", (120, 80), (i * 40, 80, 200)) for i in range(5)]
    frames[0].save(d / "anim.gif", save_all=True, append_images=frames[1:], duration=100, loop=0)
    img.convert("RGB").save(d / "page1.pdf")
    p2 = [Image.new("RGB", (600, 800), c) for c in ("white", "lightblue", "pink")]
    p2[0].save(d / "three_pages.pdf", save_all=True, append_images=p2[1:])
    ff = tools.find_ffmpeg()
    run = lambda *a: subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", *a], check=True)
    run("-f", "lavfi", "-i", "sine=frequency=440:duration=3", d / "tone.wav")
    run("-f", "lavfi", "-i", "testsrc=size=321x241:rate=25:duration=3",
        "-f", "lavfi", "-i", "sine=duration=3", "-shortest", "-c:v", "mpeg4", d / "clip.avi")
    (d / "note.txt").write_text("Hello from Offline File Converter\nLine two.", encoding="utf-8")
    (d / "data.csv").write_text("Name,Qty,Price\nApple,3,1.20\nMango,5,2.50\n", encoding="utf-8")
    return {p.name: p for p in d.iterdir()}


def make_office_samples(d: Path, samples: dict[str, Path]) -> None:
    """Use LibreOffice itself to create real .docx/.xlsx/.pptx inputs."""
    soffice = tools.find_soffice()
    lo = [soffice, f"-env:UserInstallation={tools.lo_profile_uri()}", "--headless", "--norestore"]
    subprocess.run([*lo, "--convert-to", "docx", "--outdir", d, samples["note.txt"]], check=True)
    subprocess.run([*lo, "--convert-to", "xlsx", "--outdir", d, samples["data.csv"]], check=True)
    subprocess.run([*lo, "--infilter=impress_pdf_import", "--convert-to", "pptx", "--outdir", d,
                    samples["three_pages.pdf"]], check=True)
    (d / "three_pages.pptx").rename(d / "slides.pptx")
    for p in d.iterdir():
        samples[p.name] = p


CASES = [
    ("sample.png", ["jpg", "webp", "bmp", "tiff", "gif", "ico", "pdf"]),
    ("anim.gif", ["webp", "png"]),
    ("page1.pdf", ["png", "jpg", "txt"]),
    ("three_pages.pdf", ["png"]),
    ("tone.wav", ["mp3", "m4a", "flac", "ogg", "opus"]),
    ("clip.avi", ["mp4", "mkv", "webm", "mov", "gif", "mp3", "wav"]),
    # --- needs LibreOffice ---
    ("note.txt", ["pdf", "docx", "odt", "rtf"]),
    ("data.csv", ["xlsx", "ods", "pdf"]),
    ("page1.pdf", ["docx"]),
    # second stage: real Office files produced above
    ("note.docx", ["pdf", "txt", "odt"]),
    ("data.xlsx", ["pdf", "csv"]),
    ("slides.pptx", ["pdf", "odp"]),
]


def main() -> int:
    work = Path(sys.argv[1] if len(sys.argv) > 1 else "smoke_out")
    samples = make_samples(work / "in")
    if tools.find_soffice():
        make_office_samples(work / "office_in", samples)
    out = work / "out"
    fails = 0
    print(f"ffmpeg:  {tools.find_ffmpeg()}\nsoffice: {tools.find_soffice()}\n")
    for name, targets in CASES:
        src = samples.get(name)
        for t in targets:
            needs_lo = src is None or engines.kind_of(src) in engines.NEEDS_LIBREOFFICE or t == "docx"
            if needs_lo and not tools.find_soffice():
                print(f"  SKIP  {name:16} -> {t:5} (no LibreOffice)")
                continue
            t0 = time.time()
            try:
                res = engines.convert(src, t, out, "small")
                size = sum(p.stat().st_size if p.is_file() else
                           sum(f.stat().st_size for f in p.iterdir()) for p in res)
                print(f"  OK    {name:16} -> {t:5} {size:>9,} B  {time.time() - t0:5.1f}s  {res[0].name}")
            except Exception as e:
                fails += 1
                print(f"  FAIL  {name:16} -> {t:5} {e}")

    # cancel test: a long video job cancelled after 1s must leave no partial file
    run_ff = tools.find_ffmpeg()
    long_clip = work / "in" / "long.mp4"
    subprocess.run([run_ff, "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc=size=1280x720:rate=30:duration=60", "-c:v", "mpeg4", long_clip], check=True)
    ev = threading.Event()
    threading.Timer(1.0, ev.set).start()
    try:
        engines.convert(long_clip, "webm", out, "high", cancel=ev)
        print("  FAIL  cancel test: finished instead of cancelling"); fails += 1
    except engines.Cancelled:
        leftovers = list(out.glob("*.converting.*"))
        print("  OK    cancel test" if not leftovers else f"  FAIL  leftovers {leftovers}")
        fails += bool(leftovers)

    # merge
    merged = engines.merge_to_pdf([samples["sample.png"], samples["three_pages.pdf"], samples["anim.gif"]],
                                  out / "merged.pdf")
    from pypdf import PdfReader
    n = len(PdfReader(str(merged)).pages)
    print(f"  {'OK  ' if n == 5 else 'FAIL'}  merge -> {n} pages (expected 5)")
    fails += n != 5

    print(f"\n{'ALL PASSED' if not fails else f'{fails} FAILURE(S)'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
