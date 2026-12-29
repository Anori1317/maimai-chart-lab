from base import *
import subprocess
PARSER=M/'library500/parse.mjs'
def freeze():
    p=rows(A/'projects.csv')
    aliases={r['base'][1:]:r['group'] for r in rows(REG/'registered/aliases.csv')}
    sealed={s[2:] for s in read(M.parent/'protocols/v7-split.json')['sealed']}
    guard(len(p)==433 and all(r['id'][2:] not in sealed and aliases[r['id'][2:]]==r['group'] for r in p),'alias')
    dx=defaultdict(list)
    for r in p:
        if r['format']=='DX':dx[r['group']].append(r)
    ids=sorted(dx)
    hist={s for s,v in dx.items() if v[0]['policy']=='history_only'}
    guard(len(ids)==407 and len(hist)==28 and sum(map(len,dx.values()))==408,'cohort')
    z=[]
    for s in ids:
        a=dx[s][0]
        z.append([a['genre'],a['version'],str(np.searchsorted([120,150,180,200],float(a['bpm']),side='right')),
                  str(max(int(r['slot6']) for r in dx[s]))])
    keys=['genre','version','bpm','white']
    levels=[(i,t) for i in range(4) for t in sorted(set(x[i] for x in z))]
    H=np.array([[int(o[i]==t) for i,t in levels] for o in z])
    mean=H.mean(0)*61
    weights=np.array([5 if i==3 else 1 for i,t in levels])/(1+mean)
    eligible=np.array([i for i,s in enumerate(ids) if s not in hist])
    rng=np.random.default_rng(702); best=float('inf')
    for _ in range(4000):
        a,b=rng.permutation(eligible)[:122].reshape(2,-1)
        score=sum(((H[ix].sum(0)-mean)**2*weights).sum() for ix in (a,b))
        if score<best:best=score;va=a;te=b
    sp={s:'valid' if i in va else 'test' if i in te else 'train' for i,s in enumerate(ids)}
    for r in p:r['partition']=sp.get(r['group'],'SD-only')
    for key in ('pcm','track_sha','group','chart_sha'):
        seen={}
        for r in p:guard(seen.setdefault(r[key],r['partition'])==r['partition'],'leak '+key)
    guard(all(r['partition'] in ('train','SD-only') for r in p if r['policy']=='history_only'),'history leak')
    balance=[]
    for j,(i,t) in enumerate(levels):
        balance.append(dict(field=keys[i],value=t,**{k:int(sum(H[n,j] for n,s in enumerate(ids) if sp[s]==k)) for k in ['train','valid','test']}))
    table(OUT/'balance.csv',balance)
    table(OUT/'split.csv',[{k:r[k] for k in ('id','group','format','policy','partition')} for r in p])
    active=[r for r in p if r['format']=='DX' and r['partition'] in ('train','valid')]
    order={str(seed):np.random.default_rng(seed).permutation([s for s in ids if sp[s]=='train']).tolist() for seed in (703,704,705)}
    dump(OUT/'jobs.json',dict(active=active,order=order))
    for f in [OUT/'jobs.json',OUT/'split.csv',OUT/'balance.csv']:print(f.name,digest(f))
    lock=hashes([OUT/'jobs.json',OUT/'split.csv',OUT/'balance.csv',HERE/'protocol.md',HERE/'prepare.py',HERE/'base.py',
        M/'frame_study.py',M/'extract.py',M/'groups.py',M/'pairs.py',PARSER,M.parent/'src/timeline.mjs',REG/'registered/seal.json'])
    dump(OUT/'freeze.json',lock)
    print(Counter(sp.values()),len(active),[(r['field'],r['value'],r['train'],r['valid'],r['test']) for r in balance if r['field']=='white'])
def jobs():
    verify(read(OUT/'freeze.json'))
    j=read(OUT/'jobs.json')
    allow={r['id']:r['partition'] for r in rows(OUT/'split.csv') if r['format']=='DX' and r['partition'] in ('train','valid')}
    guard({r['id']:r['partition'] for r in j['active']}==allow,'scope')
    return j
def feature(r):
    sid=r['id'];dst=W/(sid+'.npy');receipt=W/(sid+'.json')
    if receipt.exists():
        q=read(receipt);guard(q['sha']==digest(dst),'feature changed');return q
    reserve(.42)
    start=time.perf_counter()
    root=ROOT/r['path']
    audio=root/'track.mp3';chart=root/'maidata.txt'
    guard(root.resolve()==root.absolute() and digest(audio)==r['track_sha'] and digest(chart)==r['chart_sha'],'hash '+sid)
    a=extract.bands(extract.decode(audio,16000))
    x=fs.original(a,float(r['bpm']))
    guard(np.isfinite(x).all() and x.shape[1]==112 and abs(len(x)/100-float(r['seconds']))<.03,'audio')
    c=json.loads(subprocess.run(['node',PARSER],input=json.dumps([dict(id=sid,text=chart.read_text('utf-8-sig'))]).encode(),
            stdout=subprocess.PIPE,check=True,timeout=15).stdout)
    labels={str(e['slot']):dict(times=e['times'],level=e['level'],designer=e['designer']) for e in c if e['status']=='ok'}
    guard(set(labels)=={k for k in '456' if r['slot'+k]=='1'},'charts')
    if dst.exists():guard(np.array_equal(np.load(dst),x),'partial cache')
    else:
        tmp=dst.with_suffix('.temp.npy');np.save(tmp,x);tmp.rename(dst)
    q=dict(id=sid,n=len(x),sha=digest(dst),labels=labels,elapsed=time.perf_counter()-start,free=mem(),peak=peak())
    dump(receipt,q);return q
def build():
    j=jobs()
    ready={}
    for i,r in enumerate(j['active']):
        q=feature(r);ready[r['id']]=digest(W/(r['id']+'.json'))
        if i%40==0:print(i+1,round(q['elapsed'],3),mem(),peak(),flush=True)
    dump(OUT/'features.json',ready)
if __name__=='__main__':{'freeze':freeze,'build':build}[sys.argv[1]]()
