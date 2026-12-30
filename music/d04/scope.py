import os,sys,csv,json,time,hashlib
from pathlib import Path
H=Path(__file__).resolve().parent
M=H.parent
R=M.parents[1]
D=R/'outputs/D03'
O=R/'outputs/D04'
W=R/'work/D04'
DET=R/'work/dettato-01'
F=R/'work/frames'
S=R/'work/features'
def check(b,msg):
    if not b:raise ValueError(msg)
def read(p):return json.loads(p.read_bytes())
def rows(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rel(p):return p.relative_to(R).as_posix()
def lock(files):return {rel(f):sha(f) for f in files}
def verify(l):
    for n,v in l.items():check(sha(R/n)==v,'lock '+n)
def write(p,v):
    if p.exists():check(read(p)==v,'changed '+str(p));return
    tmp=p.with_suffix('.pending')
    tmp.write_text(json.dumps(v,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf-8')
    tmp.rename(p)
def table(p,data):
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for r in data for k in r)))
        w.writeheader();w.writerows(data)
def freeze():
    seal=read(D/'seal.json')
    paths=[D/n for n in ('split.csv','freeze.json','jobs.json','history/historical.json')]
    verify({rel(f):seal[rel(f)] for f in paths})
    verify(read(D/'freeze.json'))
    hist=read(D/'history/historical.json')
    check(hist['exact']==hist['th_exact']==38,'M3')
    folds=read(M/'cohort.json')
    exclude={s[2:] for s in read(M.parent/'protocols/v7-split.json')['sealed']}
    eligible={r['id']:r['group'] for r in rows(D/'split.csv') if r['partition']=='train' and r['format']=='DX'
              and r['policy']=='history_only' and r['id'][2:] not in exclude}
    check(len(eligible)==len(set(eligible.values()))==28 and set(eligible)<=set(sum(folds,[])),'eligibility')
    info={x['id']:x for x in read(D/'jobs.json')['active'] if x['id'] in eligible}
    books=rows(F/'frames.csv')
    files=paths+[D/'seal.json',H/'protocol.md',Path(__file__),M/'cohort.json',M/'groups.py',
        M.parent/'protocols/v7-split.json',F/'frames.csv',S/'sources.json',R/'outputs/Dettato-01-cpu/lock.json']
    ids=[]
    for k,fold in enumerate(folds):
        sub=sorted(set(fold)&eligible.keys())
        check(len(sub)>=2,'fold')
        for s in sub[:2]:
            x=info[s];p=R/x['path']/'track.mp3'
            check(x['group']==eligible[s] and read(S/'sources.json')[x['track_sha']]==s and sha(p)==x['track_sha'],'audio')
            ls=[r for r in books if r['input']=='augmented' and r['id']==s]
            check(ls and all(int(r['fold'])==k for r in ls),'M3 fold')
            a=int(float(x['seconds'])/2)-6
            check(a>=4 and a+16<=float(x['seconds']),'length')
            ids.append(dict(id=s,group=x['group'],fold=k,start=a,path=rel(p),sha=x['track_sha'],
                slots={r['slot']:float(r['threshold']) for r in ls}))
            files.extend([S/f'{s}-stems.npy',*[F/f"augmented-{s}-{r['slot']}.npy" for r in ls]])
    check(len({x['sha'] for x in ids})==10,'duplicate')
    check(__debug__,'assertions')
    sys.path.insert(0,str(M/'dettato'))
    import worker
    det=worker.verify()
    check(det==read(R/'outputs/Dettato-01-cpu/lock.json'),'Dettato version')
    write(O/'plan.json',dict(items=ids,hashes={**lock(files),**det}))
    print([(x['id'],x['start'],list(x['slots'])) for x in ids])
def plan():
    p=read(O/'plan.json')
    verify(p['hashes'])
    return p['items']
if __name__=='__main__':freeze()
