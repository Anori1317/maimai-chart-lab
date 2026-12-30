# D13 / D14 本机复核

原目录只读重放 test13.py 和 seal13.py。5 项测试覆盖生成参考、间距与边界、一对一、16 个池窗的逐条预测、两轮汇总和原始表逐字节复算。D13 与 D14 共享源文件、时间锁和缓存。CPU 八窗推理及落盘合计 243.52 秒，进程峰值 0.723 GiB，最低可用约 4.23 GiB。无需重训或新依赖。

以下为新副本全量恢复顺序，保持 D10、D11 原锁，D13 / D14 输出为空。CPU 运行阶段可按窗续跑，表格与锁独占写入。只在两池均达到时间门槛时执行 impact13 和 compare13。末尾 Node 回归需要本机已安装 Playwright 及 Edge，在无头静音临时浏览器运行。

~~~powershell
. .\项目环境.ps1
$g="$MaiRepo/music/d13"
$env:CUDA_VISIBLE_DEVICES="-1"
$env:OPENBLAS_NUM_THREADS="1"
& $MaiPython -B "$g/bench13.py" freeze
& "$MaiRoot/work/m8-1a/env/Scripts/python.exe" -B "$g/bench13.py" cpu
& $MaiPython -B "$g/predict13.py"
& $MaiPython -B "$g/score13.py"
& $MaiPython -B "$g/test13.py" -v
& $MaiPython -B "$g/impact13.py"
& $MaiPython -B "$g/compare13.py"
node "$g/switch.cjs"
& $MaiPython -B "$g/seal13.py"
~~~

D13 tables/frozen.csv 为 A 锁定身份误差，trace.csv 为每个容差重新一对一。D14 removed.csv 标明原匹配、打击来源及纯结束邻近。D13 对照页从 D10 原版取音频，点击时刻与两套工程一一对应。
