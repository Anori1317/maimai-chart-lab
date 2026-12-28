# M8-1B 本地复现

在项目根目录使用 PowerShell 7 和 [M8-1A 已部署的环境](../m81a/README.md)。不安装依赖。只读复用权重、代码、M3 开发集缓存和 A3-1B 的 reproduction.csv。需要 Windows、NVML、CUDA 和约 1.5 GiB 以上磁盘空间。启动前建议系统可用内存至少 6 GiB。控制器使用 M8-1A 的独立进程、整卡显存和内存保护，在 3.18 GiB 可用内存或整卡 7 GiB 附近停机。不要并行执行下列步骤，不要使用 Python -O。

```powershell
. .\项目环境.ps1
$env:PYTHONPATH = ''
$env:PYTHONDONTWRITEBYTECODE='1'
$src = "$MaiRepo/music/m81b"
$py = "$MaiRoot/work/m8-1a/env/Scripts/python.exe"
$out = "$MaiRoot/outputs/M8-1B-replay-$(Get-Date -Format yyyyMMdd-HHmmss)"
& $py -B -m unittest discover -s $src -v
if ($LASTEXITCODE) {throw 'unit tests'}
& $py -B "$src/run.py" $out prepare ym-cuda demucs-cuda bp-cpu dsh-cpu stems-cpu score-cpu
if ($LASTEXITCODE) {throw 'see run.log and resources.json in the failed stage'}
& $py -B "$src/supplement.py" $out
if ($LASTEXITCODE) {throw 'supplement'}
& $py -B "$src/visual.py" $out
if ($LASTEXITCODE) {throw 'visual'}
```

已有结果位于项目根目录 outputs/M8-1B/score-cpu。离线打开 index.html 可切换全部序列与任意片段。重复计算用新输出目录。仅执行 prepare 不会推理。预检拒绝、且该阶段目录未创建时，可待资源恢复后只列剩余阶段。每个后端首次使用 c00 作三次重复，主表每份只算第一次。准备阶段另跑原 96 秒时钟和 13 秒烟测信号生成，这两个文件不参与本轮质量评分。

- [协议](protocol.md)、[生成器](signals.py)、[编排](run.py)、[单进程驱动](worker.py)、[推理](engines.py)。已部署 YourMT3+ 经 M8-1A 的加载器复用同一模型和固定长度输入缓冲区。BP 两组共用 CPU 实现。DSH 取整前诊断在本次进程中仅绕过两句网格取整，仍有四位小数和原切音过滤。原始输出为各后端每份的 raw.npz、events.json，Y0 另有 windows、before_mix 和 decoder 诊断。仅对本项目已核对的源码快照使用这些适配器。
- [校验](checks.py)、[候选](candidates.py)、[匹配](match.py)、[评分](score.py)、[分层](details.py)。inputs.json 记录生成协议，freeze.json 和各后端 run.json 记录文件摘要。blind 目录为完整预测及所有正峰，blind_sha.json 在载入真值评分前生成。首次核对因模块路径未加载中止，在 worker.py 补充评分进程的项目导入目录。第一轮完整评分的资源表与过程监测同名，已拆成 backends.csv 和 resources.csv。两次完整评分的 22 张统计表逐一核对一致，历史记录保留在 failed-check-1 与 score-first，复现无需制造失败。
- scores.csv、per_clip.csv 的 task 区分 time、joint、class、drum，ms 表示匹配容差，ref、pred、tp 为参考、提议、命中数。pr_*.csv 保留每个分数块的完整 PR。ap.csv 为非插值 AP。diagnostics.csv 和 clip_metrics.csv 中 num/den 是命中数与参考数、误报数与秒数，或绝对误差和与可配对数。分母为零时留空。
- coverage.csv 保留每个非鼓参考的逐方法命中位。matches.csv 只列命中，errors.csv 为误差分位数。added.csv 和 differences.csv 记录 B2 归因。confusion.csv、missing_tie.csv、tie_counts.csv、paired.csv、m3_local.csv 分别为声部、接缝、配对重采样和既有峰表记录。tables_sha.json 记录 22 表校验值。
- [事后诊断](supplement.py) 只回读冻结候选，增加 strata.csv 和 incremental.csv，校验见 extra_sha.json。等预算按每份 B1 输出数截断，分数相同按时间、音高顺序取，不按参考挑峰。[绘图](visual.py) 从完整 PR 和结果生成 overview.svg 及交互页。仓库仅保留汇总图与报告，音频、逐项记录和缓存留在本机。
