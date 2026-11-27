# Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org)

Windows releases of Offline File Converter (`OfflineFileConverter.exe`) are built from the
source code in this repository by GitHub Actions (`.github/workflows/release.yml`) and then
signed. Every signing request is approved by hand before it is signed.

Only the program built from this repository is signed. Bundled third-party components keep
their original publisher's signature, or are shipped as published upstream:
FFmpeg, Qt/PySide6, Python, Pillow, pillow-heif, PDFium/pypdfium2, pypdf and LibreOffice
(see [LICENSES.md](LICENSES.md)).

## Team roles

- Committers and reviewers: [Jyoti-op](https://github.com/Jyoti-op)
- Approvers: [Jyoti-op](https://github.com/Jyoti-op)

All team members use multi-factor authentication for GitHub and SignPath.

## Privacy policy

This program will not transfer any information to other networked systems unless
specifically requested by the user or the person installing or operating it.

Offline File Converter contains no network code: all conversions run locally on your computer.
