"""Local ADX edition audit. Central directories first, no archive path is ever materialized."""
from intake import (ROOT, INDEX, HERE, PAIR, LIMIT, M, regular, guard, sha, fetch, quality,
                    check_pair, lib, records, norm, Batch, np)
import select_songs as ss
from difflib import SequenceMatcher
from contextlib import contextmanager
from pathlib import Path
import re, zipfile, stat, struct, sys, json, os
from collections import Counter, defaultdict

NAMES=['011673 IF_U','25 CiRCLE','24 PRiSM PLUS','26 CiRCLE PLUS','19 FESTiVAL','05 ORANGE PLUS','23 PRiSM','21 BUDDiES (1)','21 BUDDiES (2)','21 BUDDiES','25 CiRCLE (1)','24 PRiSM PLUS (1)']
BASE=Path.home()/'Downloads'
OUT=ROOT/'outputs/扩库-03-v1'
DATA=ROOT/'work/扩库-03-v1'
SNAP=ROOT/'work/扩库-02/catalog.json'
HOST='https://adxdls.saop.cc/'
PLAN=OUT/'plan.json'
SEALED=lib.read(ROOT/lib.SPLIT)['sealed']
def rel(p): return p.relative_to(ROOT).as_posix()

def verify_base():
    guard(__debug__ and len(SEALED)==5,'validation')
    for path,h in lib.read(lib.OUT/'seal.json')['files'].items():
        guard(lib.sha(path)==h,'old-lock')
    b=Batch()
    guard(not b.groups,'separate staged increment needs reconciliation')
    return b

def shape(q,version):
    parts=q.orig_filename.split('/')
    guard(len(parts)==3 and parts[0]==version and q.orig_filename==q.filename and
          re.fullmatch(r'[0-9]{6} [^\\\x00-\x1f]{1,180}',parts[1]) and
          parts[2] in LIMIT,'member-shape')
    guard(stat.S_IFMT(q.external_attr>>16) in (0,stat.S_IFREG) and
          q.compress_type in (0,8) and not q.flag_bits & ~0x808 and
          0<q.file_size<=LIMIT[parts[2]] and q.file_size<=max(4096,q.compress_size*200),'member-limit')
    # Folder text is only an identity field, never fed to file APIs.
    return parts[1][:6],parts[1][7:],parts[2]

@contextmanager
def directory(name):
    guard(name in NAMES,'scope')
    path=BASE/(name+'.adx')
    size=regular(path)
    guard(22<=size<=512*M,'archive-size')
    zone=Path(str(path)+':Zone.Identifier').read_bytes().rstrip(b'\0').decode().splitlines()
    guard([s for s in zone if s.startswith('HostUrl=')]==['HostUrl='+HOST],'source')
    version='22 BUDDiES PLUS' if name==NAMES[0] else re.sub(r' \(\d\)$','',name)
    with path.open('rb') as f:
        f.seek(-22,2)
        magic,disk,cd,nd,n,length,start,comment=struct.unpack('<4s4H2LH',f.read(22))
        guard(magic==b'PK\x05\x06' and disk==cd==comment==0 and 0<n==nd<=300 and
              length<=256*1024 and start+length==size-22,'zip-directory')
        f.seek(start)
        digest=sha(f.read(length))
        with zipfile.ZipFile(f) as z:
            members={}
            guard(len(z.infolist())==n and sum(q.file_size for q in z.infolist())<=512*M,'zip-count-size')
            for q in z.infolist():
                sid,title,k=shape(q,version)
                t,d=members.setdefault(sid,(title,{}))
                guard(t==title and k not in d,'duplicate')
                d[k]=q
            guard(all(set(d)=={*PAIR,'bg.png'} for t,d in members.values()),'missing')
            guard(name!=NAMES[0] or list(members)==['011673'],'single')
            yield z,members,dict(archive=name,version=version,bytes=size,central_sha=digest,projects=len(members),host=HOST)

def barred(s,title,r,c):
    if s[2:] in {k[2:] for k in SEALED}:return True
    for k in SEALED:
        key=norm(c[k]['title'])
        for word in (norm(title),norm(r['title'])):
            if key in word or (len(word)>=5 and word in key) or SequenceMatcher(None,word,key).ratio()>=.72:
                return True
    return False

def make_plan():
    b=verify_base()
    c={r['slug'].zfill(6):r for r in lib.read(SNAP)['rows']}
    stock=records(lib.OUT/'projects.csv')
    skip={x['id']:x for x in records(INDEX/'excluded.csv')}
    packages={}; items={}; duplicates=[]; protected=Counter()
    for name in NAMES:
        with directory(name) as (_,members,meta):
            packages[name]=meta
            for s,(title,d) in members.items():
                r=c[s]
                if barred(s,title,r,c):
                    protected[name]+=1
                    continue
                sig={k:[q.file_size,q.CRC] for k,q in d.items()}
                if s in items:
                    guard((title,sig)==(items[s]['folder'],items[s]['sig']),'conflicting-copy')
                    duplicates.append(dict(archive=name,id=s,original=items[s]['archive']))
                    continue
                item=items[s]=dict(archive=name,id=s,folder=title,sig=sig,reason='',note='',link=HOST+'charts/'+r['slug'])
                if r['genreid']==107 or any(x['name']=='Utage' for x in r['slots']):item['reason']='utage'
                elif s[2:] in b.stock:item['reason']='stock'
                elif ss.clean(dict(r,id=s)):item['reason']='metadata'
                elif not r['version'].endswith(meta['version'][3:]):item['reason']='version'
                elif title!=r['title'].replace('/','_') and not (len(title)==118 and r['title'].startswith(title)):
                    item['reason']='folder-title'
                elif any(norm(t['title'])==norm(r['title']) for t in stock):
                    # Punctuation collision only. Require different title, artist and tempo, then compare PCM.
                    old=[x for x in stock if norm(x['title'])==norm(r['title'])]
                    if all(lib.norm(t['title'])!=lib.norm(r['title']) and norm(t['artist'])!=norm(r['artist'])
                           and float(t['bpm'])!=r['bpm'] for t in old):item['note']='punctuation: '+','.join(t['id'] for t in old)
                    else:item['reason']='stock-name'
                elif s not in b.approved:
                    h=skip[s]
                    if h['reason'] in ('near_name_review','same_song'):item['note']=h['reason']+': '+h['chosen']
                    else:item['reason']=h['reason']
                if item['reason']:continue
                levels={x['slot']:str(x['level']) for x in r['slots']}
                item['ref']=dict(id=s,group='G'+s[2:],title=r['title'],artist=r['artist'],bpm=r['bpm'],
                    type=r['cabinet'],version=r['version'],gid=r['genreid'],genre=ss.GEN[r['genreid']],
                    red=levels[4],purple=levels[5],white=levels.get(6,''),link=item['link'],
                    target=b.approved.get(s,{}).get('target','variant'))
    groups=[]
    for item in items.values():
        if 'ref' not in item:continue
        n=sum(v[0] for k,v in item['sig'].items() if k in PAIR)
        if not groups or groups[-1][0]+n>512*M or len(groups[-1][1])>=100:groups.append([0,[]])
        groups[-1][0]+=n
        groups[-1][1].append(item['id'])
    return dict(packages=packages,items=items,duplicates=duplicates,protected=dict(protected),batches=groups,
                locks={rel(f):lib.sha(f) for f in (INDEX/'lock.json',lib.OUT/'seal.json',HERE/'intake.py',Path(__file__))})

def plan():
    result=make_plan()
    OUT.mkdir(exist_ok=True)
    if PLAN.exists():guard(lib.read(PLAN)==result,'plan-drift')
    else:lib.write(PLAN,result)
    print('protected copies',result['protected'],'duplicate',len(result['duplicates']),
        Counter(x['reason'] for x in result['items'].values()),[(n,len(s)) for n,s in result['batches']])
    print([(s,x['reason']) for s,x in result['items'].items() if x['reason'] not in ('','stock','utage')])

def read_pair(item,meta):
    sid=item['id']
    guard('ref' in item and not item['reason'] and sid[2:] not in {k[2:] for k in SEALED},'gate')
    with directory(item['archive']) as (z,entries,current):
        guard(current==meta,'directory-changed')
        t,d=entries[sid]
        guard(t==item['folder'] and {k:[q.file_size,q.CRC] for k,q in d.items()}==item['sig'],'changed')
        return check_pair(item['ref'],lambda k:fetch(z,d[k],LIMIT[k]))

if __name__=='__main__':plan()
