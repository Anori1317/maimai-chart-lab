"""Deterministic laboratory probes. Never opens external audio."""
import numpy as np
import soundfile as sf
from bench import digest, save

SR = 44100
N = 26*SR
BPMS = [120,150,180,200,220,250]


def make(out):
    manifest, truth = [], {}
    for num in range(24):
        bpm, variant = BPMS[num//4], num%4
        rng = np.random.default_rng(804100+num)
        x = np.zeros(N)
        events = []
        root = int(rng.integers(59,67))
        lead = ["keys","synth"][variant%2]
        other = ["synth","keys"][variant%2]
        def add(t,d,p,group,line="lead",voice=lead,gain=.16,div=0):
            a, n = round(t*SR),round(d*SR)
            u = np.arange(n)/SR
            if voice=="drums":
                z = (rng.normal(size=n)*.55+np.sin(2*np.pi*(135*u-410*u*u)))*np.exp(-u*46)
            else:
                phase = 2*np.pi*440*2**((p-69)/12)*u
                if voice=="keys":
                    z = sum(c*np.sin(phase*h*(1+.00006*h*h))*np.exp(-u*(h+1))
                            for h,c in enumerate([1,.37,.25,.09,.04],1))
                elif voice=="synth":
                    z = sum(np.sin(phase*h)/h for h in (1,2,3,5,7))*(.65+.35*np.exp(-u*22))
                else:
                    z = (np.sin(phase)+.36*np.sin(phase*2))*np.exp(-u*2)
            z *= gain*np.minimum(1,u*800)*np.minimum(1,(n/SR-u)*160)
            x[a:a+n] += z
            if group=="decay":
                for k in range(1,7):
                    j = a+round(k*.152*SR)
                    x[j:j+n] += z*.59**k
            events.append(dict(t=a/SR,end=(a+n)/SR,p=p,g=group,line=line,voice=voice,
                               gain=gain,div=div,sample=a))
        for j in range(4):
            div = (8,16,24,32)[(j+variant)%4]
            step = 240/bpm/div
            for h in range(2):
                begin = .23+(2*j+h)*1.56+.021*variant
                for i in range(5):
                    add(begin+i*step,step*.72,root+(4*(i%2) if h else 0),
                        ("alt" if h else "repeat")+str(div),gain=(.17,.09,.135,.07,.16)[i],div=div)
        for j,(g,delta) in enumerate([("up",[0,2,3,6,8]),("down",[9,7,5,2,0]),("arp",[0,4,10,15,7])]):
            for i,v in enumerate(delta):
                add(12.79+j*.85+i*.132,.111,root+v,g)
        for i in range(8):
            t = 15.46+.141*i
            if i%2:
                add(t,.11,root+i,"drum_alt")
            else:
                add(t,.1,-1,"percussion","beat","drums",.24)
        for i in range(6):
            add(16.70+.38*i,.33,root-23+i%3,"back","bass","bass",.21)
        for i in [0,1,2,3,4,5,10,11]:
            add(16.70+.19*i,.145,root+10+i%4,"weak",gain=.042)
        for i in range(3):
            for j,v in enumerate([-10,0,5]):
                add(19.10+i*.27,.25,root+v+i,"chord","ch"+str(j),other,.097)
        for i in range(12):
            swap = 4<=i<8
            add(19.98+.15*i,.136,root+(10 if swap else 0)+i%3,"switch",
                "second" if swap else "lead",other if swap else lead)
        # A held note through a model boundary, then delayed decays with no new attack.
        add(22.13,1.30,root,"decay",gain=.185)
        add(22.21,.51,root-12,"held","bass","bass",.13)
        add(22.60,.31,root-12,"held","bass","bass",.112)
        if variant>=2:
            sel = slice(round(.16*SR),round(24.4*SR))
            noise = rng.normal(size=x[sel].size)
            x[sel] += noise*np.std(x[sel])/np.std(noise)*10**(-18/20)
        x *= .85/np.max(abs(x))
        key = f"c{num:02}"
        path = out/(key+".wav")
        sf.write(path,x.astype("f"),SR,subtype="FLOAT")
        y,fs = sf.read(path,dtype="float32")
        assert fs==SR and np.array_equal(y,x.astype("f")) and not y[round(24.4*SR):].any()
        manifest.append(dict(key=key,bpm=bpm,sha=digest(path)))
        truth[key]=dict(events=sorted(events,key=lambda e:e["t"]),lead=lead,
                        noise="18dB" if variant>=2 else "clean",bpm=bpm)
    save(out/"manifest.json",manifest)
    save(out/"truth.json",truth)
