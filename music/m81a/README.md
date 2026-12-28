# M8-1A 本机环境与复现

[中文报告](../M8-1A.md) · [信号、资源监控与入口](bench.py) · [后端](worker.py) · [YourMT3+](your.py) · [落盘验收](audit.py)

## 运行条件

在舞萌项目根目录打开 PowerShell 7，仓库应位于其下的 maimai-chart-lab。验证环境是 Windows、Python 3.12.15、uv 0.13.7、PyTorch 与 torchaudio 2.11.0+cu128、Transformers 4.45.1、ONNX Runtime GPU 1.22.0、NumPy 2.4.6、librosa 0.11.0、soxr 1.2.0、Demucs 4.0.1。完整快照在本地 outputs/M8-1A/environment.txt。CPU 模式也使用本机 NVIDIA 驱动的 NVML 监控整卡，脚本未适配无驱动主机。

以下假定本机已有 work/m8-1a/env。运行前保留至少约 5.5 GiB 可用内存，建议 6.5 GiB 以上。CPU 与 GPU 分进程依次执行。监控每约 50 ms 取样，系统可用低于 3.18 GiB、整卡超过 7 GiB 或单进程运行超过 600 秒就中止本次工作进程。资源变化快时仍有采样延迟。勿同时启动其他大模型。

```powershell
. .\项目环境.ps1
$env:PYTHONPATH = ''
$h8 = Join-Path $MaiRoot 'work/m8-1a'
$py = "$h8/env/Scripts/python.exe"
$src = "$MaiRepo/music/m81a"
$env:UV_CACHE_DIR = "$h8/uvcache"
$env:NUMBA_CACHE_DIR = "$h8/numba"
$env:TORCH_HOME = "$h8/torch"
$env:HF_HOME = "$h8/hf"
$env:M81_TRIM_SELF = '1'
uv pip check --python $py
if ($LASTEXITCODE) {throw 'environment'}
& "$src/sources.ps1" -Weights
& $py -B -m unittest discover -s $src -v
if ($LASTEXITCODE) {throw 'tests'}
$out = "$MaiRoot/outputs/M8-1A/replay-$(Get-Date -Format yyyyMMdd-HHmmss)"
& $py -B "$src/bench.py" $out prepare ym-cuda bp-cuda ym-cpu bp-cpu dsh-cpu demucs-cpu demucs-cuda
if ($LASTEXITCODE) {throw 'See resources.json and run.log'}
& $py -B "$src/audit.py" $out
if ($LASTEXITCODE) {throw 'audit'}
```

M81_TRIM_SELF 仅对 Windows 上的 YourMT3+ CUDA 工作进程生效。启用时预检至少 5.35 GiB，关闭时至少 6.1 GiB。预检失败可在资源恢复后用同一目录只运行尚未建目录的项。已建目录不可覆盖，若存在失败项请换新输出目录从 prepare 重跑。只跑 CPU 时，bench.py 的参数使用 `prepare bp-cpu ym-cpu dsh-cpu demucs-cpu`，audit.py 在输出路径后加 `--cases bp-cpu ym-cpu dsh-cpu demucs-cpu`，得到 partial.json。

只回读已交付的完整结果无需启动模型。在设置上述路径变量后运行以下命令，会重建派生汇总与双轴对照，不改原始推理文件。

```powershell
& $py -B "$src/audit.py" "$MaiRoot/outputs/M8-1A/verified"
```

## 重建独立环境

本机已经部署，无需重装。[setup.ps1](setup.ps1) 汇总实际分步构建方法，在空目标上执行 `& .\maimai-chart-lab\music\m81a\setup.ps1`。已有 env 时会拒绝覆盖。脚本已做语法检查，未为测试脚本另复制第二套 5 GiB 环境。需保留本机两套 Python 基础包目录 early/work/orbit/env 与 work/env，以及 M8-0 的公开清单 work/m8-0-sources/bp.json、yh.json。它从基础环境复制 site-packages 到新虚拟环境，再安装指定增量包，适用于当前迁移目录，单独克隆仓库不足以重建。变更基础包前后可用 uv pip freeze 对照本地快照。

[sources.ps1](sources.ps1) 复用清单和缓存。如缺源码或权重，会从固定的 GitHub 与 Hugging Face 版本下载。下载时不传本地音频。若残留 .part 导致校验失败，先保留失败文件另作诊断，确保使用新的临时文件重新下载。DSH 引擎和 HTDemucs 权重分别从 DSH/dsh-sheet-music/engine 与 work/torch/hub/checkpoints 只读加载。两者为本机前置文件，脚本不自动下载替换。

## 输出与判读

- `clock.json` 记录脉冲样本与误差，`markers.json` 记录测试输入。WAV 容器元数据可能随生成时刻不同，跨批次需比较解码后 PCM。本次 13 秒单声道小端 float32 PCM 的 SHA-256 为 `0c0ce9c4a9a0b081db0f758dd716da80a349e5d1c0f0d4af3d3b714471a19c50`。
- `summary.json` 汇总时钟、七组结果、跨设备差异和技术探针。probes 按相同音高、标记起止各外扩 100 ms 列出附近事件，不能视为一对一匹配。重复音起音峰另取 ±33 ms 局部最大值。时间轴侧表用 id 连接官方输出。
- 各后端目录的 metrics.json 保存设备、参数、试次时间、数组差值与 SHA。resources.csv 和 resources.json 记录采样与峰值。events.json、trials.json、features.npz 及可选 windows.json、variants.json、before_mix.json 的字段见报告。读取数组必须禁用 pickle。
- 正式验证采用 verified 目录，v1、v2 保留前序运行与中止记录。只同步代码、方法和报告。
