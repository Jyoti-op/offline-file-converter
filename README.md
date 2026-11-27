# Offline File Converter

Free file converter that runs **100% on your own computer**.
Your files are never uploaded anywhere, and it works without internet.

## How to use

1. Unzip `OfflineFileConverter-...zip` anywhere (Desktop, USB stick…).
2. Open the `OfflineFileConverter` folder and double-click **OfflineFileConverter.exe**.
   - First time only: Windows may say *"Windows protected your PC"* because the app isn't
     code-signed. Click **More info → Run anyway**.
3. Drag files or whole folders into the window (or use **Add files / Add folder**).
4. Pick what to convert to (per file, or for all images/videos/etc. at once).
5. Click **Convert all**.

Batch mode converts several files at the same time ("Files at once" setting).
Originals are never changed or overwritten — new files get names like `photo (1).jpg`.
Double-click a finished row to show the new file in Explorer.

## What it converts

| From | To |
|---|---|
| Images: JPG, PNG, WEBP, HEIC (iPhone), BMP, TIFF, GIF, ICO | PNG, JPG, WEBP, BMP, TIFF, GIF, ICO, PDF |
| PDF | PNG / JPG (one image per page), TXT, DOCX* |
| Word: DOC, DOCX, ODT, RTF, TXT | PDF, DOCX, ODT, RTF, TXT * |
| Excel: XLS, XLSX, ODS, CSV | PDF, XLSX, ODS, CSV * |
| PowerPoint: PPT, PPTX, ODP | PDF, PPTX, ODP * |
| Audio: MP3, WAV, M4A, AAC, FLAC, OGG, OPUS, WMA, AIFF | MP3, WAV, M4A, FLAC, OGG, OPUS |
| Video: MP4, MKV, AVI, MOV, WEBM, WMV, FLV, 3GP, TS… | MP4, MKV, WEBM, AVI, MOV, GIF, or audio only (MP3, WAV, M4A) |

**Merge into one PDF** combines images and PDFs (select rows first to merge only those).

\* Office documents need **LibreOffice** (free). The *Full* build includes it.
With the *Lite* build, install LibreOffice from libreoffice.org once — the app finds it
automatically. PDF → Word works best on simple text PDFs.

## Quality presets

- **High** – biggest files, best quality
- **Balanced** – good for most uses
- **Small file** – for sharing / email

## Privacy

The app contains no network code. All work is done by local engines in the app folder:
FFmpeg (audio/video), Pillow (images), PDFium + pypdf (PDF), LibreOffice (documents).
Test it yourself: turn off Wi-Fi and convert.

## Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org)

Releases are built from this repository by GitHub Actions and every signing request is
approved by hand. Team roles and the privacy policy: see [CODE_SIGNING.md](CODE_SIGNING.md).

**Privacy:** this program will not transfer any information to other networked systems unless
specifically requested by the user or the person installing or operating it.

## License

GPL-3.0-or-later (see [LICENSE](LICENSE)). Bundled components: [LICENSES.md](LICENSES.md).

## For developers

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py                         # run
python tests\smoke_test.py out        # test every conversion
.\build.ps1                           # make the portable zip (dist\)
.\scripts\fetch_libreoffice.ps1 -OutDir C:\lo     # official LibreOffice, trimmed
.\build.ps1 -LibreOffice C:\lo\LibreOffice        # Full build
```

Releases: push a tag (`git tag v1.1.0; git push origin v1.1.0`) and GitHub Actions builds,
tests, signs (once SignPath is set up) and publishes the zip — see `.github/workflows/release.yml`.

Keep the project in a short path (e.g. `C:\dev\OfflineFileConverter`): Qt fails to
load from folders deeper than Windows' 260-character limit.
