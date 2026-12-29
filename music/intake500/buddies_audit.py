"""Full fingerprint reconciliation of registered 03-v1 + BUDDiES. Preserve group IDs."""
from buddies import *
AUD=OUT/'audit'

def gather():
    p=check_plan()
    replay=lib.read(OUT/'replayed.json')
    guard(replay['plan']==lib.sha(PLAN) and set(replay['results'])==set(p['expected']+['001103']),'missing results')
    rows=[];vectors=[];groups={}
    for a in records(v1.AUD/'projects.csv'):
        s=a['id']
        groups[s]=a['group']
        if a['batch']=='versions':
            m=lib.read(v1.QC/(s+'.json'))['measure']
            r=dict(**m,path=a['path'],batch=a['batch'],source=a['source'])
            feat=v1.DATA/s/'feature.npy'
        else:
            r=lib.read(lib.OUT/'cache'/(s+'.json'))
            feat=lib.OUT/'cache'/(s+'.npy')
        guard(a['pcm']==r['pcm_sha'] and a['chart_sha']==r['hashes'][PAIR[0]] and a['track_sha']==r['hashes'][PAIR[1]],'v1 data')
        rows.append(r)
        vectors.append(np.load(feat,allow_pickle=False))
    for s,res in replay['results'].items():
        f=QC/(s+'.json')
        r=lib.read(f)
        guard(res=='match' and r['pass_qc'] and r['id']==s and lib.sha(f)==replay['receipts'][s],'needs review')
        verify_one(r)
        rows.append(dict(**r['measure'],path=rel(DATA/s),batch='buddies',source=NAME))
        vectors.append(np.load(DATA/s/'feature.npy',allow_pickle=False))
    guard(len({x['hashes'][PAIR[0]] for x in rows})==len(rows),'chart duplicate')
    return rows,vectors,groups

def audit():
    rows,vectors,groups=gather()
    root,pairs=lib.dedup(rows,vectors)
    print('pairs',len(pairs),'evidence',[(x['left'],x['right'],x['evidence']) for x in pairs if x['evidence']])
    print('nearest new',max((x['similarity'],x['left'],x['right']) for x in pairs if x['right'] not in groups))
    guard(not any(x['review'] for x in pairs),'review needed')
    old_ids={}
    for s,g in groups.items():
        guard(old_ids.setdefault(root[s],g)==g,'old group conflict')
    root={s:old_ids.get(g,g) for s,g in root.items()}
    guard(all(root[s]==g for s,g in groups.items()),'old group changed')
    songs,projects,charts=lib.inventory(rows,root,pairs)
    guard(all(x['usable'] for x in songs) and not any(x['grade']=='Q' for x in projects),'quarantine')
    print(len(songs),len(projects),len(set(x['group'] for x in projects if x['format']=='DX')),
          Counter(x['slot'] for x in charts if x['status']=='ok'))
    AUD.mkdir()
    for name,values in [('pairs',pairs),('songs',songs),('projects',projects),('charts',charts)]:
        lib.table(AUD/(name+'.csv'),values)
    lib.write(AUD/'checked.json',{rel(f):lib.sha(f) for f in [*AUD.iterdir(),PLAN,OUT/'replayed.json',Path(__file__)]})
if __name__=='__main__':audit()
