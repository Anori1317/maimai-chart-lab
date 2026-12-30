# 在项目根目录用 . .\项目环境.ps1 加载，仅影响当前 PowerShell 会话。
$MaiRoot = $PSScriptRoot
$MaiRepo = Join-Path $MaiRoot 'maimai-chart-lab'
$MaiPython = Join-Path $MaiRoot 'work\env\Scripts\python.exe'
$env:CHARTS_DIR = Join-Path $MaiRoot 'early\outputs\MiaCode-MCP\charts'
$env:EVENTS_JSONL = Join-Path $MaiRoot 'early\outputs\舞萌学习库\events.jsonl'
$env:SOLIPS_CHART = Join-Path $env:CHARTS_DIR '011379 sølips\maidata.txt'
$env:SOLIPS_INDEX = Join-Path $MaiRoot 'early\work\maps.json'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = Join-Path $MaiRoot 'DSH\dsh-sheet-music\engine'
$env:TORCH_HOME = Join-Path $MaiRoot 'work\torch'
$env:NUMBA_CACHE_DIR = Join-Path $MaiRoot 'work\numba'
$env:HF_HUB_OFFLINE = '1'
$ffdir = Join-Path $env:APPDATA 'npm'
if (($env:Path -split ';') -notcontains $ffdir) { $env:Path = "$ffdir;$env:Path" }
