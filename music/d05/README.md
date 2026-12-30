# D05 本地复核与恢复

[预注册](protocol.md) · [报告](../D05.md) · [校验锁](../../../outputs/D05/seal.json) · [分组与样本条件](../../../outputs/D05/plan.json)

沿用 D03 本地环境、数据锁和抽帧顺序。必须已具备 outputs/D03、work/D03 及诊断脚本。无需任何新依赖、联网或 GPU。项目根目录执行，使用非优化模式的 Python。

~~~powershell
. .\项目环境.ps1
$g="$MaiRepo/music/d05"
$env:CUDA_VISIBLE_DEVICES="-1"
$env:OPENBLAS_NUM_THREADS="1"
$env:MKL_NUM_THREADS="1"
$env:OMP_NUM_THREADS="5"
& $MaiPython -B "$g/test_d05.py" -v
& $MaiPython -B "$g/release.py"
~~~

从空白副本重跑时先独立创建 work/D05 与 outputs/D05 空目录，保留 D03 原锁。依序运行 experiment.py --smoke（原基线第 0 折重训及 B 首折）、experiment.py（续跑全部）、measure.py（锁后逐谱评分）、tables.py、test_d05.py -v、release.py。每步检查退出码，运行中断时先看每次拟合与评分的 JSON 回执。已有模型预测会核对代码、配置和摘要后跳过，未保存分类器。启动预留至少 4.12 GiB，低于 3.18 GiB 终止拟合。表格目录独占创建，复算不要覆盖旧表。计时、可用内存和文件摘要属于单次运行记录。

- A 为锁定 D03。B、F、K 使用相同新峰表，R 复用 A 峰表。B 是唯一主比较，各诊断臂的 AP 和候选上界仍按原始全峰计算。K 按 A 每谱预测数截 B 峰，R 按 B 每谱预测数截 A 峰。等数量不足记 short，不补虚点。槽 4、5、6 为红、紫、白。
- by_chart 含逐谱逐种子 5 种结果，阈值仅对 A、F、B 有意义。by_seed 在同一分区、槽、实验臂、种子内先按谱打分再组均，原始计数按谱求和。overall 在 by_seed 上对种子取均值，计数可能为小数。_n 是有效组数。pass_rate 为含停顿通过率，complete_rate 只要求全中，run_ap 是 D03 连续峰窗口的条件 AP，非整串放行率。oracle_rate 允许独立删去杂峰测孤立串上界。lost 是全峰可覆盖点数减实际命中数，miss_selection 是全峰匹配可覆盖仍未全中的串数。
- paired 和 by_group 以同曲同谱同种子相减，先组内再跨种子平均；只用两侧都有值的样本。B-A 主比较，F-A 固定原门槛，B-F 表示重校准影响，K-A 和 B-R 分别按 A 和 B 的每谱数量对齐。fast / by_chart_gap 为分段计数。overlap / by_chart_overlap 分目标档与对照档，other_only 是对照档独有点，fp_near_other 是目标谱的误加中可一对一配到这些点的数量。三档齐的曲目在 by_chart 的共享定义为匹配任意其他档，两两表仅按指定对照档。
- 所有原始数据、私有表格和预测保留本地。资源列比较仅限本机运行。没有拟合验证门槛，没有独测输出。
