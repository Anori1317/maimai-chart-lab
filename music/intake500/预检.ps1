param([switch]$Stage)
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
. (Join-Path $project '项目环境.ps1')
$arguments = @('-B', (Join-Path $PSScriptRoot 'intake.py'))
if ($Stage) { $arguments += '--stage' }
& $MaiPython @arguments
if ($LASTEXITCODE -ne 0) { throw '预检中止。请检查输入或缓存，已有记录未被覆盖。' }
