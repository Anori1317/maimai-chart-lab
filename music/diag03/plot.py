from base import *
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
def plot():
    p=OUT/'tables/by_seed.csv'
    rr=[r for r in rows(p) if r['leaves']=='15' and r['slot']=='all']
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="846" viewBox="0 0 1200 846">',
         '<rect width="1200" height="846" fill="#f6f7f5"/>',
         '<g font-family="Microsoft YaHei, sans-serif" fill="#1d3539">']
    def label(x,y,t,size=15,color='#25434a',anchor='start',weight=400):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color}" font-weight="{weight}">{escape(t)}</text>')
    def line(x1,y1,x2,y2,c='#dde6e3',width=1):
        svg.append(f'<path d="M{x1},{y1} L{x2},{y2}" stroke="{c}" stroke-width="{width}"/>')
    label(48,49,'D03  /  训练规模与跨曲表现',30,weight=700)
    label(48,83,'112 列混音特征 · 15 叶 · 三个种子 · 先组内平均，再按曲等权')
    colors=[('train','训练内','#99551c'),('oof','按曲折外','#6e55a5'),('valid','固定验证','#007769')]
    for i,(_,title,c) in enumerate(colors):
        x=730+i*140
        line(x,57,x+28,57,c,4);label(x+36,62,title,16,c)
    for i,(metric,title) in enumerate([('point_ap','单点候选 AP'),('f1','单点 F1'),('run_ap','连续候选窗 AP'),('pass_rate','整串含停顿通过率')]):
        x=38+(i%2)*570;y=111+(i//2)*324
        svg.append(f'<rect x="{x}" y="{y}" width="552" height="306" rx="12" fill="white"/>')
        label(x+22,y+35,title,20,weight=700)
        values=[float(r[metric])*100 for r in rr]
        lo=max(0,np.floor(min(values)-.5))
        hi=np.ceil(max(values)+.5)
        def yy(v):return y+244-(v-lo)*181/(hi-lo)
        for num in np.linspace(lo,hi,5):
            line(x+83,yy(num),x+516,yy(num))
            label(x+72,yy(num)+5,f'{num:.2f}%',13,anchor='end')
        for part,_,color in colors:
            prev=None
            for j,size in enumerate([71,143,214,285]):
                xx=x+95+134*j
                a=[float(r[metric])*100 for r in rr if r['part']==part and int(r['size'])==size]
                assert len(a)==3
                mid=yy(np.mean(a))
                line(xx,yy(min(a)),xx,yy(max(a)),color,1.5)
                if prev:line(*prev,xx,mid,color,2.6)
                svg.append(f'<circle cx="{xx}" cy="{mid}" r="4.5" fill="{color}"><title>{part} {size} · {np.mean(a):.3f}%</title></circle>')
                prev=(xx,mid)
                if part=='valid':label(xx,y+276,f'{size} 组',14,anchor='middle')
    label(44,790,'各图纵轴范围不同。圆点为三种子均值，竖线为种子最小至最大值。固定验证为同一批 61 组，独立测试未评分。')
    label(44,818,'AP 只统计有正例的曲组。连续候选窗要求峰序列连续，不能覆盖所有参考短串。详见分母表及配对区间。')
    svg.append('</g></svg>')
    out='\n'.join(svg)
    ET.fromstring(out)
    with (OUT/'curve.svg').open('x',encoding='utf8') as f:f.write(out)
if __name__=='__main__':plot()
