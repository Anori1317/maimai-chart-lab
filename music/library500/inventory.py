"""Frozen local inventory, no partitioning or training."""
from scan import *
import itertools,zipfile,io
from scipy.fft import irfft,next_fast_len

def audit_zip(a):
    arc=read(NEW+'/manifest.json')
    orig=ROOT/'资料/训练的官谱.zip'
    assert orig.resolve()==orig.absolute()
    with zipfile.ZipFile(orig) as pack:
        entries={v['source']:v for v in arc['entries']}
        assert len(pack.namelist())==len(entries) and set(pack.namelist())==set(entries)
        assert {v['id'] for v in entries.values()}=={p['id'] for p in a['projects'] if p['batch']=='archive'}
        assert sha(orig)==a['archive_sha']
        for name,meta in entries.items():
            assert name.startswith(meta['id']+' ')
            data=pack.read(name)
            assert hashlib.sha256(data).hexdigest()==meta['sha256']
            with zipfile.ZipFile(io.BytesIO(data)) as adx:
                files={Path(s).name:s for s in adx.namelist()}
                assert len(files)==len(adx.namelist())==3 and set(files)==set(meta['digests'])
                for key in PAIR:
                    assert hashlib.sha256(adx.read(files[key])).hexdigest()==meta['digests'][key]

def vector(x,n):
    y=x.astype(float)
    mag=np.linalg.norm(y)
    assert mag>0
    return rfft(y/mag,n=n,axis=0)

def similarity(a,b,n):
    corr=irfft((a*b.conj()).sum(axis=1),n=n)
    i=int(np.argmax(corr))
    return float(corr[i]),(i if i<=n//2 else i-n)*50

def dedup(rows,features):
    n=next_fast_len(2*max(len(z) for z in features))
    v=[vector(x,n) for x in features]
    pairs=[]
    root={p['id']:p['id'] for p in rows}
    for i,j in itertools.combinations(range(len(rows)),2):
        a,b=rows[i],rows[j]
        x,y=a['id'],b['id']
        score,lag=similarity(v[i],v[j],n)
        reasons=[]
        if x[2:]==y[2:]:reasons.append('base_id')
        if norm(a['title']) and norm(a['title'])==norm(b['title']):reasons.append('title')
        if a['hashes']['track.mp3']==b['hashes']['track.mp3']:reasons.append('file')
        if a['pcm_sha']==b['pcm_sha']:reasons.append('pcm')
        if score>=.65:reasons.append('acoustic')
        if reasons:
            u,w=sorted((root[x],root[y]))
            root={s:(u if t==w else t) for s,t in root.items()}
        pairs.append(dict(left=x,right=y,cross=int(a['batch']!=b['batch']),similarity=round(score,7),
                          lag_ms=lag,evidence='|'.join(reasons),review=int(bool(reasons) and 'pcm' not in reasons)))
    return root,pairs

def flags(a):
    if a is None:return ['no_events']
    return sorted(set(p['flag'] for p in a['parts'] if p['flag']!='ok')|({'drift'} if a['drift'] else set()))

def aligncols(a):
    return dict(zip(['head_ms','middle_ms','tail_ms'],[x['lag_ms'] for x in a['parts']]),
                min_z=min((v['z'] for v in a['parts'] if v['z'] is not None),default=None))

def inventory(rows,root,pairs):
    members=defaultdict(list)
    for p in rows:members[root[p['id']]].append(p)
    review={root[a['left']] for a in pairs if a['review']}
    projects,charts,songs=[],[],[]
    for group,items in sorted(members.items()):
        policy='history_only' if any(p['batch']=='old' for p in items) else 'unassigned'
        good=[]
        for p in items:
            sid=p['id']
            notes=[]
            if not p['title']:notes.append('blank_title')
            if not any(p['bpm'] in q['bpms'] for q in p['charts'] if q['status']=='ok'):notes.append('header_bpm')
            if len({tuple(q['bpms']) for q in p['charts'] if q['status']=='ok'})>1:notes.append('slot_tempos')
            errors=flags(p['alignment'])
            if group in review:errors.append('possible_alias')
            if not p['artist'] or not p['version'] or not p['genre']:errors.append('incomplete_source')
            if p['format']!=('SD' if sid.startswith('00') else 'DX'):errors.append('format')
            info=dict(group=group,id=sid,batch=p['batch'],policy=policy,format=p['format'],title=p['title'],
                      artist=p['artist'],genre=p['genre'],version=p['version'],bpm=p['bpm'])
            subset=[]
            for q in p['charts']:
                row=dict(**info,slot=q['slot'],status=q['status'])
                if q['status']=='ok':
                    errs=q['errors']+flags(q['alignment'])
                    if errs:errors.append(str(q['slot'])+':'+','.join(errs))
                    row.update({k:q[k] for k in ['level','designer','offset','first','last','end','points','holds',
                                                'branches','changes','first_bpm']})
                    row.update(tempos='|'.join(map(str,q['bpms'])),**aligncols(q['alignment']),
                               **dict(zip(['lt40','ms40_80','ms80_125','ge125'],q['ioi'])))
                elif q['status']=='error':errors.append(q['reason'])
                elif q['slot']!=6:errors.append('missing_'+str(q['slot']))
                subset.append(row)
            grade='Q' if errors else ('H' if p['batch']=='old' else 'U')
            use=dict(grade=grade,flags='|'.join(notes),isolation='|'.join(errors))
            for r in subset:charts.append(dict(**r,**use))
            slots={q['slot'] for q in subset if q['status']=='ok'}
            if not errors:good.append((p,slots))
            projects.append(dict(**info,**use,path=p['path'],source=p['source'],adx=p.get('adx_sha',''),
                chart_sha=p['hashes']['maidata.txt'],track_sha=p['hashes']['track.mp3'],pcm=p['pcm_sha'],
                seconds=p['seconds'],**aligncols(p['alignment']),**{'slot'+str(i):int(i in slots) for i in (4,5,6)}))
        rep=(good[0][0] if good else items[0])
        songs.append(dict(group=group,policy=policy,ids='|'.join(p['id'] for p in items),
            projects=len(items),usable=int(bool(good)),title=rep['title'],genre=rep['genre'],bpm=rep['bpm'],
            red_purple=int(any({4,5}<=s for p,s in good)),all_three=int(any({4,5,6}<=s for p,s in good))))
    return songs,projects,charts

def main():
    a=check()
    audit_zip(a)
    base=OUT/'cache'
    for k,h in read(base/'lock.json').items():assert sha(k)==h
    rows=[]
    features=[]
    for p in a['projects']:
        for name in PAIR:validated(p,name)
        file=base/(p['id']+'.json')
        row=read(file)
        assert all(row[k]==v for k,v in p.items()) and sha(file.with_suffix('.npy'))==row['fingerprint']
        rows.append(row)
        features.append(np.load(file.with_suffix('.npy')))
    root,pairs=dedup(rows,features)
    songs,projects,charts=inventory(rows,root,pairs)
    print('matches',[(q['left'],q['right'],q['similarity'],q['evidence']) for q in pairs if q['evidence']][:10])
    print('max nonidentical',max(q['similarity'] for q in pairs if 'pcm' not in q['evidence']))
    print('grades',Counter(q['grade'] for q in projects),'songs',len(songs),'usable',sum(q['usable'] for q in songs))
    for name,data in [('songs',songs),('projects',projects),('charts',charts),('pairs',pairs)]:
        table(OUT/(name+'.csv'),data)
    n=sum(q['usable'] for q in songs)
    table(OUT/'gap.csv',[dict(target=500,groups=len(songs),usable=n,pending=len(songs)-n,needed=500-n,
          red_purple=sum(q['red_purple'] for q in songs),all_three=sum(q['all_three'] for q in songs))])
    files=[*base.glob('*'),*OUT.glob('*.csv'),OUT/'allow.json',*[HERE/n for n in ('allow.py','scan.py','inventory.py','test_local.py')],HERE/'parse.mjs',REPO/'src/timeline.mjs']
    write(OUT/'seal.json',dict(files={f.relative_to(ROOT).as_posix():sha(f) for f in sorted(files)},
        python=sys.version,numpy=np.__version__,node=cli(['node','-v']).decode().strip(),
        ffmpeg=cli(['ffmpeg','-version']).decode(errors='replace').splitlines()[0]))

if __name__=='__main__':main()
