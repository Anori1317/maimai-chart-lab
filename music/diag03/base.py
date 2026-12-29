import sys,os,time,json,csv,hashlib,ctypes,shutil,gc
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
HERE=Path(__file__).resolve().parent
M=HERE.parent
ROOT=M.parents[1]
sys.path.insert(0,str(M))
from corpus import digest,cases,FOLD
import frame_study as fs,extract,groups
REG=ROOT/'outputs/扩库-03-v2'
A=REG/'audit'
OUT=ROOT/'outputs/D03'
W=ROOT/'work/D03'
def guard(q,msg):
    if not q:raise ValueError(msg)
def mem():
    a=(ctypes.c_ulonglong*8)()
    a[0]=64
    guard(ctypes.windll.kernel32.GlobalMemoryStatusEx(a),'memory status')
    return round(a[2]/2**30,3)
def peak():
    a=(ctypes.c_ulonglong*10)()
    a[0]=80
    guard(ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),a,80),'process')
    return round(a[1]/2**20,1)
def reserve(gb):
    for _ in range(90):
        if mem()>3+gb:return
        time.sleep(2)
    raise RuntimeError('insufficient free RAM')
def read(p):return json.loads(p.read_bytes())
def rows(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def dump(p,v):
    if p.exists():
        guard(read(p)==v,'immutable '+str(p));return
    t=p.with_suffix('.pending')
    t.write_text(json.dumps(v,ensure_ascii=False,allow_nan=False,indent=1),encoding='utf8')
    t.rename(p)
def table(p,rr):
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for x in rr for k in x)))
        w.writeheader();w.writerows(rr)
def rel(p):return p.relative_to(ROOT).as_posix()
def verify(files):
    for path,h in files.items():guard(digest(ROOT/path)==h,'drift '+path)
def hashes(paths):return {rel(f):digest(f) for f in paths}
def f1(h,n,r):return 2*h/(n+r) if n+r else 0.

