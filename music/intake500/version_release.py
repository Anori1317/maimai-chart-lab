"""Register accepted, replayed projects. The seal is the commit marker, no split changes."""
from version_audit import *

FINAL=OUT/'registered'
def buckets(v,limits,labels):
    return labels[sum(v>=b for b in limits)]

def distributions(songs,projects,charts):
    old=[x['group'] for x in records(lib.OUT/'songs.csv')]
    members={x['id']:x['group'] for x in projects if x['batch']=='versions'}
    seq=list(dict.fromkeys(old+[members[s] for _,ids in lib.read(PLAN)['batches'] for s in ids if s in members]))
    guard(seq[:88]==old and len(seq)==len(songs),'order')
    dist=[]; milestones=[]
    for n in (88,100,250,len(seq)):
        eligible=set(seq[:n])
        s,p,c=([x for x in rows if x['group'] in eligible] for rows in (songs,projects,charts))
        def add(name,unit,counter):
            total=sum(counter.values())
            for key,num in counter.items():
                dist.append(dict(n=n,metric=name,unit=unit,label=key,count=num,total=total,share=round(num/total,6)))
        add('曲风','组',Counter(ss.GEN[cat[x['ids'].split('|')[0]]['genreid']] for x in s))
        add('标称 BPM','组',Counter(buckets(float(x['bpm']),[120,150,180,200],
            ['<120','120–149','150–179','180–199','≥200']) for x in s))
        add('版本','工程',Counter(x['version'] for x in p))
        add('谱师署名','谱',Counter(x['designer'].strip() or '未署名' for x in c))
        add('谱内变速','谱',Counter('变速' if int(x['changes']) else '单速' for x in c))
        add('长押数','谱',Counter(buckets(int(x['holds']),[20,50,100],['0–19','20–49','50–99','≥100']) for x in c))
        add('滑轨分支数','谱',Counter(buckets(int(x['branches']),[50,100,200],['0–49','50–99','100–199','≥200']) for x in c))
        for slot,label in [('4','红'),('5','紫'),('6','白')]:
            sub=[x for x in c if x['slot']==slot]
            add(label+'谱定数','谱',Counter(x['level'] for x in sub))
            add(label+'谱难度','谱',Counter(buckets(float(x['level']),[10,12,13,14,15],
                ['<10','10–<12','12–<13','13–<14','14–<15','≥15']) for x in sub))
            add(label+'谱相邻间距','间隔',Counter({t:sum(int(x[k]) for x in sub) for k,t in
                zip(['lt40','ms40_80','ms80_125','ge125'],['<40 ms','40–<80 ms','80–<125 ms','≥125 ms'])}))
        milestones.append(dict(groups=n,projects=len(p),red=sum(x['slot']=='4' for x in c),
            purple=sum(x['slot']=='5' for x in c),white=sum(x['slot']=='6' for x in c),
            charts=len(c),paired=sum(int(x['red_purple']) for x in s),triple=sum(int(x['all_three']) for x in s),
            slow=sum(float(x['bpm'])<120 for x in s),fast=sum(float(x['bpm'])>=200 for x in s),
            variable=sum(int(x['changes'])>0 for x in c),designer_labels=len(set(x['designer'] for x in c if x['designer'].strip())),
            gap=max(0,500-n)))
    return [dict(order=i,group=g) for i,g in enumerate(seq,1)],dist,milestones

def build():
    guard(__debug__,'validation')
    p=lib.read(PLAN)
    for k,h in lib.read(AUD/'checked.json').items():guard(lib.sha(k)==h,'audit drift')
    replay=lib.read(OUT/'replayed.json')
    for k,h in replay['hashes'].items():guard(lib.sha(QC/(k+'.json'))==h,'qc drift')
    songs,projects,allcharts=[records(AUD/(n+'.csv')) for n in ('songs','projects','charts')]
    charts=[x for x in allcharts if x['status']=='ok']
    guard(all(int(x['points'])-1==sum(int(x[k]) for k in ['lt40','ms40_80','ms80_125','ge125']) for x in charts),'ioi')
    order,dist,milestones=distributions(songs,projects,charts)
    idx={x['id']:x for x in projects}
    received={s for s,x in idx.items() if x['batch']=='versions'}
    guard(received=={s for s,r in replay['results'].items() if r=='match'},'accepted')
    packages=[];items=[];decisions=[]
    special={s:x['note'].split(': ')[1] for s,x in p['items'].items() if x['note']}
    comparisons={}
    import csv
    with (AUD/'pairs.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['left'] in special or r['right'] in special:comparisons[frozenset([r['left'],r['right']])]=r
    for s,x in p['items'].items():
        q=idx.get(s,{})
        status=x['reason'] or ('accepted' if s in received else 'quarantine')
        items.append(dict(archive=x['archive'],id=s,entry=x['folder'],title=cat[s]['title'],status=status,
            details=x['note'] or ('C1 syntax / red 9+' if status=='quarantine' else ''),link=x['link'],
            registered_group=q.get('group',''),priority=x.get('ref',{}).get('target',''),flags=q.get('flags',''),
            receipt=rel(QC/(s+'.json')) if 'ref' in x else ''))
        if s in special:
            peer=special[s]
            other=idx.get(peer,{})
            edge=comparisons.get(frozenset([s,peer]),{})
            decisions.append(dict(id=s,title=q['title'],artist=q['artist'],bpm=q['bpm'],peer=peer,
                peer_title=cat[peer]['title'],peer_artist=cat[peer]['artist'],peer_bpm=cat[peer]['bpm'],
                reason=x['note'],similarity=edge.get('similarity',''),pcm_equal=int(other['pcm']==q['pcm']) if other else '',
                decision=('同源合组' if other['group']==q['group'] else '分组保留') if other else '仅此版在库，预留同尾号绑定',
                group=q['group'],link=x['link'],peer_link=HOST+'charts/'+cat[peer]['slug']))
    for name,m in p['packages'].items():
        count=Counter(x['status'] for x in items if x['archive']==name)
        duplicate=sum(x['archive']==name for x in p['duplicates'])
        protected=p['protected'].get(name,0)
        guard(sum(count.values())+protected+duplicate==m['projects'],'package reconciliation')
        packages.append(dict(**m,blocked=protected,copies=duplicate,**{k:count[k] for k in
            ('stock','utage','accepted','quarantine')}))
    prefer=records(INDEX/'priority.csv')
    remaining=[r for r in prefer if not any(s[2:]==r['id'][2:] for s in idx)]
    guard(len(remaining)==357 and len(remaining)>=milestones[-1]['gap'],'remaining')
    assigned={}
    for s,q in idx.items():
        group=q['group']
        for key in ('G'+s[2:],q['pcm']):
            guard(assigned.setdefault(key,group)==group,'group alias')
    alias=[dict(base=k,group=v) for k,v in assigned.items() if k.startswith('G')]
    summary=dict(milestones[-1],new_groups=len(songs)-88,new_projects=len(received),
        new_charts=sum(x['id'] in received for x in charts),history=sum(x['policy']=='history_only' for x in songs),
        unassigned=sum(x['policy']=='unassigned' for x in songs),raw=sum(x['projects'] for x in packages),
        protected_copies=sum(p['protected'].values()),other_copies=len(p['duplicates']),**Counter(x['status'] for x in items),
        paired_new=sum(lib.read(QC/(s+'.json'))['paired'] for s in replay['results']),
        priority_unfilled=len(remaining),goal=500)
    print(summary)
    print(milestones)
    print([r for r in dist if r['metric']=='曲风' and r['n'] in (100,250)])
    return dict(summary=summary,packages=packages,items=items,decisions=decisions,remaining=remaining,
        aliases=alias,order=order,dist=dist,milestones=milestones,copies=p['duplicates'])

def publish():
    validate()
    info=build()
    FINAL.mkdir()
    for name,data in info.items():
        if name=='summary':lib.write(FINAL/'summary.json',data)
        else:ss.table(FINAL/(name+'.csv'),data) if name in ('items','decisions') else lib.table(FINAL/(name+'.csv'),data)
    lib.write(FINAL/'register.json',dict(version='03-v1',base='01-v2',index='02-v2',local_only=True,
        split=None,scope='No training or redistribution',source=ss.NOTICE,
        tables={n:rel(AUD/(n+'.csv')) for n in ('songs','projects','charts','pairs')},
        location=rel(DATA),counts=info['summary']))
    sources=[HERE/n for n in ('versions.py','version_qc.py','version_replay.py','version_audit.py','version_release.py','intake.py')]
    files=[*sources,*FINAL.iterdir(),*AUD.iterdir(),*QC.glob('*.json'),OUT/'replayed.json',PLAN,INDEX/'lock.json',
           lib.OUT/'seal.json',ROOT/lib.SPLIT,SNAP]
    for s,h in lib.read(OUT/'replayed.json')['results'].items():
        if h=='match':
            verify_one(lib.read(QC/(s+'.json')))
            files.extend(DATA/s/k for k in (*PAIR,'feature.npy'))
    lib.write(FINAL/'seal.json',dict(files={rel(f):lib.sha(f) for f in sorted(files)}))

def verify():
    for k,h in lib.read(FINAL/'seal.json')['files'].items():
        guard(lib.sha(k)==h,'seal: '+k)
    verify_base()
    guard(build()['summary']==lib.read(FINAL/'register.json')['counts'],'counts')
    print('verified')

cat={x['slug'].zfill(6):x for x in lib.read(SNAP)['rows']}
if __name__=='__main__':
    {'publish':publish,'verify':verify,'check':build}[sys.argv[1]]()
