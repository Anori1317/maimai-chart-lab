import sys,json,inspect
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here.parent/n) for n in ("m81a","m81b")]
import bench
from bench import save,digest
if sys.argv[1]=="run":
    bench.HERE=here
    for stage in ("prepare","bp-cpu"):
        bench.run(Path(sys.argv[2]).resolve(),stage)
    sys.exit()
import numpy as np
from candidates import local
from match import E,match
out=Path(sys.argv[1])
dst=out/"bp-cpu"
protocol=here/"protocol.md"
assert digest(protocol)=="e6d2b1b41e2d12be84c164f991a81ba5c917a035c0e714a88667b107d4d5f8a5"
fs=44100
if sys.argv[2]=="prepare":
    bench.sample_inputs(out)
    save(out/"lock.json",{p.name:digest(p) for p in [protocol,here/"worker.py",here.parent/"m81b/engines.py",here.parent/"m81b/match.py"]})
    truth={}
    for n in range(12):
        bpm=[120,150,180,200,220,250][n//2]
        rng=np.random.default_rng(812900+n)
        x=np.zeros(12*fs,"f")
        ref=[]
        def add(t,p,d,g,v):
            a=round(t*fs)
            u=np.arange(round(d*fs))/fs
            phase=2*np.pi*440*2**((p-69)/12)*u
            y=v*sum(c*np.sin((i+1)*phase) for i,c in enumerate(tone))
            y*=np.minimum(1,u*900)*np.minimum(1,(d-u)*210)*np.exp(-u*decay)
            x[a:a+len(u)]+=y
            ref.append([a/fs,g])
            if g==8 and t>9.8:
                for j in range(1,6):
                    b=a+round(j*delay*fs)
                    x[b:b+len(u)]+=y*ratio**j
        tone=[1,*rng.uniform(.035,.42,4)]
        decay=rng.uniform(2,11)
        delay=rng.uniform(.122,.173)
        ratio=rng.uniform(.43,.8)
        for j,k in enumerate(rng.permutation(8)):
            step=240/bpm/[8,16,24,32][k%4]
            pitch=int(rng.integers(53,73))
            for i in range(5):
                add(.135+1.134*j+step*i,pitch+int(k>=4)*(i%2)*5,step*.69,int(k),
                    rng.uniform(.04,.1) if i==2 else .16)
        for t in (9.30,9.61,9.90):
            add(t,43+n%6,.16,8,.15)
        for j,delta in enumerate((0,.41)):
            key=f"{n:02}_{j}"
            np.save(out/(key+".npy"),np.roll(x,round(delta*fs)))
            truth[key]=[[t+delta,g] for t,g in ref]
    save(out/"ref.json",truth)
    save(out/"sha.json",{p.name:digest(p) for p in [*out.glob("*.npy"),out/"ref.json"]})
    sys.exit()
if sys.argv[2]=="bp-cpu":
    import engines
    ns=vars(engines).copy()
    exec(inspect.getsource(engines.setup).replace("26*22050","12*22050"),ns)
    probe=np.zeros(12*fs,"f")
    def check(p,h):
        assert digest(p)==h
    call=ns["setup"]("bp","cpu",probe,{},check,out)
    results={}
    sha=json.loads((out/"sha.json").read_bytes())
    for path in sorted(out.glob("*.npy")):
        check(path,sha[path.name])
        probe[:]=np.load(path)
        ev,z=call(dst,120)
        b=sorted({e[0] for e in ev["mix"][0]})
        x=z["mix_onset"]
        i,j=local(x)
        peaks={}
        for a,p in zip(i+1,j):
            peaks[a]=max(peaks.get(a,0),x[a,p])
        top=sorted(peaks,key=lambda a:(-peaks[a],a))[:len(b)]
        t=sorted(float(z["time"][a]) for a in top)
        assert len(set(t))==len(b)
        results[path.stem]=[b,t]
    save(dst/"blind.json",results)
    sys.exit()

import csv
def read(p):
    return json.loads(p.read_bytes())
assert digest(out/"ref.json")==read(out/"sha.json")["ref.json"]
pred=read(dst/"blind.json")
truth=read(out/"ref.json")
assert len(pred)==24 and pred.keys()==truth.keys()
rows=[]
for key,ab in pred.items():
    assert len(ab[0])==len(ab[1])
    offset=.41*int(key[-1])
    ref=[E(t,0) for t,g in truth[key]]
    assert len(ref)==43
    edge={i for i,e in enumerate(ref) if min(abs(e.t-j*36164/22050) for j in range(1,8))<=.1}
    def evaluate(times):
        h=match(ref,[E(t,0) for t in times])
        fp=[t-offset for i,t in enumerate(times) if i not in h.values()]
        def errors(a,b):
            return sum(a<=t<b for t in fp)
        runs=set()
        pairs=set()
        for j in range(0,40,5):
            if all(i in h for i in range(j,j+5)) and not errors(ref[j].t-offset-.025,ref[j+4].t-offset+.1):
                runs.add(j)
            if truth[key][j][1]<4:
                for i in range(j,j+4):
                    if ref[i+1].t-ref[i].t<.08:
                        pairs.add(i)
        return set(h),runs,dict(tp=len(h),complete=len(runs),pairs=len(pairs),
            both=sum(i in h and i+1 in h for i in pairs),edge=len(edge),eh=len(edge&h.keys()),
            tail=errors(10.06,11),silent=errors(11,11.55),back=errors(9.25,10.06),
            accompaniment=sum(i in h for i in range(40,43)))
    a,b=map(evaluate,ab)
    row=dict(key=key,K=len(ab[0]),repair=len(b[1]-a[1]),damage=len(a[1]-b[1]),
             gain=len(b[0]-a[0]),loss=len(a[0]-b[0]))
    for m,v in zip(("B1","B0"),(a,b)):
        if not int(key[-1]):
            globals()[m]=v
        else:
            row[m+"shiftGain"]=len(v[0]-globals()[m][0])
            row[m+"shiftLoss"]=len(globals()[m][0]-v[0])
        row.update({m+k:x for k,x in v[2].items()})
    rows.append(row)
with (out/"paired.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[-1]))
    w.writeheader()
    w.writerows(rows)
total={k:sum(r.get(k,0) for r in rows) for k in rows[-1] if k!="key"}
delta=np.array([r["repair"]-r["damage"] for r in rows]).reshape(12,2).sum(1)/16
idx=np.random.default_rng(704).integers(0,12,(5000,12))
total.update(ci=np.percentile(delta[idx].mean(1),[2.5,97.5]).tolist(),delta=delta.tolist())
save(out/"summary.json",total)
print(total)
