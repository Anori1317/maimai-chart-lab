"""Stage 1: metadata only. Paths relative to the project, never recurse through music."""
from pathlib import Path
import json,hashlib,csv,re,unicodedata,sys
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
REPO=HERE.parents[1]
OUT=ROOT/'outputs/扩库-01-v2'
OLD='early/outputs/MiaCode-MCP/charts'
NEW='outputs/训练官谱-01'
MIG='迁移核验/迁移清单.json'
SPLIT='maimai-chart-lab/protocols/v7-split.json'
COHORT='maimai-chart-lab/music/cohort.json'
META=[SPLIT,COHORT,MIG,NEW+'/manifest.json','work/features/sources.json','work/features/cases.json']
PAIR=('maidata.txt','track.mp3')

def read(path):
    return json.loads((ROOT/path).read_bytes())

def sha(path):
    with (ROOT/path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def write(path,v):
    with path.open('x',encoding='utf8') as f:
        json.dump(v,f,ensure_ascii=False,indent=1,allow_nan=False)

def table(path,rows):
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for a in rows for k in a)))
        w.writeheader()
        for row in rows:
            w.writerow({k:"'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v
                        for k,v in row.items()})

def norm(text):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',re.sub(r'^\[(SD|DX)\]\s*','',text)).casefold())

def safe(sid,folder,base,blocked):
    if not re.fullmatch('[0-9]{6}',sid) or sid[2:] in blocked:
        raise ValueError('excluded id')
    if not folder.startswith(sid+' ') or any(c in folder for c in '/\\:') or folder.rstrip(' .')!=folder:
        raise ValueError('unsafe path')
    return base+'/'+folder

def metadata():
    sealed=set(read(SPLIT)['sealed'])
    blocked={s[2:] for s in sealed}
    ids=set(sum(read(COHORT),[]))
    assert len(sealed)==5 and len(ids)==34 and not ids&sealed
    src=read('work/features/sources.json')
    assert set(src.values())==ids and len(src)==34
    dirs={r['id']:r['folder'] for r in read('work/features/cases.json')}
    assert set(dirs)==ids
    arc=read(NEW+'/manifest.json')
    hashes={p:h for p,h,*_ in read(MIG)['files'] if p.endswith(('/maidata.txt','/track.mp3'))}
    blocked_hash={h for p,h in hashes.items() if Path(p).parent.name[:6] in sealed}
    blocked_name={norm(Path(p).parent.name[7:]) for p in hashes if Path(p).parent.name[:6] in sealed}
    assert len(blocked_hash)>=5
    entries={e['source']:e for e in arc['entries']}
    allowed=[]
    excluded=[]
    def add(batch,sid,folder,base,source,extra):
        path=safe(sid,folder,base,blocked)
        sig={n:hashes.get(path+'/'+n) for n in PAIR}
        if not all(sig.values()) or blocked_hash.intersection(sig.values()) or norm(folder[7:]) in blocked_name:
            raise ValueError('blocked or missing metadata')
        if batch=='old':
            assert src[sig['track.mp3']]==sid
        else:
            e=entries[source]
            assert e['id']==sid and not e['duplicate_of'] and all(e['digests'][n]==sig[n] for n in PAIR)
        allowed.append(dict(batch=batch,id=sid,path=path,source=source,hashes=sig,**extra))
    for sid in sorted(ids):
        add('old',sid,dirs[sid],OLD,'M3 cohort + migration',{})
    for a in arc['projects']:
        assert a['path']=='charts/'+Path(a['path']).name
        add('archive',a['id'],Path(a['path']).name,NEW+'/charts',a['source'],
            dict(adx_sha=entries[a['source']]['sha256'],pcm=a['pcm_sha256_16kmono']))
    assert len(allowed)==len({a['id'] for a in allowed})==89
    known={a['path'] for a in allowed}
    for base in [OLD,NEW+'/charts']:
        actual={p.name for p in (ROOT/base).iterdir() if p.is_dir()}
        assert actual=={Path(p).parent.name for p in hashes if p.startswith(base+'/') and p.endswith('/maidata.txt')}
    for e in entries.values():
        if e['duplicate_of']:
            assert e['digests']==entries[e['duplicate_of']]['digests']
            excluded.append(dict(path=e['source'],reason='duplicate_container',alias=e['duplicate_of'],sha=e['sha256']))
    for p,h in sorted(hashes.items()):
        if not p.endswith('/maidata.txt'):
            continue
        base=p[:-12]
        if base in known or Path(base).name[:6] in sealed:
            continue
        t=hashes.get(base+'/track.mp3')
        same=next((a['id'] for a in allowed if a['hashes']==dict(zip(PAIR,(h,t)))),None)
        if same:
            reason='pair_copy'
        elif base.startswith(OLD+'/'):
            reason='custom_or_unverified'
        elif 'verifyadx' in base or '预览副本' in base or 'ORBIT' in base.upper():
            reason='test_preview_generated'
        else:
            reason='not_whitelisted'
        excluded.append(dict(path=base,reason=reason,alias=same or '',has_track=int(bool(t))))
    assert len(entries)==56 and len(arc['projects'])==55
    return dict(metadata={p:sha(p) for p in META},projects=allowed,archive_sha=arc['sha256'],
                sealed_count=len(sealed),exclusions=excluded)

def check():
    a=metadata()
    assert a==read(OUT/'allow.json')
    return a

if __name__=='__main__':
    a=metadata()
    OUT.mkdir()
    write(OUT/'allow.json',a)
    table(OUT/'excluded.csv',a['exclusions'])
    print(len(a['projects']),Counter(x['reason'] for x in a['exclusions']))
