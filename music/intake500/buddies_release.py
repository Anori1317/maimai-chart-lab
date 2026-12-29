"""Commit a standalone local registration with inherited locks and cumulative manifests."""
from buddies_audit import *
import csv

FINAL=OUT/'registered'
def compile_tables():
    stock,aliases=baseline()
    for k,h in lib.read(AUD/'checked.json').items():guard(lib.sha(k)==h,'audit drift')
    pl=lib.read(PLAN)
    for k,h in pl['locks'].items():guard(lib.sha(k)==h,'plan dependencies')
    replay=lib.read(OUT/'replayed.json')
    for s,h in replay['receipts'].items():
        f=QC/(s+'.json')
        guard(lib.sha(f)==h,'replay drift')
        verify_one(lib.read(f))
    songs,projects,charts=[records(AUD/(n+'.csv')) for n in ('songs','projects','charts')]
    for n,r in zip(['songs','projects','charts'],[songs,projects,charts]):
        guard([x for x in r if x['group'] in set(aliases.values())]==records(v1.AUD/(n+'.csv')),'v1 rows')
    idx={x['id']:x for x in projects}
    groups={x['group'] for x in songs}
    guard(len(groups)==len(songs) and all(x['usable']=='1' for x in songs),'usable')
    for s,x in idx.items():
        guard(aliases.setdefault(s[2:],x['group'])==x['group'],'alias')
    passed={s for s,x in idx.items() if x['batch']=='buddies'}
    guard(passed==set(replay['results']) and passed-set(pl['expected'])=={'001103'},'63+SD')
    guard(all(x['policy']=='unassigned' for x in projects if x['id'] in passed),'policy')
    items=[]
    for s,x in pl['items'].items():
        row=idx.get(s,{})
        status='accepted' if s in passed else x['reason']
        items.append(dict(id=s,title=CAT[s]['title'],type=CAT[s]['cabinet'],prior63=int(s in pl['expected']),
            status=status,group=row.get('group',''),link=x['link'],flags=row.get('flags',''),
            red=row.get('slot4',''),purple=row.get('slot5',''),white=row.get('slot6',''),
            origin=NAME,receipt=rel(QC/(s+'.json')) if s in passed else '',replay=replay['results'].get(s,''),
            related_dx='011103' if s=='001103' else ''))
    count=Counter(x['status'] for x in items)
    guard(count==dict(accepted=64,stock=9,utage=75) and len(items)+pl['blocked']==149,'source reconciliation')
    by_group=defaultdict(list)
    for x in projects:by_group[x['group']].append(x)
    coverage=[];cohorts=[]
    for g,rows in sorted(by_group.items()):
        modes={r['format'] for r in rows}
        coverage.append(dict(group=g,ids='|'.join(r['id'] for r in rows),has_dx=int('DX' in modes),
            has_sd=int('SD' in modes),kind='both' if len(modes)==2 else next(iter(modes)),
            policy=rows[0]['policy'],all_three=int(any(r['slot6']=='1' for r in rows))))
    for name,base in [('03-v1',list(stock.values())),('BUDDiES',[x for x in projects if x['id'] in passed]),('03-v2',projects)]:
        for mode in ('ALL','DX','SD'):
            rows=[x for x in base if mode=='ALL' or x['format']==mode]
            r,p,w=[sum(int(x['slot'+t]) for x in rows) for t in '456']
            cohorts.append(dict(scope=name,format=mode,groups=len({x['group'] for x in rows}),projects=len(rows),
                red=r,purple=p,white=w,charts=r+p+w,triple=len({x['group'] for x in rows if x['slot6']=='1'})))
    pool=[r for r in records(INDEX/'priority.csv') if r['id'][2:] not in aliases]
    order=records(v1.FINAL/'order.csv')
    prior={r['group'] for r in order}
    for b in pl['batches']:
        for s in b['ids']:
            g=idx[s]['group']
            if g not in prior:
                prior.add(g)
                order.append(dict(order=len(order)+1,group=g))
    guard(prior==groups,'group order')
    good=[r for r in charts if r['status']=='ok']
    guard(all(int(x['points'])-1==sum(int(x[k]) for k in ['lt40','ms40_80','ms80_125','ge125']) for x in good),'ioi')
    guard(len(good)==cohorts[-3]['charts'],'chart reconciliation')
    summary=dict(**cohorts[-3],goal=500,gap=500-len(groups),red_purple=sum(int(x['red_purple']) for x in songs),
        has_dx=cohorts[-2]['groups'],has_sd=cohorts[-1]['groups'],mixed=sum(r['kind']=='both' for r in coverage),
        history=sum(x['policy']=='history_only' for x in songs),unassigned=sum(x['policy']=='unassigned' for x in songs),
        added=len(groups)-366,candidates=len(pl['expected']),blocked=pl['blocked'],**count,
        priority_unfilled=len(pool),source=NAME,policy='500 all formats, no partition')
    return dict(summary=summary,cohorts=cohorts,coverage=coverage,items=items,
          dx63=sorted([x for x in items if x['prior63']],key=lambda x:x['id']),
          aliases=[dict(base='G'+k,group=g) for k,g in sorted(aliases.items())],remaining=pool,order=order)

def publish():
    tables=compile_tables()
    FINAL.mkdir()
    for key,rows in tables.items():
        if key=='summary':lib.write(FINAL/'summary.json',rows)
        elif key in ('items','dx63'):ss.table(FINAL/(key+'.csv'),rows)
        else:lib.table(FINAL/(key+'.csv'),rows)
    lib.write(FINAL/'register.json',dict(version='03-v2',base=rel(v1.FINAL/'register.json'),scope='local_only',
        source=ss.NOTICE,split=None,counts=tables['summary'],paths={n:rel(AUD/(n+'.csv')) for n in ('songs','projects','charts','pairs')},
        aliases=rel(FINAL/'aliases.csv'),coverage=rel(FINAL/'coverage.csv')))
    files=[*FINAL.iterdir(),*AUD.iterdir(),PLAN,OUT/'replayed.json',v1.FINAL/'seal.json',ROOT/lib.SPLIT,
           HERE/'buddies.py',HERE/'buddies_audit.py',Path(__file__)]
    for s in lib.read(OUT/'replayed.json')['results']:
        files.append(QC/(s+'.json'))
        files.extend(DATA/s/k for k in (*PAIR,'feature.npy'))
    lib.write(FINAL/'seal.json',dict(files={rel(f):lib.sha(f) for f in sorted(files)}))
    print(tables['summary'])

def verify():
    hashes=lib.read(FINAL/'seal.json')['files']
    for k,h in hashes.items():guard(lib.sha(k)==h,'lock: '+k)
    tables=compile_tables()
    guard(tables['summary']==lib.read(FINAL/'register.json')['counts']==lib.read(FINAL/'summary.json'),'summary')
    groups=records(FINAL/'coverage.csv')
    guard(sum(int(x['has_dx']) for x in groups)==tables['summary']['has_dx'],'DX groups')
    with (AUD/'pairs.csv').open(encoding='utf-8-sig') as f:
        seen=set()
        for row in csv.DictReader(f):
            key=tuple(sorted([row['left'],row['right']]))
            guard(key not in seen and key[0]!=key[1] and row['review']=='0','duplicate pair')
            seen.add(key)
        n=tables['summary']['projects']
        guard(len(seen)==n*(n-1)//2,'missing pair')
    print('verified',len(hashes),'v2 files and inherited v1,',len(seen),'pairs')
if __name__=='__main__':
    {'publish':publish,'verify':verify,'check':lambda:print(compile_tables()['summary'])}[sys.argv[1]]()
