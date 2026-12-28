"""Read locked A3-1B results. Render diagnostics without fitting or choosing a cut."""
import argparse
import csv
from html import escape
from pathlib import Path

import numpy as np

from a3b import STEMS, check
from audit_onsets import save


def rows(dest, name):
    with (dest / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def risk(work, dest):
    # Candidate counts, not diagnoses of a sound source. No audio annotations.
    traces, totals, cache = [], [], {}
    for group in ("best", "gap"):
        for r in rows(dest, group):
            sid, source = r["id"], r["source"]
            if sid not in cache:
                cache[sid] = np.load(work / f"features/{sid}-stems.npy", mmap_mode="r")
            env = cache[sid][:, STEMS.index(source), 6]
            ticks = np.rint([100*float(r[t]) for t in ("left", "sec", "right")]).astype(int)
            a, b, c = np.median(env[np.clip(ticks[:, None]+[-1, 0, 1], 0, len(env)-1)], axis=1)
            x, y, z = r["dominant"].split("/")
            traces.append(dict(group=group, **r, env_left=a, env_mid=b, env_right=c,
                               rhythm_same=int(x == y == z and x in ("drums", "bass")),
                               decay=int(a > b > c), alternating=int(x == z != y)))
    for group in ("best", "gap", "clean_gap"):
        part = [r for r in traces if r["group"] == group or
                (group == "clean_gap" and int(r["clean_gap"]))]
        totals.append(dict(group=group, n=len(part),
                           median=np.median([float(r["continuity"]) for r in part]),
                           **{k: sum(r[k] for r in part)
                              for k in ("rhythm_same", "decay", "alternating")}))
    save(dest/"risk.csv", traces)
    save(dest/"risk_counts.csv", totals)
    return totals


def curve(dest):
    data = rows(dest, "pr")
    ap = {r["version"]: r for r in rows(dest, "ap") if r["fold"] == "all"}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 410" '
           'font-family="Arial, sans-serif" font-size="14" fill="#29384c">',
           '<title>Candidate precision and recall, mean precision per 1% recall</title>',
           '<rect width="840" height="410" fill="#fafbfc"/>',
           '<text x="60" y="30" font-weight="bold">Precision</text>',
           '<text x="405" y="395">Recall</text>']
    for j in range(11):
        x, y = 60+74*j, 350-30*j
        svg.extend([f'<path d="M{x} 50V350 M60 {y}H800" stroke="#dde2e9"/>',
                    f'<text x="{x}" y="373" text-anchor="middle">{j*10}%</text>',
                    f'<text x="48" y="{y+5}" text-anchor="end">{j*10}%</text>'])
    y0 = 350-300*float(ap["old"]["prevalence"])
    svg.append(f'<path d="M60 {y0:.2f}H800" stroke="#677483" stroke-dasharray="3 4"/>')
    for key, name, color, dash, legend in (("old","A3-1","#1564aa","none",300),
                                            ("new","A3-1B","#ca4e18","4 3",545)):
        r, p = np.array([(float(d["recall"]),float(d["precision"]))
                         for d in data if d["version"] == key]).T
        # Integrate the true step function within each bin, keeping total AP intact.
        check(r[0] == 1 and r[-1] == 0 and np.all(np.diff(r) <= 0), "PR order")
        edges = np.linspace(0, 1, 101)
        heights = [100*np.dot(np.maximum(0, np.minimum(r[:-1], hi)-np.maximum(r[1:], lo)),
                              p[:-1]) for lo, hi in zip(edges, edges[1:])]
        score = float(ap[key]["AP"])
        np.testing.assert_allclose(np.mean(heights), score, atol=1e-12, rtol=0)
        path = "M60 " + "V".join(f"{350-300*h:.2f}H{60+7.4*i:.1f}"
                                  for i,h in enumerate(heights,1))
        svg.extend([f'<path d="M{legend} 25h30 {path}" fill="none" stroke="{color}" '
                    f'stroke-width="2.3" stroke-dasharray="{dash}"/>',
                    f'<text x="{legend+38}" y="30">{name}   AP {score:.6f}</text>'])
    svg.append("</svg>")
    (dest/"A3-1B-PR.svg").write_text("\n".join(svg)+"\n", encoding="utf8")


def table(headers, values):
    def row(tag, cells):
        return "<tr>"+"".join(f"<{tag}>{escape(str(v))}</{tag}>" for v in cells)+"</tr>"
    return ("<table><thead>"+row("th", headers.split())+"</thead><tbody>" +
            "".join(row("td", v) for v in values)+"</tbody></table>")


def render(work, dest):
    totals = risk(work, dest)
    curve(dest)
    data = rows(dest, "songs")
    lookup = {(r["id"], r["method"], r["band"]): r for r in data}
    text = ['''<!doctype html><html lang="zh"><meta charset="utf-8">
<title>A3-1B · 开发集诊断</title><style>
body{max-width:1100px;margin:3em auto;padding:0 2%;font:16px/1.7 system-ui;color:#1b3147}
a{color:#1166a6}h2{margin-top:1.6em}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{padding:6px 9px;text-align:right;border-bottom:1px solid #d7dfe6}
td:first-child,th:first-child{text-align:left}th{position:sticky;top:0;background:#eaf1f5}
img{width:100%;max-width:840px}tr:hover{background:#f2f7fc}</style>
<h1>A3-1B · 声部连续性与排序诊断</h1>
<p>开发集五折均未补音，保留 M3。下表的排序与误判风险仅作锁定策略后的检查。</p>''']
    files = dict(total="总表",songs="逐曲",groups="逐串",validation="验证门槛",
                 options="全部候选",scores="分数分布",changes="排名变化",ap="分折 AP",pr="完整 PR",
                 best="最佳组合补点",gap="组后空隙",support="分轨支持",risk="风险样例",risk_counts="风险计数")
    text.append(" · ".join(f'<a href="{key}.csv">{val}</a>' for key,val in files.items()))
    text.append('''<h2>排序表现</h2><img alt="精确率与召回率" src="A3-1B-PR.svg">
<p>横轴为召回率，纵轴为精确率。每 1% 召回区间按面积取均值。灰线为正例占比。</p>
<h2>误判风险线索</h2><p>按候选计数，三类可重叠。衰减指连续性最高轨的三点能量包络递减。
每个时刻都以百分位最高轨判断主导。以下现象均不能证实真实声部或听感。</p>''')
    text.append(table("范围 数量 连续性中位数 鼓或贝斯连续主导 包络衰减 主导轨交替",
                      [(name,r["n"],round(float(r["median"]),4),r["rhythm_same"],
                        r["decay"],r["alternating"]) for name,r in zip(
                          ("最佳组合","组后空隙","其中原干净"),totals)]))
    records = []
    for (sid, method, band), r in lookup.items():
        if method != "A3-1B" or band != "all":
            continue
        def count(model, key):
            v = lookup[sid,model,key]
            return v["passed"]+"/"+v["groups"] if int(v["groups"]) else "—"
        records.append([r["title"],r["fold"],count("M3",band),count("A3-1",band),
                        count(method,band),count(method,"ge40"),count(method,"lt40"),
                        r["gap_fp"],r["sparse_hits"]+"/"+r["sparse_fp"],f'{float(r["f1"]):.2%}'])
    text.append("<h2>逐曲整串通过数 / 组数</h2><p>按首间隔分层，两列均列 A3-1B。破折号表示无该类组。停顿列为组后已有误加数。</p>")
    text.append(table("曲名 折 M3 A3-1 A3-1B ≥40ms <40ms 停顿 稀疏命中/误加 F1", records))
    text.append("</html>")
    (dest/"index.html").write_text("\n".join(text),encoding="utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("work", type=Path)
    cli.add_argument("dest", type=Path)
    render(**vars(cli.parse_args()))
