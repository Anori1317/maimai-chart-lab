# 音乐理解实验 · 从相近起音到主动留空

研究问题来自 [MMFC 第五章](https://mmfc.top/collection/maimai-charting/chart-understanding)。先区分音乐里值得保留的线索与适合表现它的动作。此处用当前谱面作为一种写法，比较音频能否预测这种取舍。没有生成键位、星轨或手序。

## M1　给定两处相近起音

[固定协议](PROTOCOL.md) · 34 首，38 张 MASTER / Re:MASTER，1,819 对，五折按曲隔离。相比历史记录，候选时间、谱面难度、通量基线和邻拍判断逐对一致。曲均列让每首歌权重相同，区间为曲均差的按曲配对自助抽样 2.5% 和 97.5% 分位数。单位为百分点。

| 输入 | 选对 | 按对 | 曲均 | 相对邻拍的曲均差及区间 |
|---|---:|---:|---:|---:|
| 只选通量更强处 | 1042 | 57.28% | 56.80% | −2.36 [−5.28, 0.41] |
| 原邻拍 | 1082 | 59.48% | 59.15% | 参照 |
| 加 MuQ（主对照） | 1161 | 63.83% | 63.47% | +4.32 [1.27, 7.44] |
| 加格位相位 | 1110 | 61.02% | 61.21% | +2.06 [−0.36, 4.45] |
| 加 Demucs | 1133 | 62.29% | 62.76% | +3.61 [1.65, 5.63] |
| 加 DSH 起音 | 1099 | 60.42% | 60.39% | +1.24 [−0.38, 2.78] |
| 加格位、分轨和 DSH | 1134 | 62.34% | 62.28% | +3.13 [0.88, 5.29] |
| 全部 | 1200 | 65.97% | 65.45% | +6.30 [2.54, 10.03] |

MuQ 组纠正 285 对，同时改错 206 对，19 曲上升、9 曲下降、6 曲持平。以已有格位、分轨和 DSH 为参照，再加 MuQ 的曲均差为 +3.17 [0.34, 6.03]。合并模型相对旧邻拍净增 118 对，仍选错 619 对。次对照没有校正多重比较，固定一个随机种子，区间没有覆盖重训、分折和预训练来源的不确定性。

- 《Latent Kingdom》旧邻拍 34/67，加 MuQ 后 50/67，全特征 49/67。64.478 与 65.970 秒这题，旧模型选后者，MuQ 与分轨两组均改选前者，符合原谱。
- 《Divide et impera》30/39 → 24/39 → 23/39。《雷切》84/132 → 72/132 → 77/132。不能据平均提升替所有歌曲决定哪一层声音该跟。
- 《Alea jacta est!》98.241 / 100.278 秒与《雷切》85.000 / 86.818 秒各有一对紫白互换答案。音频和格位完全相同，缺少难度与动作条件时，两版无法同时选对。
- 《sølips》64.070 / 64.372 秒所有 M1 输入都选后者。谱面取前者。64.221、64.447、64.673 秒的三次双押构成另一个层次的重复，单点音频比较没有解释这一取舍。

## M2　全曲固定网格实验（探索）

不给保留点、省略点、长物件范围或目标密度，按音频、已给 wholebpm 和时间相位独立预测每个十六分格。距非空时刻 25 ms 内为正。五折轮换，三折训练，一折选全局 F1 阈值，一折测试。网格间隔大于 50 ms，每格至多匹配一次。稀疏窗为完整八拍且原谱每秒不超过两次，统计在预测完成后进行。

| 输入 | 匹配 / 候选 | 对全部 31,327 时刻的 F1 | 稀疏窗命中 / 可达 | 稀疏窗误加 |
|---|---:|---:|---:|---:|
| 邻拍与格位 | 21567 / 32020 | 68.09% | 465 / 583 | 1602 |
| 再加 MuQ、分轨、DSH | 21797 / 31983 | 68.86% | 483 / 583 | 1602 |

固定网格最多命中 26,824 处，遗漏 4,503 处。新输入没有减少稀疏窗误加。M1 的改进不能等同于全谱逐点提升。此网格与早期 10 ms 逐帧模型的候选生成方式不同。

## 主题检索对照

在《sølips》给定 6.030 秒起点，搜索全曲同长、互不重叠的连续片段。用曲内标准化特征，逐窗中心化后算余弦相似度。旧频带对 8 / 16 / 24 拍的首选为 143.593 / 39.196 / 87.437 秒。MuQ 三层分数等权时为 10.854 / 10.854 / 87.437 秒。已知再现点 87.437 秒名次由 13 / 2 / 1 变成 4 / 2 / 1。短查询仍会把同段内的重复排在主题再现之前。仅为已知案例，详见[动作对照](../RESEARCH.md)。

## 复现

在仓库根目录运行。实测 Windows、Node 24、Python 3.12、FFmpeg 9.0.2、PyTorch 2.11 CUDA 12.8。使用独立环境，参照 [requirements.txt](requirements.txt) 安装，选择与硬件匹配的 PyTorch。实测复用了已有 PyTorch 环境，未在空环境全新安装全部依赖。资料均由用户本地提供。只读取 [固定清单](cohort.json) 的曲号，使用 [V7 封存表](../protocols/v7-split.json) 复查，不要将整个音乐库纳入训练。

- 准备每曲一个以六位曲号和空格开头的子目录，包含 maidata.txt 和 track.mp3。每次换数据或提取设置都使用新目录，已存在的分曲特征会跳过。不同解码版本可能改变配对，脚本会检查历史配对指纹。
- [MuQ 权重](https://huggingface.co/OpenMuQ/MuQ-large-msd-iter/tree/0562a57814f6f8bbd9fdea0a25921a2fce1a841a) 只用 config.json、model.safetensors。24 kHz 单声道，12 秒一段，保留中间 8 秒，第 3、6、12 层每 40 ms 一个向量，保存为 float16。计算相邻帧、同拍及远邻的相似度与模长变化。预训练权重采用 CC BY-NC 4.0，仓库 MIT 许可不覆盖第三方权重。
- [Demucs](https://github.com/facebookresearch/demucs) 使用[官方 HTDemucs 单模型](https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th)，不做随机移位，保留四轨起音与包络。两个模型都先核验 SHA-256，再加载。仅抽取特征，无微调。
- DSH 在实测中通过本机 dsh-sheet-music 的 sheet_engine 模块运行。将可信的 engine 目录加入 PYTHONPATH 即可。未安装时使用 librosa 同参数的谐波分离与混音、谐波、残差起音测量。这里没有模型对话或独立听辨回传。

~~~powershell
$charts = '你的工程根目录'
$c = 'work/m1'
node music/collect.mjs $charts $c
python music/extract.py $charts $c base
python music/extract.py $charts $c muq --weights models/muq
python music/evaluate.py $c work/primary --variants base muq phase
python music/theme.py $c
python music/extract.py $charts $c stems --weights models/955717e8-8726e21a.th
python music/extract.py $charts $c dsh
python music/evaluate.py $c work/full
python music/grid_study.py $c work/grid
python -m unittest discover -s music
~~~

scores.json 保存曲均差和区间，songs.csv 保存按曲结果，pairs.csv 一行一题，1 表示与原谱一致。grid.csv 按谱记录阈值、匹配数、可达上限和稀疏区间结果。所有逐条输出留在本机。
