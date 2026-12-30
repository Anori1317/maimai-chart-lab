from pathlib import Path
import csv, json
import numpy as np
src=Path('work')
out=Path('outputs')
cases=json.loads((src/'features/cases.json').read_bytes())
names={r['id']:r['folder'][7:] for r in cases}
def read(p):
    with (src/p).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
def write(p,header,lines):
    with (out/p).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(header)
        w.writerows(lines)
def pct(x):return f'{100*float(x):.2f}%'
def label(x):return {'1.0':'保留','0.5':'平','0.0':'省略'}[x]
a,b,c=[read(d+'/pairs.csv') for d in ['full','phrase','stack']]
ids=['id','slot','kept_s','omitted_s']
rows=[]
assert len(a)==len(b)==len(c)==1819
for x,y,z in zip(a,b,c):
    assert all(x[k]==y[k]==z[k] for k in ids) and x['all']==y['base']==z['base']
    rows.append([names[x['id']],x['id'],x['slot'],x['kept_s'],x['omitted_s'],
       *(label(x[k]) for k in ['base','muq','stems','dsh','phase','all']),
       *(label(y[k]) for k in ['ctx_only','editing','estimated']),
       *(label(z[k]) for k in ['confidence','rhythm','both'])])
write('逐对选音.csv',['曲目','曲号','难度槽','原谱保留秒','原谱省略秒','旧邻拍选哪处','加MuQ','加分轨','加DSH','加格位','全部输入','仅原谱上下文','原谱上下文加音频','直接换预测上下文','交叉拟合加峰值分差','交叉拟合加预测节奏','交叉拟合两者'],rows)
f=read('frames/frames.csv')+read('space.csv')
def score(k,s):
    h,n,t,fp,tp=np.sum([[int(x[p]) for p in ['hits','predicted','total','sparse_fp','sparse_hits']] for x in f if x['input']==k and (not s or s==x['id'])],axis=0)
    return [pct(2*h/(n+t)),fp,tp]
rows=[]
for s in sorted(names):
 def agg(d,k):return pct(np.mean([float(x[k]) for x in d if x['id']==s]))
 rows.append([names[s],s,sum(r['id']==s for r in a),*(agg(a,k) for k in ['base','muq','stems','dsh','all']),agg(b,'ctx_only'),agg(c,'both'),*(v for k in ['legacy','augmented','rerank'] for v in score(k,s))])
write('按曲对照.csv',['曲目','曲号','题数','旧邻拍','加MuQ','加分轨','加DSH','全部输入','已知前后谱面仅看间隔','交叉拟合两者','旧逐点F1','旧稀疏误加','旧稀疏命中','新逐点F1','新稀疏误加','新稀疏命中','重排F1','重排稀疏误加','重排稀疏命中'],rows)
print(len(rows),sum(int(r[2]) for r in rows),score('augmented',None))
