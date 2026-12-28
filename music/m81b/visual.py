"""Render a standalone summary figure and a local, interactive case viewer."""
import sys
from pathlib import Path
import json
from supplement import rows,read
import numpy as np


def overview(d):
    scores={(a["model"],a["task"]):a for a in rows(d,"scores") if a["ms"]=="25"}
    inc={a["task"]:a for a in rows(d,"incremental") if a["base"]=="B1" and a["model"]=="topK"}
    diag={(a["model"],a["metric"]):a for a in rows(d,"diagnostics")}
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1220" height="830" viewBox="0 0 1220 830">',
         '<rect width="1220" height="830" fill="#f4f6f9"/>',
         '<style>text{font-family:"Segoe UI","Microsoft YaHei",sans-serif} .n{font-variant-numeric:tabular-nums}</style>']
    def text(x,y,t,s=16,c="#142d45",weight=400,align="start"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{s}" fill="{c}" font-weight="{weight}" text-anchor="{align}">{t}</text>')
    def box(x,y,w,h,c,r=7):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}" rx="{r}"/>')
    blue,green,orange="#205e9e","#008175","#b25822"
    text(36,50,"M8-1B   /   原始峰能补回多少起音？",29,weight=700)
    text(38,82,"24 份受控序列   ·   624 秒   ·   2,328 个非鼓音符   ·   一对一匹配 ±25 ms   ·   不含真实歌曲和官谱收益",17)
    box(30,108,1160,333,"white",14)
    text(55,146,"同一个检测结果，按时间或按音高联合评价",21,weight=700)
    for i,(m,c) in enumerate([("起音 F1",blue),("音高 + 起音 F1",green)]):
        box(792+i*153,130,18,14,c,3)
        text(818+i*153,143,m,14)
    for i,(key,label) in enumerate([("R0F","四轨通量"),("R1","DSH 默认"),("B0","原始峰 ≥ 0.5"),
                  ("B1","默认解码"),("B2","取消时长下限"),("Y0","YourMT3+"),("S1","分轨默认"),("K","原始峰等预算 *")]):
        x=58+i*143
        for j,(task,c) in enumerate([("time",blue),("joint",green)]):
            v=inc[task] if key=="K" else scores.get((key,task))
            h=float(v["f1"])*192 if v else 0
            xx=x+11+j*51
            box(xx,362-h,41,h,c,4)
            text(xx+20,353-h,f'{h/1.92:.1f}' if v else "—",15,c,600,"middle")
        text(x+56,390,key,17,weight=700,align="middle")
        text(x+56,414,label,14,align="middle")
    box(30,459,545,304,"white",14)
    text(54,494,"B0 原始峰 PR 曲线",20,weight=700)
    for i in range(5):
        y=715-45*i
        box(94,y,431,1,"#dce3ea",0)
        text(82,y+4,str(i*25),13,align="end")
        text(94+i*107.75,737,str(i*25),13,align="middle")
    text(53,521,"精确率 %",13)
    text(542,754,"召回率 %",13,align="end")
    for task,c in [("time",blue),("joint",green)]:
        # Keep endpoints of each recall step. Exact PR data remain in the CSV.
        pts=[]
        for a in rows(d,f"pr_{task}_25"):
            point=(float(a["recall"]),float(a["precision"]))
            if len(pts)>1 and pts[-1][0]==pts[-2][0]==point[0]:
                pts[-1]=point
            else:
                pts.append(point)
        coords=" ".join(f"{94+r*431:.2f},{715-p*180:.2f}" for r,p in pts)
        svg.append(f'<polyline stroke="{c}" fill="none" stroke-width="2.1" points="{coords}"/>')
    for i,a in enumerate(rows(d,"ap")):
        if a["ms"]=="25":
            joint=a["task"]=="joint"
            text(134,667 if joint else 638,("音高联合" if joint else "纯时间")+f'  AP {float(a["ap"]):.3f}',16,green if joint else blue,600)
    box(595,459,595,304,"white",14)
    text(620,494,"同音连续重奏   /   相邻两击均命中",20,weight=700)
    for j,k in enumerate(["B0","B1","B2","Y0","S1"]):
        text(805+j*76,536,k,16,weight=600,align="middle")
    for i,(k,desc) in enumerate([("lt40","＜40"),("40-80","40–＜80"),("80-125","80–＜125"),("ge125","≥125")]):
        for j,m in enumerate(["B0","B1","B2","Y0","S1"]):
            a=diag[m,"retrigger/"+k]
            v=float(a["value"])
            x=770+j*76
            y=550+45*i
            if j==0:
                text(620,y+23,desc+" ms",14)
                text(758,y+23,"n="+a["den"],13,align="end")
            box(x,y,70,39,f"rgb({int(239-232*v)},{int(245-124*v)},{int(249-139*v)})")
            text(x+35,y+25,f"{v*100:.1f}%",15,"white" if v>.62 else "#142d45",600,"middle")
    text(622,746,"重奏按同一声部的实际相邻起音间距分层。",14,orange)
    text(36,801,"* K 为评分后的等预算诊断。每份取与 B1 数量相同的高分峰，未按答案找峰。R0F 仅为通量基线，无音高。",16)
    (d/"overview.svg").write_text("\n".join(svg+["</svg>"]),encoding="utf8")


def viewer(out,d):
    import html
    data={}
    for key,item in read(out/"truth.json").items():
        methods=read(d/"blind"/(key+".json"))
        data[key]=dict(bpm=item["bpm"],tone=item["lead"],noise=item["noise"],
          tracks={"参考":[[a["t"],a["p"],a["end"],a["voice"]] for a in item["events"]],
                  **{n:methods[n] for n in ["B0","B1","B2","Y0","S1","R1U"]}})
    template=(Path(__file__).parent/"viewer.html").read_text(encoding="utf8")
    (d/"index.html").write_text(template.replace("/*DATA*/",json.dumps(data)),encoding="utf8")


if __name__=="__main__":
    out=Path(sys.argv[1])
    dst=out/"score-cpu"
    overview(dst)
    viewer(out,dst)
