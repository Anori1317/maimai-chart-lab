# D08 折外等预算复核

[预注册](protocol.md) · [结论](../D08.md)。根目录 PowerShell 环境，保留原相对路径。仅依赖 D03 原 285 组的三折折外缓存、D06 oof 预测、已授权音频和本机 Dettato。划分表只用来核对训练白名单，禁止换入其他分区。固定验证与独测不加载音频、峰或标签。表及缓存均只留本地。

## 已完成结果的只读复核

```powershell
. .\项目环境.ps1
$g="$MaiRepo/music/d08"
$cpu="$MaiRoot/work/m8-1a/env/Scripts/python.exe"
$env:CUDA_VISIBLE_DEVICES="-1"
$env:OPENBLAS_NUM_THREADS="1"
$env:MKL_NUM_THREADS="1"
$env:OMP_NUM_THREADS="4"
& $MaiPython -B "$g/test08.py" -v
& $MaiPython -B "$g/seal08.py"
```

全量回归重放预先落盘的起音图，重选等预算候选，逐字节比对六张评分表。不重做网络推理。seal08.py 首次建立结果锁，以后只核验。

## 新副本与断点

仅在 D08 输出为空的独立副本从第一步开始，每步成功后继续。源工程、上游缓存与模型不可换版。推理环境和项目分析环境分别使用上述两个解释器。

```powershell
& $cpu -B "$g/study.py"
& $cpu -B "$g/test08.py" Blind -v
& $cpu -B "$g/cpu.py" smoke
& $cpu -B "$g/cpu.py" batch
& $cpu -B "$g/rank08.py"
& $MaiPython -B "$g/evaluate08.py"
& $MaiPython -B "$g/diagnose.py"
& $MaiPython -B "$g/test08.py" -v
& $MaiPython -B "$g/seal08.py"
```

- study 从 D06 的 work/D06/oof.json 和对应锁取无标签提议。outputs/D08/plan.json 固定工程、窗口、原峰、阈值和输入摘要。已预检的 105 组中只有 46 组能在一窗内作同槽同种子比较。
- smoke 固定第一窗，batch 验证并跳过已落盘的工程。沿用 D04 CPU 内存保护，启动时可用 ≥4.3 GiB，低于 3.18 GiB 自动退出。若中断，在释放内存后重跑未完成的模式。work/D08 每窗 NPZ 保存六图与 on/off 两套解码（同键抑制开/关），JSON 保存输入摘要、耗时及资源。原始音频不另存。仅存在 NPZ 时需重算并逐数组核对，不覆盖已有 NPZ。
- cached.json 核对全批，rank08 将原锚左右和补点的原始音高证据、R/T 分数与选择锁在 work/D08/ranking.json。只有 prediction-lock.json 核验成功才加载所选工程标签。评分和附加诊断使用独占新目录，若中断保留部分表，在没有该阶段输出的工作副本上从上次完整锁恢复。
- tables/candidates.csv 的 frame 为整曲 10 ms 帧，peak_frame 是 Dettato 20 ms 图映射到的 10 ms 帧，键为 MIDI 编号。hit_J 是全 J 联合插回时的匹配，hit_R/T 留空表示未提议。suppressed 统计关抑制有、开抑制无的同槽同键同时刻事件，不能推断时刻一定失去全部起音。
- cells 是同曲同槽同种子单元。hits 是被匹配的补点，net_hit 是原谱参考净增命中，可能因一对一重排不同。affected 列受补点覆盖或状态变化的串，exposed 为实例数，空白中的点按严格开区间计。overall 的 runs 是对应候选单元的整谱串数，不代表窗口内串数。K 是 R/T 的共同预算，J 为窗内全补。paired 为 T 减 R，误加、损失和破坏越低越好。
- diagnostics 只作事后解释。order_cells 在全 J 匹配有正有负的单元枚举正负对，同分记半，先单元再曲等权。混合单元依赖评分结果，不用于选窗、预算或验收。
