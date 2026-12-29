"""Read only gated members. Save independent candidates, never edit old stock."""
from versions import *
import intake
from concurrent.futures import ThreadPoolExecutor
from types import FunctionType

import tempfile

QC=OUT/'qc'
def validate():
    p=lib.read(PLAN)
    guard(make_plan()==p,'directory plan changed')
    return p

def run_one(s,pl,cat):
    item=pl['items'][s]
    meta=pl['packages'][item['archive']]
    ref=item['ref']
    dest=DATA/s
    file=QC/(s+'.json')
    lock=dict(plan=lib.sha(PLAN),code=lib.sha(Path(__file__)))
    if file.exists():
        old=lib.read(file)
        guard(old['lock']==lock,'stale')
        if old['pass_qc']:verify_one(old)
        return old['reason']
    report=dict(id=s,lock=lock,pass_qc=False,reason='',paired=False)
    try:
        raw=read_pair(item,meta)
        report.update(paired=True,hashes={k:sha(d) for k,d in raw.items()})
        # Keep diagnostic measurements on failure without changing the QC decision.
        def measured_scan(p,fields,charts):
            result,feat=FunctionType(intake.scan.scan.__code__,dict(vars(intake.scan),decode=intake.decode))(p,fields,charts)
            report['measure']={k:v for k,v in result.items() if k!='path'}
            return result,feat
        def record_quality(ref,raw):
            with tempfile.TemporaryDirectory() as temp:
                for k,d in raw.items():(Path(temp)/k).write_bytes(d)
                def node(cmd,**kwargs):
                    return intake.subprocess.run([cmd[0],'--max-old-space-size=160',*cmd[1:]],timeout=12,check=True,
                        stdout=intake.subprocess.PIPE,stderr=intake.subprocess.DEVNULL,**kwargs).stdout
                p=dict(path=temp,id=s,hashes=report['hashes'])
                info,charts=FunctionType(intake.scan.parse.__code__,dict(vars(intake.scan),cli=node))({'projects':[p]})
                guard([q['status'] for q in charts]==['ok','ok','ok' if ref['white'] else 'missing'],'parse')
                for q,n in zip(charts,['red','purple','white']):
                    if ref[n]:guard(q['level']==ref[n],'level-mismatch')
                return measured_scan(p,info[s],charts)
        result,v=record_quality(ref,raw)
        guard(not lib.flags(result['alignment']),'alignment')
        for q in result['charts']:
            if q['status']=='ok':guard(not q['errors'] and not lib.flags(q['alignment']),'slot-qc')
        guard(result['version']==meta['version'][3:] and result['genre']==cat['genre'],'source-version-genre')
        guard(result['title']==ref['title'] and result['artist']==ref['artist'],'source-title-artist')
        guard(all(q['designer']==d['designer'] for q,d in zip(result['charts'],cat['slots'])),'designer')
        guard(np.isfinite(v).all() and np.linalg.norm(v)>0,'signal')
    except (ValueError,KeyError,AssertionError,intake.subprocess.SubprocessError,zipfile.BadZipFile) as e:
        report['reason']=str(e)[:80] if type(e)==ValueError else type(e).__name__
        lib.write(file,report)
        return report['reason']
    with tempfile.TemporaryDirectory(dir=DATA) as tmp:
        temp=Path(tmp)
        for k,d in raw.items():(temp/k).write_bytes(d)
        with (temp/'feature.npy').open('xb') as f:np.save(f,v)
        report.update(pass_qc=True,feature=lib.sha(temp/'feature.npy'))
        if not dest.exists():temp.rename(dest)
    verify_one(report)
    lib.write(file,report)
    return 'ok'

def verify_one(r):
    d=DATA/r['id']
    regular(d,True)
    for k,h in {**r['hashes'],'feature.npy':r['feature']}.items():
        regular(d/k)
        guard(lib.sha(d/k)==h,'stage mismatch')

def run(smoke):
    pl=validate()
    cat={x['slug'].zfill(6):x for x in lib.read(SNAP)['rows']}
    DATA.mkdir(exist_ok=True)
    QC.mkdir(exist_ok=True)
    for d in (DATA,OUT,QC):regular(d,True)
    for i,(size,ids) in enumerate(pl['batches']):
        guard(size<=512*M and len(ids)<=100,'batch-limit')
        with ThreadPoolExecutor(max_workers=3) as pool:
            count=Counter(pool.map(lambda s:run_one(s,pl,cat[s]),ids[:1] if smoke else ids))
        print(i+1,count,flush=True)
        if smoke:break
if __name__=='__main__':run('--smoke' in sys.argv)
