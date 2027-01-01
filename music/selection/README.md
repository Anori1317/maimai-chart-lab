# 整组采音与分轨对照

[结果与取舍](../D34.md) · [音乐索引](../README.md) · [分格导出](readable.py)

这是供自有数据复跑的精简实现。需要 Python 3.12、NumPy、PyTorch 和 Numba。本地实验采用 NumPy 2.4.6、PyTorch 2.11.0 和 Numba 0.68.1。可先在仓库根目录运行合成数据测试，无需下载歌曲或模型。测试覆盖定点数搜索与穷举对照、两种网络的训练和推理、组后留白、跨集重复输入拒绝以及变速排版。

~~~powershell
python -B -m unittest discover -s music/selection
python -B music/selection/experiment.py local/selection
python -B music/selection/experiment.py local/selection --stems
~~~

第二条命令比较逐点 B 和五格联合 J，第三条比较混音和分轨输入。分别在 train 与 check 子目录放置一曲一份的 NumPy .npz 文件，禁止对象数组。每个录音组只取一个谱，混音与分轨必须同步。程序拒绝重复组或相同混音，不会自动识别改速或重编码的同源录音。

|字段|形状与单位|
|---|---|
|group|非空字符串标量，同曲和同一音源使用相同组号|
|wave|一维单声道浮点波形，16 kHz，至少一秒|
|level|难度定数标量|
|clock|两列，段起点毫秒、正 BPM。第一段从零开始，每段从整拍重新计时|
|times|一维参考落点，秒，同刻合并|
|stems|仅分轨实验需要，三行依次为鼓、其他伴奏、人声，列数与混音相同|

[特征](features.py)复用仓库的 16 维混音特征，补充频带、谐波与瞬态变化、候选拍位和难度。每拍 12 个时刻。分轨模式多 36 维，混音对照将它们置零。[训练与评分](experiment.py)从头拟合，标准输出仅含汇总。五格分类用 32 类表示打或空的组合。[解码](models.py)按连续节拍段保留逐点版本的总量及非十六分点，用动态规划选择十六分。

原研究先用音频估计局部速度，再从本机缓存读取特征。此版本接收调用者提供的拍钟和分轨，不包含原库、自动变速前端、拆轨权重或逐曲预测。代码可复跑方法，不能仅凭仓库复现原库的具体分数。D34 本地使用已有的 [Demucs](https://github.com/facebookresearch/demucs) 分轨，参数为 shifts 0、overlap 0.25。分轨的其他伴奏通道可能含多种乐器。

## 导出可读的单 TAP 槽

单独使用 readable.py 只需 Python 标准库。输入是毫秒与单个键号，速度表为每段起点毫秒和 BPM。下例保留原拍位。默认 hand 模式允许最多 12 毫秒移动，需要精确保时时显式选 exact。不能表示的时刻会抛出异常。支持变速，不支持复杂配置和同时押。

~~~python
from readable import export_slot

events = [(0, "1"), (500, "2"), (750, "3")]
body, audit = export_slot(events, [(0, 120)], mode="exact")
assert audit["moved"] == 0
~~~
