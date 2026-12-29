# Run in PowerShell 7 from project root. Two public metadata requests only.
param([Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Revision,[switch]$SnapshotOnly)
$ErrorActionPreference='Stop'
. .\项目环境.ps1
$folder="$MaiRoot/work/扩库-02-$Revision"
$dest="$MaiRoot/outputs/扩库-02-$Revision"
if((Test-Path $folder) -or (Test-Path $dest)){throw 'Use a fresh revision'}
New-Item -ItemType Directory $folder | Out-Null
Invoke-WebRequest 'https://adxdls.saop.cc/llms-full.txt' -MaximumRedirection 0 -TimeoutSec 45 -OutFile "$folder/llms-full.txt"
$OutputEncoding=[Text.UTF8Encoding]::new($false)
(Invoke-WebRequest 'https://adxdls.saop.cc/charts' -MaximumRedirection 0 -TimeoutSec 45).Content.ToString() | & $MaiPython -B "$PSScriptRoot/capture.py" $folder
if($LASTEXITCODE){throw 'Catalogue pages inconsistent'}
if(!$SnapshotOnly){
    & $MaiPython -B "$PSScriptRoot/build.py" $folder $dest
    if($LASTEXITCODE){throw 'Build failed'}
    & $MaiPython -B "$PSScriptRoot/verify.py" $folder $dest
    if($LASTEXITCODE){throw 'Verification failed'}
}
