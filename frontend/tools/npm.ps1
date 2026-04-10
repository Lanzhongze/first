Param(
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$Args
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$frontend = Split-Path -Parent $root
$nodeHome = Join-Path $frontend ".node"

$nodeDir = Get-ChildItem -Directory $nodeHome -ErrorAction SilentlyContinue | Select-Object -First 1
if (!$nodeDir) {
  Write-Host "Local Node not found. Bootstrapping..." -ForegroundColor Yellow
  & (Join-Path $root "setup-node.ps1") | Out-Null
  $nodeDir = Get-ChildItem -Directory $nodeHome | Select-Object -First 1
}

$npmCmd = Join-Path $nodeDir.FullName "npm.cmd"
if (!(Test-Path $npmCmd)) {
  throw "npm.cmd not found under $($nodeDir.FullName)"
}

$env:PATH = "$($nodeDir.FullName);$env:PATH"

Push-Location $frontend
try {
  & $npmCmd @Args
} finally {
  Pop-Location
}

