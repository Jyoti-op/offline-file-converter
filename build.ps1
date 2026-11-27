<#
Builds the portable app:  OfflineFileConverter-<version>-windows-x64-<lite|full>.zip

  .\build.ps1                                        # Lite build (images, PDF, audio, video)
  .\build.ps1 -LibreOffice C:\lo\LibreOffice         # Full build (adds Word/Excel/PowerPoint)
  .\build.ps1 -SkipZip                               # CI: build the folder only (sign, then zip)
  .\build.ps1 -ZipOnly -Flavor full                  # CI: zip an already-built (signed) folder

Get LibreOffice with  .\scripts\fetch_libreoffice.ps1 -OutDir C:\lo
Run with the Python that has requirements.txt installed (or pass -Python).
-OutDir lets you build in a short path (Windows 260-character limit).
#>
param(
    [string]$Python = "python",
    [string]$OutDir = "$PSScriptRoot\dist",
    [string]$LibreOffice = "",
    [switch]$SkipZip,
    [switch]$ZipOnly,
    [string]$Flavor = ""
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$version = (& $Python -c "import ofc; print(ofc.__version__)").Trim()
$name = "OfflineFileConverter"
$work = Join-Path $OutDir "_build"
$app = Join-Path $OutDir $name
if (-not $Flavor) { $Flavor = if ($LibreOffice) { "full" } else { "lite" } }

function New-Zip {
    $zip = Join-Path $OutDir "$name-$version-windows-x64-$Flavor.zip"
    if (Test-Path $zip) { Remove-Item $zip }
    Write-Host "Zipping..." -ForegroundColor Cyan
    Compress-Archive -Path $app -DestinationPath $zip -CompressionLevel Optimal
    $mb = [math]::Round((Get-Item $zip).Length / 1MB, 1)
    Write-Host "Done: $zip ($mb MB)" -ForegroundColor Green
}

if ($ZipOnly) { New-Zip; return }

Write-Host "== Offline File Converter $version ($Flavor) ==" -ForegroundColor Cyan
if (-not (Test-Path assets\icon.ico)) { & $Python assets\make_icon.py }

# Windows version info on the .exe (SignPath requires product name + version metadata).
New-Item -ItemType Directory -Force $work | Out-Null
$v = ($version -split '\.') + @(0, 0, 0, 0) | Select-Object -First 4
$tuple = ($v | ForEach-Object { [int]$_ }) -join ", "
$versionFile = Join-Path $work "version_info.txt"
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($tuple), prodvers=($tuple), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Offline File Converter project'),
      StringStruct('FileDescription', 'Offline File Converter'),
      StringStruct('FileVersion', '$version'),
      StringStruct('InternalName', '$name'),
      StringStruct('LegalCopyright', 'GPL-3.0-or-later'),
      StringStruct('OriginalFilename', '$name.exe'),
      StringStruct('ProductName', 'Offline File Converter'),
      StringStruct('ProductVersion', '$version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@ | Set-Content -Encoding utf8 $versionFile

& $Python -m PyInstaller --noconfirm --clean --windowed `
    --name $name --icon "$PSScriptRoot\assets\icon.ico" `
    --version-file $versionFile `
    --add-data "$PSScriptRoot\assets;assets" `
    --collect-all pypdfium2 --collect-all pypdfium2_raw --collect-all pillow_heif `
    --exclude-module imageio_ffmpeg --exclude-module tkinter `
    --distpath $OutDir --workpath $work --specpath $work `
    "$PSScriptRoot\app.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# FFmpeg: copy the static binary that ships inside the imageio-ffmpeg wheel
$ff = (& $Python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())").Trim()
New-Item -ItemType Directory -Force "$app\bin" | Out-Null
Copy-Item $ff "$app\bin\ffmpeg.exe" -Force

if ($LibreOffice) {
    Write-Host "Bundling LibreOffice from $LibreOffice ..." -ForegroundColor Cyan
    $dest = if (Test-Path "$LibreOffice\App\libreoffice") { "$app\LibreOfficePortable" } else { "$app\LibreOffice" }
    Copy-Item $LibreOffice $dest -Recurse -Force
}

Copy-Item README.md "$app\README.txt" -Force
Copy-Item LICENSES.md "$app\LICENSES.txt" -Force
Copy-Item LICENSE "$app\LICENSE.txt" -Force
Copy-Item CODE_SIGNING.md "$app\CODE_SIGNING.txt" -Force

if (-not $SkipZip) { New-Zip }
