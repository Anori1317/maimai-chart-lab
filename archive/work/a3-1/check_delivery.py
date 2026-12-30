from pathlib import Path
import json, hashlib, csv, io, wave, base64, re, sys
from collections import Counter
import numpy as np

out = Path("outputs/A3-1-短串补音")
w = Path('work/a3-1')
def read(path):
    with path.open(encoding="utf-8-sig") as f:return list(csv.DictReader(f))
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
meta = json.loads((w/'manifest.json').read_bytes())
for p,sha in meta["code"].items():
    assert digest(Path("maimai-chart-lab/music")/p)==sha
for p,sha in meta["inputs"].items():
    assert digest(Path("work")/p)==sha
groups=read(out/'groups.csv')
opts=read(out/'options.csv')
prior=read(Path('work/a1-final/runs.csv'))
assert len(opts)==8882 and len(groups)==len(prior)==2422
idx={(r['id'],r['slot'],round(float(r['start']),6)):r for r in groups}
assert len(idx)==2422
n=Counter()
for z in prior:
    r=idx[z['id'],z['slot'],float(z['start_s'])]
    assert (z['state']=='passed')==bool(int(r['old'])) and z['gap_extra']==r['old_gap']
    assert r['old']==r['model'] and r['oracle']==r['reachable']
    m=sum(int(z[k]) for k in ('miss_first','miss_mid','miss_last'))
    if z['band']=='other' and m and int(z['weak'])==m and z['inner_unmatched']=='0' and z['gap_extra']=='0':
        n[r['diagnosis']]+=1
assert n=={'not_proposed':506,'ranking_or_cut':145,'assignment_or_conflict':2}
print('A1 reconciliation:',n)
songs=read(out/'songs.csv')
tot=read(out/'total.csv')
assert len(songs)==306 and len(tot)==9
for r in tot:
    selected=[x for x in songs if x['method']==r['method'] and x['band']==r['band']]
    assert len(set(x['id'] for x in selected))==len(selected)==34
    for k in ['groups','passed','fixed','broken','kept','net','gap_fp','gap_added','dirty_new','ref','hits','pred','added','added_fp','sparse_hits','sparse_fp']:
        if r[k]:assert sum(int(x[k]) for x in selected)==int(r[k])
    rates=[float(x['rate']) for x in selected if x['rate']]
    assert abs(sum(rates)/len(rates)-float(r['macro']))<1e-10
    assert int(r['songs'])==len(rates)
assert all(r['model']=='0' for r in opts)
assert sum(int(r['oracle']) for r in opts)==148
assert sum(float(r['score'])>.5 for r in opts if r['oracle']=='1')==1
print('rows:',len(groups),len(opts),len(songs),len(tot))
waves=re.findall('base64,([a-zA-Z0-9+/=]+)',(out/'补音对照.html').read_text('utf8'))
assert len(waves)==9
data=[]
for s in waves:
    with wave.open(io.BytesIO(base64.b64decode(s)),'rb') as f:
        assert (f.getnframes(),f.getframerate(),f.getnchannels())==(144000,24000,1)
        data.append(np.frombuffer(f.readframes(144000),dtype='<i2'))
for i,sec in enumerate([2.99,3.01,3.05]):
    a,b,c=data[i*3:i*3+3]
    diff=np.flatnonzero(b!=c)
    assert 400<len(diff)<=624 and round(sec*24000)<=diff.min()<=diff.max()<round(sec*24000)+624
    assert (a!=b).any() and (a!=c).any()
print('audio: 9 decoded; 3 differences verified')
def export():
    file=out/'逐曲三版对照.csv'
    cols='song id fold band method groups passed fixed broken net kept rate gap_fp gap_added dirty_new broken_by_gap ref pred hits added added_fp fp_delta sparse_hits sparse_fp precision recall f1'.split()
    with file.open('x',encoding='utf-8-sig',newline='') as f:
        wr=csv.writer(f)
        wr.writerow('曲名 曲号 折号 首间隔 方案 总组数 通过 修复 破坏 净增 保留 通过率 组后误加 新增组后误加 新受损停顿 因停顿损失的通过组 参考点 预测点 命中 补点 新补点中误加 总误加变化 稀疏命中 稀疏误加 精确率 召回率 F1'.split())
        for x in sorted(songs,key=lambda x:(x['id'],x['band'],['M3','oracle','A3-1'].index(x['method']))):
            x['band']={'all':'全量','lt40':'不足40ms','ge40':'至少40ms'}[x['band']]
            x['method']={'M3':'M3 原版','oracle':'候选上限','A3-1':'A3-1 实际'}[x['method']]
            for k in ['rate','precision','recall','f1']:
                if x[k]:x[k]=f"{float(x[k]):.4%}"
            if not x['rate']:x['rate']='未定义'
            wr.writerow([x[k] for k in cols])
if not (out/'逐曲三版对照.csv').exists():export()
assert len(read(out/'逐曲三版对照.csv'))==306
