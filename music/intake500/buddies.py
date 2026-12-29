"""03-v2: read the single authorized BUDDiES volume, never open previous downloads."""
from versions import *
import version_qc as qc
import version_release as v1
from types import FunctionType
from concurrent.futures import ThreadPoolExecutor

NAME='21 BUDDiES (3).adx'
VERSION='21 BUDDiES'
PATH=BASE/NAME
OUT=ROOT/'outputs/扩库-03-v2'
DATA=ROOT/'work/扩库-03-v2'
PLAN=OUT/'plan.json'
QC=OUT/'qc'
CAT=v1.cat

def baseline():
    guard(__debug__,'validation')
    verify_base()
    seal=v1.FINAL/'seal.json'
    for k,h in lib.read(seal)['files'].items():
        guard(lib.sha(k)==h,'v1 seal: '+k)
    reg=lib.read(v1.FINAL/'register.json')
    stock={r['id']:r for r in records(ROOT/reg['tables']['projects'])}
    aliases={x['base'][1:]:x['group'] for x in records(v1.FINAL/'aliases.csv')}
    guard(len(stock)==reg['counts']['projects']==369 and len(set(aliases.values()))==reg['counts']['groups']==366
          and all(aliases[s[2:]]==x['group'] for s,x in stock.items()),'v1 groups')
    return stock,aliases

@contextmanager
def directory():
    size=regular(PATH)
    guard(size==709492566,'exact package')
    zone=Path(str(PATH)+':Zone.Identifier').read_bytes().rstrip(b'\0').decode().splitlines()
    guard([s for s in zone if s.startswith('HostUrl=')]==['HostUrl='+HOST],'source')
    with PATH.open('rb') as f:
        f.seek(-22,2)
        magic,disk,cd,nd,n,length,start,comment=struct.unpack('<4s4H2LH',f.read(22))
        guard(magic==b'PK\x05\x06' and disk==cd==comment==0 and n==nd==447 and
              length<=256*1024 and start+length==size-22,'zip-directory')
        f.seek(start)
        digest=sha(f.read(length))
        with zipfile.ZipFile(f) as z:
            entries=z.infolist()
            guard(len(entries)==n and sum(q.file_size for q in entries)<=size and
                  all(q.compress_type==0 and q.file_size==q.compress_size for q in entries),'stored members only')
            members={}
            for q in entries:
                s,title,k=shape(q,VERSION)
                t,d=members.setdefault(s,(title,{}))
                guard(title==t and k not in d,'duplicate member')
                d[k]=q
            guard(len(members)==149 and all(set(d)=={*PAIR,'bg.png'} for t,d in members.values()),'missing')
            yield z,members,dict(archive=NAME,version=VERSION,bytes=size,central_sha=digest,projects=len(members),host=HOST)

def plan():
    stock,aliases=baseline()
    catalog={x['id']:x for f in ('priority','reserves') for x in records(INDEX/(f+'.csv'))}
    expected=sorted(s for s,r in catalog.items() if r['type']=='DX' and r['version']=='maimai DX BUDDiES'
        and s[2:] not in aliases and s not in stock)
    guard(len(expected)==63,'prior catalog')
    items={}; protected=0
    with directory() as (_,members,meta):
        for s,(title,d) in members.items():
            r=CAT[s]
            if barred(s,title,r,CAT):
                protected+=1
                continue
            x=items[s]=dict(id=s,archive=NAME,folder=title,reason='',link=HOST+'charts/'+r['slug'],
                sig={k:[q.file_size,q.CRC] for k,q in d.items()})
            if r['genreid']==107 or any(u['name']=='Utage' for u in r['slots']):x['reason']='utage'
            elif s in stock:x['reason']='stock'
            elif s[2:] in aliases or any(norm(r['title'])==norm(y['title']) for y in stock.values()):x['reason']='review-alias'
            elif ss.clean(dict(r,id=s)) or r['version']!='maimai DX BUDDiES' or title!=r['title'].replace('/','_'):
                x['reason']='metadata'
            if x['reason']:continue
            slots={q['slot']:str(q['level']) for q in r['slots']}
            x['ref']=dict(id=s,group='G'+s[2:],title=r['title'],artist=r['artist'],bpm=r['bpm'],version=r['version'],
                gid=r['genreid'],type=r['cabinet'],genre=ss.GEN[r['genreid']],red=slots[4],purple=slots[5],
                white=slots.get(6,''),link=x['link'],target=catalog.get(s,{}).get('target','SD variant'))
    guard(protected==1 and sorted(s for s,x in items.items() if 'ref' in x and x['ref']['type']=='DX')==expected,
          'candidate mismatch')
    sd=[s for s,x in items.items() if 'ref' in x and x['ref']['type']=='SD']
    guard(sd==['001103'] and '001103' in catalog['011103']['variants'].split('|'),'SD identity')
    batches=[]
    for kind,ids in [('DX',expected),('SD',sd)]:
        for s in ids:
            n=sum(items[s]['sig'][k][0] for k in PAIR)
            if not batches or batches[-1]['type']!=kind or len(batches[-1]['ids'])>=32 or batches[-1]['bytes']+n>256*M:
                batches.append(dict(type=kind,ids=[],bytes=0))
            batches[-1]['ids'].append(s)
            batches[-1]['bytes']+=n
    return dict(packages={NAME:meta},items=items,blocked=protected,expected=expected,batches=batches,
        locks={rel(f):lib.sha(f) for f in (v1.FINAL/'seal.json',PLAN.parent.parent/'扩库-02-v2/lock.json',Path(__file__))})

def read_pair(item,meta):
    s=item['id']
    guard('ref' in item and not item['reason'] and s==item['ref']['id'] and
          not barred(s,item['folder'],CAT[s],CAT),'blocked')
    with directory() as (z,members,current):
        guard(current==meta,'directory changed')
        t,d=members[s]
        guard(t==item['folder'] and item['sig']=={k:[q.file_size,q.CRC] for k,q in d.items()},'entry drift')
        def get(k):
            guard(k in PAIR,'only paired members')
            raw=fetch(z,d[k],LIMIT[k])
            if k==PAIR[0]:
                h=dict(re.findall(r'^&([a-zA-Z0-9_]+)=([^\r\n]*)',raw.decode('utf-8-sig'),re.M))
                guard(int(h['versionid'])==21 and int(h['genreid'])==CAT[s]['genreid'],'version/genre-id')
            return raw
        return check_pair(item['ref'],get)

# Reuse the exact frozen QC function with isolated storage and the new bounded source reader.
verify_one=FunctionType(qc.verify_one.__code__,dict(vars(qc),DATA=DATA))
run_one=FunctionType(qc.run_one.__code__,dict(vars(qc),DATA=DATA,PLAN=PLAN,QC=QC,read_pair=read_pair,verify_one=verify_one))

def check_plan():
    pl=lib.read(PLAN)
    guard(pl==plan(),'plan drift')
    return pl

def freeze():
    p=plan()
    OUT.mkdir(exist_ok=True)
    regular(OUT,True)
    if PLAN.exists():guard(lib.read(PLAN)==p,'plan drift')
    else:lib.write(PLAN,p)
    print(p['blocked'],Counter(x['reason'] for x in p['items'].values()),[(x['type'],len(x['ids']),x['bytes']) for x in p['batches']])

def check_member(s,p):
    r=lib.read(QC/(s+'.json'))
    x=p['items'][s]
    guard(r['id']==s and r['lock']==dict(plan=lib.sha(PLAN),code=lib.sha(Path(qc.__file__))),'receipt')
    if not r['pass_qc']:return r['reason']
    verify_one(r)
    raw=read_pair(x,p['packages'][NAME])
    guard(all(raw[k]==(DATA/s/k).read_bytes() for k in PAIR),'pair changed')
    m,v=quality(x['ref'],raw)
    guard(m==r['measure'] and np.array_equal(v,np.load(DATA/s/'feature.npy',allow_pickle=False)),'replay')
    return 'match'

def run(smoke=False):
    p=check_plan()
    for d in (OUT,DATA,QC):
        d.mkdir(exist_ok=True)
        regular(d,True)
    results={}
    for batch in p['batches']:
        ids=batch['ids'][:1] if smoke else batch['ids']
        guard(len(ids)<=32 and batch['bytes']<=256*M,'batch')
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda s:run_one(s,p,CAT[s]),ids))
            results.update(zip(ids,pool.map(lambda s:check_member(s,p),ids)))
        print(batch['type'],len(ids),Counter(results.values()),flush=True)
        if smoke:return
    rec=dict(results=results,receipts={s:lib.sha(QC/(s+'.json')) for s in results},plan=lib.sha(PLAN))
    path=OUT/'replayed.json'
    if path.exists():guard(lib.read(path)==rec,'changed replay')
    else:lib.write(path,rec)

if __name__=='__main__':
    {'plan':freeze,'smoke':lambda:run(True),'run':run}[sys.argv[1]]()
