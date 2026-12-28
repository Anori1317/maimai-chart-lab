# PowerShell 7, run from the local project root. Does not modify either base environment.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
. .\项目环境.ps1
$home8 = Join-Path $MaiRoot 'work/m8-1a'
$venv = Join-Path $home8 'env'
if (Test-Path -LiteralPath $venv) {throw "Refusing to replace $venv"}
$bases = @('early/work/orbit/env/Lib/site-packages','work/env/Lib/site-packages')
foreach ($base in $bases) {
    if (!(Test-Path -LiteralPath $base -PathType Container)) { throw "Missing local baseline: $base" }
}
$env:UV_CACHE_DIR = "$home8/uvcache"
$env:UV_LINK_MODE = 'copy'
$env:UV_CONCURRENT_DOWNLOADS = '2'
$env:PYTHONPATH = ''
$env:NUMBA_CACHE_DIR = "$home8/numba"
$env:TORCH_HOME = "$home8/torch"
$env:HF_HOME = "$home8/hf"
New-Item $home8 -ItemType Directory -Force | Out-Null
uv venv --python $MaiPython $venv
if ($LASTEXITCODE) {throw 'uv venv failed'}
foreach ($base in $bases) {
    robocopy $base "$venv/Lib/site-packages" /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NP /XF *.pyc *.pth /XD __pycache__ _virtualenv
    if ($LASTEXITCODE -ge 8) {throw "Copy failed: $base"}
}
$exe = Join-Path $venv 'Scripts/python.exe'
$extra = @(
    'psutil==7.1.3','nvidia-ml-py==13.580.82','onnxruntime-gpu==1.22.0',
    'flatbuffers==26.12.11','protobuf==5.29.5','coloredlogs==15.0.1','humanfriendly==10.1',
    'mido==1.3.3','mir-eval==0.8.2','pretty-midi==0.2.11','resampy==0.4.2',
    'importlib-resources==7.1.0','transformers==4.45.1','tokenizers==0.20.3',
    'deprecated==3.0.1','wrapt==2.5.2','pytorch-lightning==2.5.5',
    'torchmetrics==1.8.2','lightning-utilities==0.15.3','pyreadline3==5.0.5'
)
uv pip install --python $exe --no-deps @extra
if ($LASTEXITCODE) {throw 'Dependency installation failed'}
uv pip check --python $exe
if ($LASTEXITCODE) {throw 'Dependency check failed'}
& "$PSScriptRoot/sources.ps1" -Weights
