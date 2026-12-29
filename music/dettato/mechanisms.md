# Dettato 2.0.1 源码核查与小样复现

本轮依据 [GitHub 固定提交](https://github.com/kobimusic/dettato/tree/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a)、[项目依赖](https://github.com/kobimusic/dettato/blob/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a/pyproject.toml) 和四份固定版模型卡。[配置与权重摘要](sources.json)记录模型修订、大小和 SHA-256，tested 指本次实际加载的权重。只下载有音高转录与纠错两份 safetensors，共 80,959,340 字节。分组、鼓只读模型卡、配置及代码。上游 [LICENSE](https://github.com/kobimusic/dettato/blob/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a/LICENSE)、NOTICE、四份卡均标 Apache-2.0，输入音乐和训练数据的权利需单独看。官方发布推理代码与测试，未见完整训练流程。

## 代码核实

- [转录器](https://huggingface.co/kobimusic/dettato/tree/a0d1e354d282c4ed458b83b287065587979b053e)与 [decode.py L9–82](https://github.com/kobimusic/dettato/blob/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a/src/dettato/transcriber/decode.py#L9)。16 kHz 单声道，前端步长 10 ms，网络输出每 20 ms 一帧，8 秒窗口默认每 2 秒滑动加权。88 个键，每键两槽各有起音、活动和结束图。槽是同键重叠容量，不能当主副旋律。逐槽起音门槛 0.25 / 0.30，平台取首帧，同槽同键相距 ≤3 帧压制弱峰。帧中心至少隔 80 ms，插值可各移半帧，不能把 80 ms 当精确音符间距硬界。200 BPM 三十二分间距 37.5 ms，极易被压掉。
- [core.py L200](https://github.com/kobimusic/dettato/blob/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a/src/dettato/transcriber/core.py#L200) 的 conf 取起音帧激活。尾点由起音两帧后起的结束峰 ≥0.30、连续两帧活动低于 0.40 或下一同键起音中最早者决定，基础音符至少 20 ms。尾点可能来自截断，不能一律解释为主动停顿或滑动结束。
- [纠错卡](https://huggingface.co/kobimusic/dettato-evidence/blob/5633f28ee330a48bc31bdd3f9f98bb1a71206141/README.md)与 [repair.py L113–177](https://github.com/kobimusic/dettato/blob/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a/src/dettato/evidence/repair.py#L113)。按音符拼接图统计、起点和区间隐向量等 769 维证据，九层 Transformer。保留 ≥0.4，插入 ≥0.6。源码 evidence/model.py L17–27、261–296 中，起点修正 ±0.5 秒、5 ms 一档，每音两处插入提议，时间相对 −1 至 +3 秒、10 ms 一档，音高 ±24 半音。默认以 50 ms 容差聚合时间概率。保留音优先，同音高近 30 ms 插入去重，修复后最短 10 ms。8 秒非重叠窗，空窗不会凭空补点，超过 4096 个输入音时跳过，修正越窗有丢音风险。keep 与 insert 分值含义不同，均未校准为谱师选音概率。
- [分组卡](https://huggingface.co/kobimusic/dettato-grouper/blob/5a94cea2329f53228d7bcf1fd6a9f8d9778cc75b/README.md)与 [grouper/decode.py L208](https://github.com/kobimusic/dettato/blob/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a/src/dettato/grouper/decode.py#L208)。24 秒窗、半窗步长，小段聚类后用大轨中心细化，可吸收小轨、合并同标签。core.py L322 起同轨同键 ≤30 ms 去重。作者指出合成器名称尤其不稳。轨迹可作局部连续性线索，声部交接和主次地位仍需独立标注。
- [鼓卡](https://huggingface.co/kobimusic/dettato-drums/blob/97801f2328e32e4c87b12586aa81121f62cacacb/README.md)与 [drums/infer.py L27–46、106–144](https://github.com/kobimusic/dettato/blob/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a/src/dettato/drums/infer.py#L27)。完整流程要求源采样率 ≥40 kHz，鼓输入 44.1 kHz，整曲选择架子鼓或管弦打击乐分支。输出 50 Hz，同通道峰最小间隔 3 帧即 60 ms，结束固定加 100 ms。不能用 16 kHz 缓存升采样冒充高频证据，也不能用固定尾长判断留白。
- [完整管线 L88–145](https://github.com/kobimusic/dettato/blob/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a/src/dettato/pipeline.py#L88)同时载入四模块，另有估调重采样及时间回映射，分组前最短 30 ms。力度由分数映射，非演奏真值。本次只测转录和纠错接口，不代表完整成品。

## 作者声明与复现边界

[作者基准](https://github.com/kobimusic/dettato/tree/097b0bd3061ff367e36d4f9a1b9970aa0a62ae1a#dettato)的综合 F1 59.2、起音 67.2、结束 44.8、鼓 47.1 是转录与鼓的组合，起音容差 50 ms，未给出四模块串联总分。纠错卡使用更早的前级权重，报告综合 +0.30、结束 +1.96、活动帧 −1.14。不能外推到 ±25 ms 完整五连或舞萌整串。

作者称 RTX 5060 8 GB 上 4 分钟约 15 秒、6 分钟约 25 秒，峰值低于 4 GB 显存。超过 250 秒时特征缓存转主存约 10 MB/音频秒。这里的本机是 8151 MiB RTX 5060 Laptop，驱动 616.56。两次 CUDA 均成功加载后首段推理触发 3.18 GiB 系统可用内存保护，最低采样约 3.11 / 3.16 GiB，整卡最高仅约 1.33 / 1.35 GiB，均为中止前值。第二次只回收进程自身闲置页。未证实 GPU 完整推理或整曲峰值。

复用 work/m8-1a/env 的 Python 3.12、Torch 2.11.0+cu128、NumPy 2.4.6、SciPy 1.18、SoundFile 0.14、soxr 1.2、pretty_midi 0.2.11、huggingface_hub 0.36、safetensors 0.8。GitHub API 限流且部分克隆取对象失败，改用核对过目录的浅克隆；模型文件用固定修订下载并复核 Git blob 和 LFS 摘要。源码在 work/dettato-01/code，卡与配置在同级目录及 weights。未安装新依赖。使用 DETTATO_WEIGHTS 和离线模式，无付费推理。运行监控复用 M8-1A，约 50 ms 采样，系统保留 3.18 GiB 保护线，整卡 7 GiB，600 秒超时。

用原工作区和空的新输出目录复算，按顺序执行。CPU 模式使用原 NVIDIA 监控，验证脚本会再读缓存，不修改模型。

~~~powershell
. .\项目环境.ps1
$py="$MaiRoot/work/m8-1a/env/Scripts/python.exe"
$d="$MaiRepo/music/dettato"
$o="$MaiRoot/outputs/Dettato-rerun"
& $py -B "$d/worker.py" run $o det-cpu
& $py -B "$d/score.py" $o det-cpu
& $py -B "$d/audit.py" $o det-cpu
~~~
