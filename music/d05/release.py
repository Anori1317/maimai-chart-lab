"""Produce a compact paired comparison, then seal the D05 analysis."""
from experiment import *
from xml.etree import ElementTree as ET

def figure():
    x=rows(O/'tables/paired.csv')
    out=['<svg xmlns="http://www.w3.org/2000/svg" width="1150" height="720" viewBox="0 0 1150 720">',
         '<rect width="1150" height="720" fill="#f7f7f3"/><g font-family="Microsoft YaHei, sans-serif">']
    def text(a,b,s,size=16,c='#23373a',weight=400,anchor='start'):
        out.append(f'<text x="{a}" y="{b}" text-anchor="{anchor}" font-size="{size}" fill="{c}" font-weight="{weight}">{s}</text>')
    def line(a,b,d,e,c,w):
        out.append(f'<path d="M{a},{b} L{d},{e}" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>')
    text(42,55,'D05　难度条件对选音和整串的影响',30,weight=700)
    text(44,92,'固定验证 · 曲组配对差及 95% 区间 · 单位为百分点 · 右侧表示提高',17)
    for i,(title,metric) in enumerate([('单点 F1','f1'),('整串含停顿通过率','pass_rate')]):
        start=295+i*438
        text(start,143,title,19,weight=700)
        def pos(t):return start+(t+5)*23
        for n in [-4,-2,0,2,4,6,8]:
            line(pos(n),165,pos(n),592,'#889b9e' if not n else '#d9e1de',1.6 if not n else 1)
            text(pos(n),618,f'{n}',14,anchor='middle')
        labels=[('全部','B-A','all'),('红谱','B-A','4'),('紫谱','B-A','5'),('白谱（仅 4 组）','B-A','6'),
                ('沿用原门槛','F-A','all'),('按原预测数量取点','K-A','all'),('按新预测数量换排序','B-R','all')]
        for j,(label,contrast,slot) in enumerate(labels):
            r=next(q for q in x if q['part']=='valid' and q['metric']==metric and q['contrast']==contrast and q['slot']==slot)
            lo,avg,hi=[float(r[k])*100 for k in ('lo','delta','hi')]
            y=190+j*60+(18 if j>3 else 0)
            if not i:text(46,y+6,label,17,weight=700 if not j else 400)
            c='#096d66' if lo>0 else '#a24e34' if hi<0 else '#50678b'
            line(pos(lo),y,pos(hi),y,c,3)
            out.append(f'<circle cx="{pos(avg)}" cy="{y}" r="6" fill="{c}"/>')
            text(start+378,y+6,f'{avg:+.2f}',17,c,700,'end')
    line(42,400,1110,400,'#aebfba',1)
    text(44,661,'前四行比较重校准结果与原基线。后三行分别固定门槛、原数量或新数量，检查预测密度的影响。')
    text(44,690,'蓝色区间跨零。验证共 61 组，红谱有参考串的为 49 组。白谱只作个案观察。',15)
    out.append('</g></svg>')
    s='\n'.join(out)
    guard(len(ET.fromstring(s).findall('.//{http://www.w3.org/2000/svg}circle'))==14,'svg')
    target=O/'paired.svg'
    if target.exists():guard(target.read_text('utf8')==s,'svg drift')
    else:target.write_text(s,encoding='utf8')
if __name__=='__main__':
    verify(read(O/'prediction-lock.json'));verify(read(O/'scored.json'))
    figure()
    files=[*H.glob('*.py'),H/'protocol.md',H/'README.md',*list((O/'tables').glob('*.csv')),
           *[x for x in O.glob('*.json') if x.name!='seal.json'],O/'paired.svg']
    dump(O/'seal.json',hashes(files))
    verify(read(O/'seal.json'))
    print('verified',len(files))
