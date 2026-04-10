Param(
  [string]$Version = "20.20.2",
  [ValidateSet("x64","x86","arm64")]
  [string]$Arch = "x64",
  [bool]$InstallDeps = $true
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$frontend = Split-Path -Parent $root
$nodeHome = Join-Path $frontend ".node"
$cacheDir = Join-Path $frontend ".cache"
$zipName = "node-v$Version-win-$Arch.zip"
$zipPath = Join-Path $cacheDir $zipName
$distUrl = "https://nodejs.org/dist/v$Version/$zipName"
$extractDir = Join-Path $nodeHome "node-v$Version-win-$Arch"

New-Item -ItemType Directory -Force -Path $cacheDir | Out-Null
New-Item -ItemType Directory -Force -Path $nodeHome | Out-Null

if (!(Test-Path $extractDir)) {
  if (!(Test-Path $zipPath)) {
    Write-Host "Downloading Node.js $Version ($Arch)..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri $distUrl -OutFile $zipPath
  } else {
    Write-Host "Using cached zip $zipName" -ForegroundColor DarkGray
  }

  Write-Host "Extracting to $extractDir ..." -ForegroundColor Cyan
  Expand-Archive -Path $zipPath -DestinationPath $nodeHome -Force
}

$nodeExe = Join-Path $extractDir "node.exe"
$npmCmd = Join-Path $extractDir "npm.cmd"

if (!(Test-Path $nodeExe) -or !(Test-Path $npmCmd)) {
  throw "Node bootstrap failed: missing node.exe or npm.cmd under $extractDir"
}

$env:PATH = "$extractDir;$env:PATH"

Write-Host "Node:" -NoNewline
& $nodeExe -v
Write-Host "npm :" -NoNewline
& $npmCmd -v

if ($InstallDeps) {
  Write-Host "Installing dependencies (npm ci)..." -ForegroundColor Cyan
  Push-Location $frontend
  try {
    & $npmCmd ci
  } finally {
    Pop-Location
  }
}

Write-Host "Done. You can now run:" -ForegroundColor Green
Write-Host "  .\tools\npm.ps1 run dev"
Write-Host "  .\tools\npm.ps1 run build"

