"""Offline File Converter — entry point.  Run:  python app.py

Hidden diagnostics:  OfflineFileConverter.exe --selftest <report.txt>
"""
import sys


def selftest(report_path: str) -> int:
    import subprocess
    import tempfile
    import traceback
    from pathlib import Path

    lines, ok = [], True
    try:
        from PIL import Image

        from ofc import engines, tools

        lines += [f"ffmpeg:  {tools.find_ffmpeg()}", f"soffice: {tools.find_soffice()}"]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            Image.new("RGBA", (64, 48), (0, 128, 255, 200)).save(d / "a.png")
            Image.new("RGB", (64, 48), "red").save(d / "b.pdf")
            subprocess.run([tools.find_ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i",
                            "testsrc=size=64x48:duration=1", "-f", "lavfi", "-i", "sine=duration=1",
                            "-shortest", d / "c.avi"], check=True, creationflags=tools.NO_WINDOW)
            for src, tgt in (("a.png", "webp"), ("a.png", "jpg"), ("b.pdf", "png"), ("b.pdf", "txt"),
                             ("c.avi", "mp4"), ("c.avi", "mp3")):
                try:
                    out = engines.convert(d / src, tgt, d / "out")
                    lines.append(f"OK   {src} -> {tgt}  {out[0].stat().st_size} B")
                except Exception as e:
                    ok = False
                    lines.append(f"FAIL {src} -> {tgt}: {e}")
            try:
                from pillow_heif import register_heif_opener  # noqa: F401
                lines.append("OK   HEIC support")
            except Exception as e:
                ok = False
                lines.append(f"FAIL HEIC support: {e}")
    except Exception:
        ok = False
        lines.append(traceback.format_exc())
    lines.append("SELFTEST PASSED" if ok else "SELFTEST FAILED")
    Path(report_path).write_text("\n".join(lines), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(sys.argv[2]))
    from ofc.gui import main

    main()
