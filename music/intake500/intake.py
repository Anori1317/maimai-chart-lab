"""Local batch 03. No network, no extraction to archive-supplied paths."""
from collections import defaultdict
from contextlib import ExitStack
import argparse,hashlib,io,json,re,stat,struct,sys,zipfile,subprocess,tempfile
from datetime import datetime
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'library500'))
import inventory as lib
import scan
import numpy as np
from types import FunctionType
ROOT=lib.ROOT
INDEX=ROOT/'outputs/扩库-02-v2'
INBOX=ROOT/'待导入'
STORE=ROOT/'work/扩库-03'
REPORT=ROOT/'outputs/扩库-03'
M=1024**2
LIMIT={'maidata.txt':M,'track.mp3':32*M,'bg.png':12*M,'bg.jpg':12*M}
PAIR=lib.PAIR
sys.path.insert(0,str(HERE.parent/'index500'))
from select_songs import norm,records

def guard(ok,why):
    if not ok:raise ValueError(why)

def sha(b):return hashlib.sha256(b).hexdigest()

def regular(p,folder=False):
    st=p.lstat()
    guard(not (getattr(st,'st_file_attributes',0)&1024) and not p.is_symlink()
          and p.resolve()==p.absolute(),'redirect')
    guard(stat.S_ISDIR(st.st_mode) if folder else stat.S_ISREG(st.st_mode) and st.st_nlink==1,'file-type')
    return st.st_size

def safe_name(name):
    guard(len(name)<=240 and not re.search(r'[\\:\x00-\x1f<>|?*"]',name),'path')
    parts=name.removesuffix('/').split('/')
    guard(len(parts)<=2 and all(p and p.rstrip(' .')==p and not re.fullmatch(
        r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?',p) for p in parts),'path')
    return parts

def archive(file):
    file.seek(0,2)
    size=file.tell()
    guard(22<=size<=256*M,'zip-size')
    file.seek(-22,2)
    magic,disk,cd,nd,n,length,start,comment=struct.unpack('<4s4H2LH',file.read(22))
    guard(magic==b'PK\x05\x06' and disk==cd==comment==0 and 0<n==nd<=160
          and length<=256*1024 and start+length==size-22,'zip-directory')
    file.seek(0)
    z=zipfile.ZipFile(file)
    guard(len(z.infolist())==n,'zip-count')
    seen=set()
    total=0
    for q in z.infolist():
        safe_name(q.orig_filename)
        key=q.filename.rstrip('/').casefold()
        guard(key not in seen and q.orig_filename==q.filename,'duplicate-member')
        seen.add(key)
        guard(stat.S_IFMT(q.external_attr>>16) in (0,stat.S_IFREG,stat.S_IFDIR)
              and not q.flag_bits&1 and q.compress_type in (0,8),'zip-type')
        total+=q.file_size
        guard(q.file_size<=48*M and q.file_size<=max(4096,q.compress_size*200) and total<=384*M,'zip-limit')
    return z

def fetch(z,q,cap):
    guard(0<q.file_size<=cap,'member-size')
    with z.open(q) as f:data=f.read(cap+1)
    guard(len(data)==q.file_size,'truncated')
    return data

def member_map(z):
    entries=[q for q in z.infolist() if not q.is_dir()]
    guard(entries,'empty')
    return entries

def folder_pair(p):
    files={}
    for f in p.iterdir():
        if f.name=='.miacode' and f.is_dir():continue
        guard(f.name in LIMIT and regular(f)<=LIMIT[f.name],'unexpected-file')
        files[f.name]=f
    guard(set(PAIR)<=files.keys(),'missing-pair')
    def get(n):
        with files[n].open('rb') as f:data=f.read(LIMIT[n]+1)
        guard(0<len(data)<=LIMIT[n],'size')
        return data
    return get

def packed(z,sid):
    entries=member_map(z)
    dirs={q.filename.rpartition('/')[0] for q in entries}
    guard(len(dirs)==1 and (not next(iter(dirs)) or identify(next(iter(dirs)))==sid),'wrapper')
    files={q.filename.split('/')[-1]:q for q in entries}
    guard(set(PAIR)<=files.keys()<=LIMIT.keys(),'missing-or-unexpected')
    return lambda n:fetch(z,files[n],LIMIT[n])

def identify(name):
    m=re.match(r'^([0-9]{6})(?=$|[ _.-])',name)
    guard(m,'need-six-digit-id')
    return m[1]

def decode(path):
    raw=subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file',
        '-f','mp3','-i',str(path),'-map','0:a:0','-t','301','-ac','1','-ar','16000','-f','s16le','-'],
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=30).stdout
    guard(32000*15<=len(raw)<=32000*300,'duration')
    return raw

def check_pair(ref,get):
    chart=get(PAIR[0])
    txt=chart.decode('utf-8-sig')
    pairs=re.findall(r'^&([a-zA-Z0-9_]+)=([^\r\n]*)',txt,re.M)
    tags=dict(pairs)
    guard(len(tags)==len(set(k.lower() for k,v in pairs))==len(pairs),'duplicate-header')
    guard(tags.get('shortid','').zfill(6)==ref['id'],'id-mismatch')
    guard(norm(re.sub(r'^\[(SD|DX)\]\s*','',tags['title']))==norm(ref['title'])
          and norm(tags['artist'])==norm(ref['artist']),'identity')
    guard(float(tags['wholebpm'])==float(ref['bpm']) and
          ('SD' if tags['title'].startswith('[SD]') else 'DX')==ref['type'],'format-bpm')
    guard(all('inote_'+s in tags for s in '45'),'missing-red-purple')
    guard(('inote_6' in tags)==bool(ref['white']),'white-mismatch')
    raw={PAIR[0]:chart,PAIR[1]:get(PAIR[1])}
    for n in PAIR:guard(0<len(raw[n])<=LIMIT[n],'size')
    return raw

def quality(ref,raw):
    with tempfile.TemporaryDirectory() as s:
        for name,b in raw.items():(Path(s)/name).write_bytes(b)
        sid=ref['id']
        p=dict(path=s,id=sid,hashes={k:sha(v) for k,v in raw.items()})
        def node(cmd,**kwargs):
            return subprocess.run([cmd[0],'--max-old-space-size=160',*cmd[1:]],timeout=12,
                check=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,**kwargs).stdout
        fields,charts=FunctionType(scan.parse.__code__,dict(vars(scan),cli=node))({'projects':[p]})
        guard([q['status'] for q in charts]==['ok','ok','ok' if ref['white'] else 'missing'],'parse')
        for q,n in zip(charts,['red','purple','white']):
            if ref[n]:guard(q['level']==ref[n],'level-mismatch')
        result,feat=FunctionType(scan.scan.__code__,dict(vars(scan),decode=decode))(p,fields[sid],charts)
        guard(not lib.flags(result['alignment']),'alignment')
        for q in result['charts']:
            if q['status']=='ok':
                guard(not q['errors'] and not lib.flags(q['alignment']),'slot-qc')
        result.pop('path')
        return result,feat

class Batch:
    def __init__(self,stage=False):
        self.stage=stage
        self.rows=[]
        self.groups=set()
        self.vectors=[]
        self.hashes=set()
        self.count=0
        self.consumed=0
        self.approved={}
        for path,h in lib.read(INDEX/'lock.json')['hashes'].items():
            guard(lib.sha(path)==h,'stale-02')
        for name in ('priority','reserves'):
            for r in records(INDEX/(name+'.csv')):self.approved[r['id']]=r
        self.blocked={s[2:] for s in lib.read(ROOT/lib.SPLIT)['sealed']}
        self.stock={r['id'][2:] for r in records(lib.OUT/'projects.csv')}
        lock=lib.read(lib.OUT/'seal.json')['files']
        for path in sorted((lib.OUT/'cache').glob('*.npy')):
            guard(lib.sha(path)==lock[path.relative_to(ROOT).as_posix()],'stale-01')
            self.vectors.append((path.stem,np.load(path,allow_pickle=False)))
        guard(len(self.vectors)==89,'missing-cache')
        for a in records(lib.OUT/'projects.csv'):self.hashes.update([a['track_sha'],a['chart_sha'],a['pcm']])
        self.load_stage()

    def load_stage(self):
        if STORE.exists():
            regular(STORE,True)
            for p in STORE.iterdir():
                regular(p,True)
                guard(p.name in self.approved,'unrecognized-stage')
                for name in (*PAIR,'feature.npy','receipt.json'):
                    regular(p/name)
                a=lib.read(p/'receipt.json')
                guard(a['id']==p.name and all(lib.sha(p/n)==a['hashes'][n] for n in PAIR)
                      and lib.sha(p/'feature.npy')==a['feature'],'staged-data-changed')
                self.remember(a,np.load(p/'feature.npy',allow_pickle=False))

    def remember(self,a,v):
        self.groups.add(a['id'][2:])
        self.hashes.update([*a['hashes'].values(),a['pcm_sha']])
        self.vectors.append((a['id'],v))

    def gate(self,name):
        sid=identify(name)
        guard(sid[2:] not in self.blocked,'sealed')
        guard(sid[2:] not in self.stock,'stock')
        guard(sid in self.approved,'unlisted-or-ambiguous')
        guard(sid[2:] not in self.groups,'repeat')
        return self.approved[sid]

    def project(self,name,source,open_pair):
        row=dict(source=source,status='review')
        self.rows.append(row)
        try:
            self.count+=1
            guard(self.count<=100 and self.consumed<=512*M,'batch-limit')
            ref=self.gate(name)
            row.update(id=ref['id'],group=ref['group'],batch=ref['target'],link=ref['link'])
            with ExitStack() as stack:
                raw=check_pair(ref,open_pair(ref['id'],stack))
            self.consumed+=sum(len(b) for b in raw.values())
            guard(self.consumed<=512*M,'batch-size')
            guard(all(sha(b) not in self.hashes for b in raw.values()),'identical-file')
            result,v=quality(ref,raw)
            guard(result['pcm_sha'] not in self.hashes,'same-pcm')
            n=lib.next_fast_len(2*max([len(v)]+[len(x) for _,x in self.vectors]))
            a=lib.vector(v,n)
            score,near=max((lib.similarity(a,lib.vector(x,n),n)[0],sid) for sid,x in self.vectors)
            row.update(nearest=near,similarity=round(score,5),seconds=result['seconds'],
                       slots='456' if ref['white'] else '45',hashes=result['hashes'])
            guard(score<.65,'near-audio')
            if self.stage:
                STORE.mkdir(exist_ok=True)
                regular(STORE,True)
                dest=STORE/result['id']
                dest.mkdir()
                for k,b in raw.items():
                    with (dest/k).open('xb') as f:f.write(b)
                with (dest/'feature.npy').open('xb') as f:np.save(f,v)
                lib.write(dest/'receipt.json',dict(**result,source=source,feature=lib.sha(dest/'feature.npy'),
                    catalog=ref,run_at=datetime.now().isoformat()))
            self.remember(result,v)
            row['status']='staged-review' if self.stage else 'preflight-pass'
        except Exception as e:
            row['reason']=str(e)[:80] if type(e)==ValueError else type(e).__name__
            if row['reason']=='sealed':row.update(source='[blocked]',status='excluded')

    def process(self,p):
        if p.is_dir():
            self.project(p.name,p.name,lambda sid,stack:folder_pair(p) if regular(p,True)>=0 else None)
            return
        guard(p.suffix.lower() in ('.adx','.zip'),'unsupported')
        def single(sid,stack):
            guard(regular(p)<=48*M,'size')
            return packed(stack.enter_context(archive(io.BytesIO(p.read_bytes()))),sid)
        if p.suffix.lower()=='.adx' or re.match(r'^\d{6}',p.name):
            self.project(p.stem,p.name,single)
            return
        guard(regular(p)<=256*M,'size')
        with p.open('rb') as f,archive(f) as z:
            entries=member_map(z)
            if all(q.filename.lower().endswith('.adx') and '/' not in q.filename for q in entries):
                for q in entries:
                    def child(sid,stack):
                        return packed(stack.enter_context(archive(io.BytesIO(fetch(z,q,48*M)))),sid)
                    self.project(q.filename,p.name+'/'+q.filename,child)
            else:
                folders=defaultdict(dict)
                for q in entries:
                    a,b=q.filename.split('/')
                    guard(b in LIMIT,'unexpected-member')
                    folders[a][b]=q
                for name,members in folders.items():
                    self.project(name,p.name+'/'+name,lambda sid,stack:lambda n:fetch(z,members[n],LIMIT[n]))

def main():
    ap=argparse.ArgumentParser(description='Preflight trusted user-provided projects only. Never add to training automatically.')
    ap.add_argument('--stage',action='store_true')
    args=ap.parse_args()
    regular(INBOX,True)
    batch=Batch(args.stage)
    paths=sorted(INBOX.iterdir())
    guard(len(paths)<=100 and sum(p.lstat().st_size for p in paths)<=512*M,'batch-limit')
    for p in paths:
        try:batch.process(p)
        except Exception as e:batch.rows.append(dict(source=p.name,status='review',reason=str(e)[:80] if type(e)==ValueError else type(e).__name__))
    out=REPORT/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    out.mkdir(parents=True)
    report=dict(stage=args.stage,stock=88,shortfall=412,items=batch.rows,
                results=lib.Counter(r['status'] for r in batch.rows),
                script=lib.sha(Path(__file__)),index=lib.sha(INDEX/'lock.json'),
                catalog='iNote 谱面资源 — https://adxdls.saop.cc · CC BY 4.0')
    lib.write(out/'report.json',report)
    print(out,lib.Counter(r['status'] for r in batch.rows),'stock 88, remaining 412')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Do not disable validation assertions')
    main()
