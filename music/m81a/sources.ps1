# Run from project root. Reuse only the public M8-0 text manifests.
param([switch]$Weights)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = (Resolve-Path .).Path
$dest = Join-Path $root 'work/m8-1a'
$old = Join-Path $root 'work/m8-0-sources'
$bp = Get-Content "$old/bp.json" -Raw | ConvertFrom-Json
$yh = Get-Content "$old/yh.json" -Raw | ConvertFrom-Json
if ($bp.sha -ne 'fa5997af0a8210982619003269994a1be25eddf3' -or $yh.sha -ne '5e66c1ea173a8186e0d20432b841d3180cc015b5') { throw 'Source version mismatch' }
$jobs = @(
    foreach ($f in $bp.tree) {
        if ($f.path -match '^(LICENSE|pyproject.toml|basic_pitch/(__init__|constants|note_creation|inference|commandline_printing)\.py|basic_pitch/saved_models/icassp_2022/nmp\.onnx)$') {
            @{repo='bp'; file=$f.path; hash=$f.sha; url="https://raw.githubusercontent.com/spotify/basic-pitch/$($bp.sha)/$($f.path)"}
        }
    }
    foreach ($f in $yh.siblings) {
        if ($f.rfilename -match '^(app.py|model_helper.py|requirements.txt|README.md|amt/src/(config|model|utils)/[\w/]+\.py)$') {
            @{repo='yh'; file=$f.rfilename; hash=$f.blobId; url="https://huggingface.co/spaces/mimbres/YourMT3/raw/$($yh.sha)/$($f.rfilename)"}
        }
    }
)
if ($jobs.Count -ne 71) {throw "Unexpected manifest size"}
$verified = $jobs | ForEach-Object -Parallel {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $task = $_
    $name = $task.repo + '/' + $task.file
    $path = Join-Path $using:dest $name
    $local = Join-Path $using:old ($name.Replace('/','_'))
    [IO.Directory]::CreateDirectory((Split-Path $path)) | Out-Null
    if (!(Test-Path -LiteralPath $path)) {
        if (Test-Path -LiteralPath $local) { Copy-Item -LiteralPath $local -Destination $path }
        else {
            for ($attempt = 1; $attempt -le 5; $attempt++) {
                try {
                    Invoke-WebRequest $task.url -OutFile "$path.part" -ConnectionTimeoutSeconds 20
                    break
                } catch {
                    if ($attempt -eq 5) { throw }
                    Start-Sleep -Seconds $attempt
                }
            }
            if ((git hash-object --no-filters "$path.part") -ne $task.hash) { throw "blob mismatch: $name" }
            Move-Item -LiteralPath "$path.part" -Destination $path
        }
    }
    if ((git hash-object --no-filters $path) -ne $task.hash) { throw "file mismatch: $name" }
    Write-Output $name
} -ThrottleLimit 3
if ($verified.Count -ne $jobs.Count) {throw 'Incomplete source verification'}
foreach ($j in $jobs) {
    if (!(Test-Path -LiteralPath "$dest/$($j.repo)/$($j.file)")) {throw "Missing $($j.file)"}
}
Write-Output "Verified $($jobs.Count) upstream files"
if ($Weights) {
    $url = 'https://huggingface.co/mimbres/YourMT3/resolve/e45ebd70398682d54b7bb1901a5216e18f3b1824/logs/2024/mc13_256_g4_all_v7_mt3f_sqr_rms_moe_wf4_n8k2_silu_rope_rp_b36_nops/checkpoints/last.ckpt'
    $file = "$dest/last.ckpt"
    if (!(Test-Path $file)) {
        $file += '.part'
        if (!(Test-Path $file)) { Invoke-WebRequest $url -OutFile $file -ConnectionTimeoutSeconds 30 }
    }
    if ((Get-FileHash $file).Hash -ne 'ae38e415c79efd5592dcb9b658cdb99ddb11d4c4e1eaa364cab04a052473fc25') {throw 'Checkpoint integrity failure'}
    if ($file.EndsWith('.part')) { Move-Item -LiteralPath $file -Destination "$dest/last.ckpt" }
}
