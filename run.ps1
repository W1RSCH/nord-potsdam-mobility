$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if (-not $py) { throw 'Python 3.12 oder neuer wurde nicht gefunden. Bitte Python installieren und erneut starten.' }
    python -m venv .venv
}

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$hasNetworkX = & $python -c 'import networkx, numpy' 2>$null
if ($LASTEXITCODE -ne 0) {
    & $python -m pip install -r requirements.txt
}

& $python 'trafficdesk\server.py'
