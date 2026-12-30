# D10 本地重放

保留旧锁和输出。在根目录运行只读测试。首次封存需有全部工程和试听页。已有 seal 时只校验。

~~~powershell
. .\项目环境.ps1
$g="$MaiRepo/music/d10"
$cpu="$MaiRoot/work/m8-1a/env/Scripts/python.exe"
$env:CUDA_VISIBLE_DEVICES="-1"
$env:OPENBLAS_NUM_THREADS="1"
& $MaiPython -B "$g/test10.py" -v
& $MaiPython -B "$g/seal10.py"
~~~

空副本复建时保留上游相对结构与依赖。依次运行 build.py、release.py、listen.py（项目 Python），运行 probe.py（隔离 CPU 环境，仅无缓存时推理），再运行测试及封存。build.py 将已注册本地 MCP 的同版 server.mjs 复制到独立输出，仅通过本机 stdio 生成工程。不要把初版 charts 当最终项目。试听页中的谱面路径取生成机绝对路径，目录链接为相对路径，移动后外部路径需重新生成。

浏览器回归使用本机已装 Playwright 与 Edge，命令为 node browser.cjs，要求 NODE_PATH 能解析 playwright，结果写至 outputs/D10 的两张截图。测试采用全新临时浏览器、静音和离线模式，不操作用户已有窗口。桌面编辑器检测独立于 MCP 初筛，手动打开最终工程检查。

[报告](../D10.md) · [规则](protocol.md)。缓存及任何带音频的页面只放仓库外。
