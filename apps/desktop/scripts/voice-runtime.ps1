# Build a private, relocatable Python runtime. Never modify the user's PATH.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$root = Join-Path $PWD 'voice-runtime'
New-Item -ItemType Directory -Path $root -ErrorAction Stop | Out-Null
$archive = Join-Path $env:TEMP 'hamroh-python-3.11.9.zip'
Invoke-WebRequest https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip -OutFile $archive
if ((Get-FileHash $archive).Hash -ne '009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b') {
  throw 'Python archive checksum mismatch'
}
Expand-Archive $archive -DestinationPath $root
# ._pth isolates the interpreter. Only the packaged runtime and sibling scripts are visible.
Set-Content "$root/python311._pth" -Encoding ascii -Value @('python311.zip','.','packages','../voice','import site')
python -m pip install --target "$root/packages" --only-binary=:all: --no-binary=pyaes --no-compile telethon==1.42.0 pyaes==1.6.1 segno==1.6.6 pypdf==6.13.2 faster-whisper==1.2.1 sounddevice==0.5.3 numpy==2.2.6 onnxruntime==1.22.1 huggingface-hub==0.34.4
if ($LASTEXITCODE) { throw 'Voice dependencies failed' }
$env:HF_HUB_DISABLE_XET='1'
$env:HF_HUB_DISABLE_TELEMETRY='1'
Push-Location $root
try {
  for ($i=1; $i -le 3; $i++) {
    & .\python.exe -B ..\voice\setup.py
    if (!$LASTEXITCODE) { break }
    if ($i -eq 3) { throw 'Voice download failed' }
    Start-Sleep -Seconds 10
  }
  if (Test-Path speech/.cache) { Remove-Item speech/.cache -Recurse -Force }
  & .\python.exe -B ..\voice\verify.py
  if ($LASTEXITCODE) { throw 'Offline inference failed' }
} finally { Pop-Location }
