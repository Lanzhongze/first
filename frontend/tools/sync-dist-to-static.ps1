Param()

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$toolsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$frontendDir = Split-Path -Parent $toolsDir
$repoRoot = Split-Path -Parent $frontendDir

$sourceDist = Join-Path $frontendDir "dist"
$targetStaticWeb = Join-Path $repoRoot "static\web"

if (!(Test-Path (Join-Path $sourceDist "index.html"))) {
  throw "dist/index.html not found. Run build first: .\tools\npm.ps1 run build"
}

if (!(Test-Path $targetStaticWeb)) {
  New-Item -ItemType Directory -Path $targetStaticWeb | Out-Null
}

# Keep static/web in sync with the latest Vite output.
Get-ChildItem -Path $targetStaticWeb -Force | Remove-Item -Recurse -Force
Copy-Item -Path (Join-Path $sourceDist "*") -Destination $targetStaticWeb -Recurse -Force

Write-Host "Synced frontend/dist -> static/web"
