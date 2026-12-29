# D03　本地重放与恢复

项目根目录加载环境后运行。所有曲库、标签、峰表和逐曲明细留在仓库外。只读 [协议](protocol.md)、[划分](../../../outputs/D03/split.csv) 和 [平衡表](../../../outputs/D03/balance.csv)。不启动任何外部服务。

~~~powershell
. .\项目环境.ps1
$g = "$MaiRepo/music/diag03"
$env:OMP_NUM_THREADS="5"
$env:OPENBLAS_NUM_THREADS="1"
$env:MKL_NUM_THREADS="1"
& $MaiPython -B "$g/test_diag.py"
& $MaiPython -B "$g/audit.py"
~~~

复现整轮时在独立项目副本内从空的 work/D03、outputs/D03 开始。不要覆盖原结果。项目环境为 Windows，内存检测依赖 Windows API。

1. 锁划分之前运行 music/intake500/buddies_release.py verify 核验全库登记；划分锁定后不要重扫全库。历史回放命令为 `& $MaiPython -B "$MaiRepo/music/audit_onsets.py" work/features work/frames work/groups outputs/D03/history`。随后执行 history.py，从原帧缓存逐折重训增强版，并用 34 首重新提取的 112 列对照缓存前缀。没有重新推理 MuQ、Demucs 和 DSH。历史脚本仅在空副本运行一次。
2. prepare.py freeze 生成并锁定清单。prepare.py build 按工程验摘要、提取特征与标签，逐项落盘，重启时检查已有回执。锁后只访问 jobs.json 中训练或验证工程；split.csv 保留测试分组登记。模型输入无标签。验证官谱只用于评分，没有送入抽帧、拟合和门槛选择。
3. test_diag.py 核对合成例与原 M7、sklearn AP、分组覆盖。fit.py --smoke 跑最小档一折，fit.py 续跑全部。每次独立保存任务清单、实际训练/校准组、阈值、资源和预测峰表。恢复时比对脚本、数据和预测摘要，不依赖持久分类器。预检计数原误写为 60，首折启动前纠正为 72，原任务表未变。首个 fit-lock.json 为失效的预检记录，正式锁为 fit-lock-v2.json。
4. score.py 仅在全部 72 份预测锁齐后执行，可按模型续跑。report.py 生成 tables，plot.py 生成曲线，audit.py 重查并封存。报告表和图独占创建。运行中断后先核对阶段输出，不在已有表上覆盖写入。

by_seed 为每设置、种子、分区、难度的曲均值与原始计数。learning 为三种子均值，计数可能有小数。strata 在满档主模型下分层，按组聚合三次重复，绝对次数为三次之和，groups 与指标的 _n 是不重复组数。per_chart 是逐谱复核表。paired 用同组同谱匹配后按种子平均差，区间只反映曲间变化。train_paired_gap 表示折外减训练，oof_paired_gap 表示训练减折外。flux 的阈值 0 只用于保留全部峰，勿用其 F1 或 0.50 列与模型部署门槛作比较。

coverage 是全峰一对一可覆盖点比例；run_cover 是全谱固定匹配下可完整覆盖的串比例。oracle_rate 逐个参考串在其时间窗内独立匹配，允许任意抑制多余峰，给出孤立短串可达上界。window_cover 限定连续窗口的排序正例，和上述两个指标不同。pass_rate 才是原 M7 完整、无串内误加且保住串后停顿的比例。gap_error 不要求前串完整。miss_candidate、miss_selection、inside、after、passed 分摊所有参考串，前两项按固定全峰分配区分潜在缺峰和已覆盖仍漏，不能直接解释为听觉漏音。
