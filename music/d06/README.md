# D06 本地复核

在项目根目录用 PowerShell 运行。需要原 D03、D05 缓存与锁。已有结果只复核，不覆盖。

```powershell
. .\项目环境.ps1
$G="$MaiRepo/music/d06"
& $MaiPython -B "$G/test_d06.py" -v
& $MaiPython -B "$G/seal.py"
```

仅在另一个保持原相对路径且 D06 输出为空的工作副本全量复算。先读 protocol.md，按顺序执行，折外结构检查不得用来改参数。

```powershell
& $MaiPython -B "$G/propose.py" oof
# 核对 1764 个谱种子实例、4948 个节奏合格空隙
& $MaiPython -B "$G/propose.py" valid
# 核对 378 个谱种子实例、1412 个节奏合格空隙及 prediction-lock.json
& $MaiPython -B "$G/score06.py"
& $MaiPython -B "$G/test_d06.py" -v
& $MaiPython -B "$G/seal.py"
```

恢复点为 work/D06 的 oof.json 和 valid.json 及 outputs/D06 同名阶段锁。中断时从未完成阶段接续。评分独占新建 tables，若有残表则保留现场，在干净副本用已锁预测重新评分。seal.py 首次生成摘要，以后只核对。全部时间以秒计，帧号每帧 10 ms。表中 part=valid 是固定验证，slot=4/5/6 对应红紫白，arm=A/U/J 对应原选择、无 B、要求 B。
