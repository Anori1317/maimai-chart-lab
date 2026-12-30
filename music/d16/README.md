# D16 本机复核

用户在 MiaCode 内验收。打开 [双槽工程目录](../../../outputs/D16/MiaCode/charts/) 任一曲目的 maidata.txt。紫谱是 A，白谱是 Q。两槽只有落点时间不同。无需网页、网络或额外安装。音频与结果只留本机。原 12 份单槽对照保存在 outputs/D16/试听工程/charts。

## 复核已有结果

在 D:\舞萌写谱 下运行 PowerShell。以下只读已锁材料，复算特征后处理、合成样例与工程。执行复核前请勿用编辑器覆盖存档，改谱请复制曲目整个目录。

~~~powershell
. .\项目环境.ps1
$g = "$MaiRepo/music/d16"
$cpu = "$MaiRoot/work/m8-1a/env/Scripts/python.exe"
$env:CUDA_VISIBLE_DEVICES = "-1"
$env:HF_HUB_OFFLINE = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "4"
& $MaiPython -B "$g/test16.py"
~~~

还可运行下列两行，使用两份独立的本地 MiaCode MCP 副本和仓库时间线解析器再次回读。先核对同名内容，不覆盖已有工程。不启动桌面。

~~~powershell
& $MaiPython -B "$g/charts16.py"
& $MaiPython -B "$g/pairs16.py"
~~~

## 从空输出复算或断点续跑

仅在原有本地授权数据及依赖可用的独立工作副本复算。先运行上方环境设置。下面逐行运行，任一非零退出即停。已封存目录请直接跑 test16.py，无需重算模型。prepare16 校验原始音频及登记信息，固定输入只读六首。fixtures 不依赖模型结果。

~~~powershell
& $MaiPython -B "$g/prepare16.py"
& $cpu -B "$g/infer16.py" smoke
& $MaiPython -B "$g/fixtures.py"
& $cpu -B "$g/infer16.py" batch
& $cpu -B "$g/resume16.py"
& $MaiPython -B "$g/process16.py"
& $MaiPython -B "$g/charts16.py"
& $MaiPython -B "$g/pairs16.py"
& $MaiPython -B "$g/test16.py"
~~~

CPU 阶段启动需可用内存 ≥4.3 GiB，低于 3.18 GiB 保护退出。先检查 work/D16 的同号 JSON 与对应缓存。Dettato 首窗成功后从 batch 继续，已有 cached.json 时仅从鼓轨 resume16 继续，已有 cache-lock.json 时从 process16 继续。resume16 使用 infer16 的原分轨流程，限制算子缓存并定期回收自身工作集。保护触发时等待内存恢复，不能下调阈值。失败轮次的耗时不计入单窗耗时。首次计算时不同批次回收间隔不同，不影响推理配置。锁内包含运行资源及本机文件摘要，跨环境复现实验应比对时刻、键位和解析统计，不要求计时记录相同。

数据链见 outputs/D16 下的 plan.json、windows.json、rhythm-lock.json、fixtures.json、cache-lock.json、events-lock.json、chart-lock.json、pair-lock.json、verification.json、delivery-lock.json。谱面时刻在 points.csv 的 A/Q 列，相对核心起点，单位毫秒，工程定位需加 2000。原曲毫秒为 original_A / original_Q。evidence/<编号>.json 中 long 的 begin/end 单位秒，相对 16 秒片段起点，含跨窗证据。
