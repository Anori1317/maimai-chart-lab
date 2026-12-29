"""Independent reconciliation. Pair scores computed on frozen fingerprints with 01-v2."""
from version_qc import *
import version_replay,version_qc
AUD=OUT/'audit'
def extra_check():
    s='011484'
    p=lib.read(PLAN)
    item=p['items'][s]
    raw=read_pair(item,p['packages'][item['archive']])
    txt=raw[PAIR[0]].decode('utf-8-sig')
    guard({k:sha(v) for k,v in raw.items()}==lib.read(QC/(s+'.json'))['hashes'],'review hash')
    parser=lib.HERE/'parse.mjs'
    def parse(text):
        return json.loads(intake.subprocess.run(['node','--max-old-space-size=160',parser],
            input=json.dumps([dict(id=s,text=text)]).encode(),stdout=intake.subprocess.PIPE,
            stderr=intake.subprocess.DEVNULL,timeout=12,check=True).stdout)
    original=parse(txt)
    changed,n=re.subn(r'C1(?=[fh,\s/])','C',txt)
    probe=parse(changed)
    guard([q['status'] for q in original]==['error','error','missing'] and
          [q['status'] for q in probe]==['ok','ok','missing'],'parser probe')
    # Diagnostic timing only. No derived chart saved, original remains excluded.
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        (Path(t)/PAIR[1]).write_bytes(raw[PAIR[1]])
        fields=dict(offset=float(re.search(r'^&first=(.*)$',txt,re.M)[1]))
        meta=dict(id=s,path=t,hashes={k:sha(v) for k,v in raw.items()})
        m,v=FunctionType(intake.scan.scan.__code__,dict(vars(intake.scan),decode=intake.decode))(meta,fields,probe)
    return dict(id=s,accepted=False,errors=[q.get('reason') for q in original],probe_changes=n,
        diagnostic_only=True,seconds=m['seconds'],pcm=m['pcm_sha'],slots=[dict(slot=q['slot'],errors=q['errors'],
          level=q['level'],points=q['points'],lags=lib.aligncols(q['alignment'])) for q in m['charts'][:2]]),v

def gather():
    p=validate()
    replay=lib.read(OUT/'replayed.json')
    guard(lib.sha(Path(version_replay.__file__))==replay['script'],'replay lock')
    rows=[]; vectors=[]
    for a in records(lib.OUT/'projects.csv'):
        s=a['id']
        rows.append(lib.read(lib.OUT/'cache'/(s+'.json')))
        vectors.append(np.load(lib.OUT/'cache'/(s+'.npy'),allow_pickle=False))
    for _,ids in p['batches']:
        for s in ids:
            f=QC/(s+'.json')
            r=lib.read(f)
            guard(r['lock']==dict(plan=lib.sha(PLAN),code=lib.sha(Path(version_qc.__file__)))
                  and replay['hashes'][s]==lib.sha(f),'qc lock')
            if not r['pass_qc']:
                guard(s=='011484' and replay['results'][s]=='parse','unexpected quarantine')
                continue
            verify_one(r)
            guard(replay['results'][s]=='match','replay failed')
            item=p['items'][s]
            meta=p['packages'][item['archive']]
            h=dict(re.findall(r'^&([a-zA-Z0-9_]+)=([^\r\n]*)',(DATA/s/PAIR[0]).read_text('utf-8-sig'),re.M))
            guard(int(h['genreid'])==item['ref']['gid'] and int(h['versionid'])==int(meta['version'][:2]),'ids')
            rows.append(dict(**r['measure'],batch='versions',source=item['archive']+'.adx',path=rel(DATA/s)))
            vectors.append(np.load(DATA/s/'feature.npy',allow_pickle=False))
    guard(len(set(row['hashes'][PAIR[0]] for row in rows))==len(rows),'duplicate chart')
    return p,rows,vectors

def audit():
    p,rows,features=gather()
    root,pairs=lib.dedup(rows,features)
    print('pairs',len(pairs),'matches',[(x['left'],x['right'],x['evidence']) for x in pairs if x['evidence']])
    print('top',sorted(((x['similarity'],x['left'],x['right']) for x in pairs if not x['evidence']),reverse=True)[:5])
    q,v=extra_check()
    n=lib.next_fast_len(2*max(map(len,features+[v])))
    a=lib.vector(v,n)
    q['nearest']=max((lib.similarity(a,lib.vector(b,n),n)[0],row['id']) for row,b in zip(rows,features))
    print(q)
    guard(not any(x['review'] for x in pairs),'review group')
    songs,projects,charts=lib.inventory(rows,root,pairs)
    guard(all(x['usable'] for x in songs) and not any(r['grade']=='Q' for r in projects),'isolation')
    old={r['id']:r for r in records(lib.OUT/'projects.csv')}
    guard(all(root[s]==r['group'] for s,r in old.items()),'old group')
    guard(len(set(root[s] for s in old) & set(root[s] for s in root if s not in old))==0,'cross-group')
    print(len(songs),len(projects),Counter(r['slot'] for r in charts if r['status']=='ok'),Counter(r['policy'] for r in songs))
    AUD.mkdir()
    for name,values in [('pairs',pairs),('songs',songs),('projects',projects),('charts',charts)]:
        lib.table(AUD/(name+'.csv'),values)
    lib.write(AUD/'quarantine.json',q)
    lib.write(AUD/'checked.json',{rel(f):lib.sha(f) for f in [*AUD.iterdir(),PLAN,OUT/'replayed.json',Path(__file__)]})
if __name__=='__main__':audit()
