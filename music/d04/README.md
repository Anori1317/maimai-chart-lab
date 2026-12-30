# D04 离线复核

[协议](protocol.md) · [报告](../D04.md) · [窗口清单与依赖锁](../../../outputs/D04/plan.json) · [预测锁](../../../outputs/D04/prediction-lock.json) · [结果锁](../../../outputs/D04/results-lock.json)

在项目根目录执行，沿用 work/m8-1a/env 和项目环境。禁止从外部补取材料。脚本不读测试曲音频。原 M3 38 谱历史 cases 表只在锁定预测后用于抽取所选参考；D03 标签按所选训练曲回读核对。Dettato 离线权重位置和版本见 [早期源码核验](../dettato/mechanisms.md)。脚本使用 Windows 路径和内存监控。

~~~powershell
. .\项目环境.ps1
$g="$MaiRepo/music/d04"
$cpu="$MaiRoot/work/m8-1a/env/Scripts/python.exe"
$env:CUDA_VISIBLE_DEVICES="-1"
$env:OMP_NUM_THREADS="4"
$env:OPENBLAS_NUM_THREADS="1"
$env:MKL_NUM_THREADS="1"
& $MaiPython -B "$g/test_d04.py" -v
& $MaiPython -B "$g/audit.py"
~~~

audit.py 从已存的激活与音符重算全部提议与七张统计表，逐字节比较。若需重新解码而不重跑网络，使用 `& $cpu -B "$g/infer.py" replay`，读六张图和隐表示，核对三套起音、尾点、音高、槽及分数字段，另存资源日志。每次正式转录已做一次这样的落盘复读。

从头复算只在独立副本中使用空 work/D04、outputs/D04。先按上面加载环境，再按以下顺序运行。每步应确认退出码 0，失败先核对依赖与可用内存。

~~~powershell
& $cpu -B "$g/scope.py"
& $cpu -B "$g/infer.py" smoke
& $cpu -B "$g/infer.py" batch
& $MaiPython -B "$g/blind.py"
& $MaiPython -B "$g/summary.py"
& $MaiPython -B "$g/audit.py"
~~~

- scope.py 需使用含 psutil 的原隔离环境。只有 scope.py 复用旧 worker 的模型及源码锁校验。推理要求系统可用 ≥4.3 GiB，约每 50 ms 检查，低于 3.18 GiB 退出。单窗独立回执，batch 重启时核对已完成项，不重跑。若发生异常退出，原进程内尚未落盘的资源采样无法恢复，应保留异常记录并单列重启后的资源范围。每个进程只使用 CPU，不初始化 NVML。
- 结果均在 outputs/D04/tables。charts 逐谱，methods 合并计数及曲均，windows 是不重复的 10 个物理窗，points、runs、examples 为逐点、逐串、预测事件，bands 按前距、四轨、M3 去向、默认解码去向分解。Mbudget 表内缺额为 K 减实际预测数。equal 中非冗余和修复字段相对等 K 的 M，其他行相对原 M。J 只在 natural。案例表 J 行仅列新增提议。所有时间以音频秒计，runs.start 为相对核心起点，其他 time 为整曲绝对时间。
- 由时间序一对一匹配得到命中集合后算 AP。ap 为候选内 AP，ap_all 使用所有参考作正例分母。无命中置零。相对 M 的非冗余命中计参考集合差，不能直接当净新增。duplicates 指未匹配但有 ±25 ms 邻近参考的提议，可能包含和弦、时间冲突；near20 是相邻预测小于 20 ms 次数。两者均不能证明转录器重复识别了同一个音符。
- 私有数据与逐项统计留在工作区。统计不写回旧库或原模型，任何复算应沿用同一材料和版本。
