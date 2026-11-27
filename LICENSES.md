# Third-party components

Offline File Converter is free software built on these open-source projects:

| Component | Used for | License |
|---|---|---|
| FFmpeg (static build via imageio-ffmpeg) | audio & video | GPL v3 (includes x264) — source: https://ffmpeg.org |
| Qt / PySide6 | user interface | LGPL v3 |
| Pillow | images | MIT-CMU (HPND) |
| pillow-heif / libheif | HEIC images | BSD-3 / LGPL v3 |
| PDFium / pypdfium2 | PDF rendering | BSD-3 / Apache-2.0 |
| pypdf | PDF text & merging | BSD-3 |
| LibreOffice (Full build only) | office documents | MPL 2.0 |
| PyInstaller bootloader | packaging | GPL v2 with bootloader exception |

Because the bundled FFmpeg is GPL, if you redistribute this app you must also make the
source of this app available (it is a free, open app — keep it that way).
