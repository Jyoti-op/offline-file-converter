<#
Downloads the official LibreOffice installer, checks its digital signature, unpacks it
WITHOUT installing it, and trims it down to what document conversion needs (~760 MB).

  .\scripts\fetch_libreoffice.ps1 -OutDir C:\lo          # -> C:\lo\LibreOffice\program\soffice.exe

Then:  .\build.ps1 -LibreOffice C:\lo\LibreOffice
#>
param(
    [string]$Version = "26.2.7",
    [Parameter(Mandatory = $true)][string]$OutDir
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$msiName = "LibreOffice_${Version}_Win_x86-64.msi"
$url = "https://download.documentfoundation.org/libreoffice/stable/$Version/win/x86_64/$msiName"
$dl = Join-Path $OutDir "download"
$raw = Join-Path $OutDir "extracted"
$lo = Join-Path $OutDir "LibreOffice"
New-Item -ItemType Directory -Force $dl | Out-Null
$msi = Join-Path $dl $msiName

if (-not (Test-Path $msi)) {
    Write-Host "Downloading $url"
    Invoke-WebRequest -UseBasicParsing $url -OutFile $msi
}

# Only accept an installer signed by The Document Foundation.
$sig = Get-AuthenticodeSignature $msi
if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "O=The Document Foundation") {
    throw "LibreOffice installer signature check failed: $($sig.Status) / $($sig.SignerCertificate.Subject)"
}
Write-Host "Signature OK: $($sig.SignerCertificate.Subject)"

# Administrative extract = copy files out of the .msi, nothing is installed.
if (Test-Path $raw) { Remove-Item -Recurse -Force $raw }
$p = Start-Process msiexec.exe -ArgumentList "/a", "`"$msi`"", "/qn", "TARGETDIR=`"$raw`"" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "msiexec /a failed with exit code $($p.ExitCode)" }

# Trim: drop spell-check dictionaries, UI translations, offline help and the msi copy.
if (Test-Path $lo) { Remove-Item -Recurse -Force $lo }
New-Item -ItemType Directory $lo | Out-Null
robocopy "$raw\program" "$lo\program" /E /NFL /NDL /NJH /NJS /XD "$raw\program\resource" | Out-Null
robocopy "$raw\share"   "$lo\share"   /E /NFL /NDL /NJH /NJS /XD "$raw\share\extensions" | Out-Null
robocopy "$raw\presets" "$lo\presets" /E /NFL /NDL /NJH /NJS | Out-Null
robocopy "$raw\Fonts"   "$lo\share\fonts\truetype" /E /NFL /NDL /NJH /NJS | Out-Null  # keeps document layout
Copy-Item "$raw\System64\*.dll" "$lo\program\" -ErrorAction SilentlyContinue        # VC++ runtime
Copy-Item "$raw\LICENSE.html", "$raw\license.txt", "$raw\NOTICE" $lo
$global:LASTEXITCODE = 0   # robocopy uses non-zero codes for success

if (-not (Test-Path "$lo\program\soffice.exe")) { throw "soffice.exe missing after extract" }
Remove-Item -Recurse -Force $raw
$mb = [math]::Round((Get-ChildItem $lo -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
Write-Host "LibreOffice $Version ready: $lo ($mb MB)" -ForegroundColor Green
